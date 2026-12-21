"""Orchestrator with a simulated Claude (no network, no real spending)."""

from types import SimpleNamespace as NS

from white.config import Limits
from white.conversation import Conversation
from white.spending import ControlSpending
from white.core import White
from white.orchestrator import Orchestrator
from white.pending_items import PendingItems
from white.log import LogActions

from .conftest import do_config


def text(t):
    return NS(type="text", text=t)


def usage(id_, name, params=None):
    return NS(type="tool_use", id=id_, name=name, input=params or {})


def answer(content, stop_event, input=1000, output=100):
    return NS(content=content, stop_reason=stop_event,
              usage=NS(input_tokens=input, output_tokens=output,
                       cache_creation_input_tokens=0, cache_read_input_tokens=0))


class ClaudeFake:
    """Returns prepared answers and keeps what it was asked."""

    def __init__(self, answers):
        self.answers = list(answers)
        self.calls = []
        self.beta = NS(messages=NS(create=self._create))

    def _create(self, **kw):
        self.calls.append(kw)
        r = self.answers.pop(0)
        if isinstance(r, Exception):  # simulates an API failure
            raise r
        return r


def mount(tmp_path, db, answers, **changes):
    cfg = do_config(tmp_path, **changes)
    spending = ControlSpending(cfg, db)
    fake = ClaudeFake(answers)
    j = White(cfg, spending, LogActions(db, tmp_path / "a.jsonl"),
               PendingItems(db, cfg.zone_hourly, 10), Conversation(db, cfg.zone_hourly),
               Orchestrator(cfg, spending, fake))
    return j, fake


def test_answer_direct_points_spending(tmp_path, db):
    j, fake = mount(tmp_path, db, [answer([text("The capital is Madrid.")], "end_turn")])
    r = j.message("What is the capital of Spain?", "panel")
    assert r.via == "claude" and r.text == "The capital is Madrid."
    assert r.tokens == 1100
    # 1000 × 4 $/M + 100 × 20 $/M = 0,006 $
    assert abs(j.spending.spent("claude", "month") - 0.006) < 1e-9
    call = fake.calls[0]
    assert call["model"] == "claude-opus-5-5"
    assert call["max_tokens"] == 350  # chat without tools: short answer
    assert call["output_config"] == {"effort": "low"}
    assert "Boss" in call["system"][0]["text"]
    # Instructions and last message with a cache point (5-10% of the price on the next call).
    assert call["system"][0]["cache_control"] == {"type": "ephemeral"}
    assert call["messages"][-1] == {"role": "user", "content": [
        {"type": "text", "text": "What is the capital of Spain?", "cache_control": {"type": "ephemeral"}}]}


def test_uses_tool_and_returns(tmp_path, db):
    j, fake = mount(tmp_path, db, [
        answer([usage("u1", "date_time")], "tool_use"),
        answer([text("It is twelve.")], "end_turn"),
    ])
    r = j.message("I need to know the exact time please and something else", "panel")
    assert r.text == "It is twelve."
    result = fake.calls[1]["messages"][-1]["content"][0]
    assert result["type"] == "tool_result" and result["tool_use_id"] == "u1"
    assert "It is" in result["content"]


def test_tool_delicate_remaining_pending(tmp_path, db):
    j, _ = mount(tmp_path, db, [
        answer([usage("u1", "delete_history")], "tool_use"),
        answer([text("I am waiting for your confirmation to delete the history.")], "end_turn"),
    ])
    r = j.message("I want to start the conversation from scratch", "panel")
    assert len(r.pending_items) == 1
    assert j.log.latest() == []  # was not run


def test_stops_when_the_limit_is_exceeded(tmp_path, db):
    limits = {p: Limits(daily=0.001, monthly=10) for p in ("claude", "gemini", "gpt")}
    j, fake = mount(tmp_path, db, [
        answer([usage("u1", "date_time")], "tool_use"),
        answer([text("should never get here")], "end_turn"),
    ], limits=limits)
    r = j.message("something that needs AI", "panel")
    assert "Daily limit" in r.text
    assert len(fake.calls) == 1  # the second call was not made


def test_negative(tmp_path, db):
    j, _ = mount(tmp_path, db, [answer([], "refusal")])
    assert "refused" in j.message("something odd", "panel").text


def test_query_mode_offers_no_control_tools(tmp_path, db):
    j, fake = mount(tmp_path, db, [answer([text("ok")], "end_turn")], mode="query")
    j.message("any question about the pc", "panel")
    names = {t["name"] for t in fake.calls[0]["tools"]}
    assert "turn_on_pc" not in names and "machines_status" in names


def test_the_rules_do_not_call_claude(tmp_path, db):
    j, fake = mount(tmp_path, db, [])
    j.message("how much have I spent this month?", "panel")
    assert fake.calls == []


def test_chat_without_tools_and_without_ai(tmp_path, db):
    j, fake = mount(tmp_path, db, [answer([text("A snapshot is a photo of the disk.")], "end_turn")])
    # A rule answers ordinary small talk: 0 tokens.
    for t in ("How are you?", "thanks white", "Good morning", "see you later", "hello?"):
        assert j.message(t, "panel").via.startswith("rule:"), t
    assert fake.calls == []
    # A general question goes to Claude, but without the list of tools (about 6 times cheaper).
    j.message("explain the theory of relativity in two sentences", "panel")
    assert "tools" not in fake.calls[0]
    assert "You have no tools" in fake.calls[0]["system"][0]["text"]


def test_needs_tools():
    from white.savings import needs_tools
    for t in ("how is the NAS?", "put a humidity sensor", "search my notes for the car thing",
              "remind me to call Ana", "restart the smbd service on pihole", "open the robot project"):
        assert needs_tools(t), t
    for t in ("tell me a joke", "who won the 2010 world cup?", "explain what photosynthesis is"):
        assert not needs_tools(t), t
    assert needs_tools("tell me a joke", resume=True)


def test_commands_short_ones_and_follow_ups_carry_tools():
    """"Tomorrow at 7:15" after "do you want an alarm?" cannot go to the AI without tools
    (it used to make up that it had done it)."""
    from white.savings import needs_tools
    for t in ("Tomorrow at 7:15", "wake me up at 7", "set an alarm", "let me know in 10 minutes",
              "at 8 in the evening"):
        assert needs_tools(t), t
    assert needs_tools("Tomorrow at 7:15", prior="When do you want it for?")
    assert needs_tools("the second one", prior="I have two options. Which one do you prefer?")
    assert not needs_tools("the second one", prior="It was in 1492.")
    assert not needs_tools("tell me a joke", prior="Hello.")


# ---------- Gemini, the cheapest for chatting ----------

def mount_gemini(tmp_path, db, answer_gemini, **changes):
    """White with Gemini configured; HTTP calls to Gemini are kept in a list."""
    changes = {"gemini_key": "key-gemini-fake", "gemini_model": "gemini-2.5-flash-lite",
               "ai_mode": "auto", **changes}
    j, fake = mount(tmp_path, db, [answer([text("Claude answers.")], "end_turn")], **changes)
    sent_items = []

    def post(url, body):
        sent_items.append((url, body))
        if isinstance(answer_gemini, Exception):
            raise answer_gemini
        return answer_gemini

    j.orchestrator._post_gemini = post
    return j, fake, sent_items


GEMINI_OK = {"candidates": [{"content": {"parts": [{"text": "Octopuses have three hearts."}]},
                             "finishReason": "STOP"}],
             "usageMetadata": {"promptTokenCount": 1000, "candidatesTokenCount": 100}}


def test_auto_chat_with_gemini(tmp_path, db):
    j, fake, sent_items = mount_gemini(tmp_path, db, GEMINI_OK)
    r = j.message("tell me something curious about octopuses", "panel")
    assert r.via == "gemini" and "three hearts" in r.text and fake.calls == []
    url, body = sent_items[0]
    assert "gemini-2.5-flash-lite:generateContent" in url and "key" not in url  # the key goes in a header
    assert body["contents"][-1] == {"role": "user", "parts": [{"text": "tell me something curious about octopuses"}]}
    assert "You have no tools" in body["systemInstruction"]["parts"][0]["text"]
    # 1000 × $0.10/M + 100 × $0.40/M = $0.00014, charged to Gemini.
    assert abs(j.spending.spent("gemini", "month") - 0.00014) < 1e-9 and j.spending.spent("claude", "month") == 0
    assert r.data["ai"]["level"] == "gemini"


def test_gemini_does_not_touch_the_home(tmp_path, db):
    j, fake, sent_items = mount_gemini(tmp_path, db, GEMINI_OK)
    j.message("search my notes for the car thing", "panel")       # needs tools -> Claude
    j.message("program a traffic light with three leds on my Arduino", "panel")  # home/workshop -> Claude
    assert sent_items == []


def test_hard_without_home_goes_to_gemini_flash(tmp_path, db):
    j, fake, sent_items = mount_gemini(tmp_path, db, GEMINI_OK)
    r = j.message("explain calmly why the sky is blue and not another colour", "panel")
    url, body = sent_items[0]
    assert "gemini-flash-latest:generateContent" in url and fake.calls == []
    assert body["generationConfig"]["thinkingConfig"] == {"thinkingLevel": "low"}
    assert body["generationConfig"]["maxOutputTokens"] == 350
    assert r.data["ai"]["name"].startswith("Gemini Flash")
    # If Gemini fails, Sonnet answers as before.
    import urllib.error
    j2, fake2, _ = mount_gemini(tmp_path / "b", db, urllib.error.URLError("no network"))
    j2.message("explain calmly why the sky is blue and not another colour", "panel")
    assert fake2.calls[0]["model"] == "claude-sonnet-5-5"


def test_answer_short_except_for_what_pida_detail(tmp_path, db):
    j, fake, sent_items = mount_gemini(tmp_path, db, GEMINI_OK)
    j.message("tell me something curious about octopuses", "panel")
    j.message("tell me in detail how octopuses see", "panel")
    assert sent_items[0][1]["generationConfig"]["maxOutputTokens"] == 350
    assert sent_items[1][1]["generationConfig"]["maxOutputTokens"] == 4000
    assert "thinkingConfig" not in sent_items[0][1]["generationConfig"]  # Lite does not think


def test_by_voice_chat_goes_to_gemini_and_home_to_claude(tmp_path, db):
    j, fake, sent_items = mount_gemini(tmp_path, db, GEMINI_OK, ai_mode="medium")  # even if the setting is different
    r = j.message("tell me something curious about octopuses", "voice")
    assert r.via == "gemini" and fake.calls == []
    j.message("what does the NAS need?", "voice")
    assert len(sent_items) == 1 and len(fake.calls) == 1   # home matters stay with Claude


def test_spending_questions_without_ai(tmp_path, db):
    j, fake, sent_items = mount_gemini(tmp_path, db, GEMINI_OK)
    j.message("tell me something curious about octopuses", "panel")
    for phrase in ("why don't you spend tokens", "how much did that cost?", "which model did you use?",
                  "how many tokens have you spent"):
        r = j.message(phrase, "panel")
        assert r.via == "rule:cost_last", phrase
        assert "Gemini Flash-Lite" in r.text and "1100 tokens" in r.text and "This month" in r.text
    assert "I only spend tokens" in j.message("why do you spend so many tokens?", "panel").text
    assert j.message("how much have I spent this month?", "panel").via == "rule:spending"
    assert len(sent_items) == 1 and fake.calls == []


def test_gemini_requested_but_ago_missing_the_home_replies_haiku(tmp_path, db):
    j, fake, sent_items = mount_gemini(tmp_path, db, GEMINI_OK)
    r = j.message("with gemini: what does the NAS need?", "panel")
    assert sent_items == [] and fake.calls[0]["model"] == "claude-haiku-5-5" and r.via == "claude"


def test_gemini_fails_and_replies_claude(tmp_path, db):
    import urllib.error
    j, fake, sent_items = mount_gemini(tmp_path, db, urllib.error.URLError("no network"))
    r = j.message("tell me something curious about octopuses", "panel")
    assert len(sent_items) == 1 and r.via == "claude" and fake.calls[0]["model"] == "claude-haiku-5-5"
    # Empty answer (Google's filter): Claude answers too.
    j2, fake2, _ = mount_gemini(tmp_path / "b", db, {"candidates": [], "usageMetadata": {}})
    assert j2.message("tell me something curious about frogs", "panel").via == "claude"


def test_without_gemini_key_everything_stays_the_same(tmp_path, db):
    j, fake, sent_items = mount_gemini(tmp_path, db, GEMINI_OK, gemini_key="")
    r = j.message("with gemini: tell me something curious about octopuses", "panel")
    assert sent_items == [] and r.via == "claude" and fake.calls[0]["model"] == "claude-haiku-5-5"


def test_does_not_repeat_the_same_call(tmp_path, db):
    """Two identical calls in one turn: the second is not run and the model is told so."""
    j, fake = mount(tmp_path, db, [
        answer([usage("u1", "date_time"), usage("u2", "date_time")], "tool_use"),
        answer([text("It is twelve.")], "end_turn"),
    ])
    j.message("I need to know the exact time please and something else", "panel")
    res = fake.calls[1]["messages"][-1]["content"]
    assert "It is" in res[0]["content"]
    assert res[1]["is_error"] and "same call" in res[1]["content"]
