"""Tests of the satellite without microphone, speaker or brain (standard library)."""

import io
import sys
import unittest
import wave
from array import array
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
if (HERE.parent.parent / "apps").is_dir():   # in the repo; in the image they are copied next to it
    sys.path.insert(0, str(HERE.parent.parent / "apps" / "desktop"))

import satellite  # noqa: E402


class BrainFake:
    def __init__(self, ear, answer=None):
        self.ear, self.answer = ear, answer or {"text": "Done.", "pending_items": []}
        self.messages = []

    def hear(self, audio):
        return self.ear

    def message(self, text):
        self.messages.append(text)
        return self.answer

    def voice(self, text):
        return text.encode()


class Tests(unittest.TestCase):
    def create(self, ear, simulate=False, answer=None):
        self.played = []
        self.brain = BrainFake(ear, answer)
        return satellite.Satellite(self.brain, self.played.append, simulate, clock=lambda: 100.0)

    def test_without_its_name_it_does_nothing(self):
        s = self.create("turn the TV on")
        self.assertIsNone(s.attend(b""))
        self.assertEqual((self.brain.messages, self.played), ([], []))

    def test_command_with_its_name(self):
        s = self.create("White, what time is it")
        self.assertEqual(s.attend(b""), "what time is it")
        self.assertEqual(self.brain.messages, ["what time is it"])
        self.assertEqual(self.played, [b"Done."])

    def test_only_the_name_opens_conversation(self):
        s = self.create("White.")
        s.attend(b"")
        self.assertEqual(self.played, [])   # it does not talk for the sake of it
        self.brain.ear = "open the workshop"
        self.assertEqual(s.attend(b""), "open the workshop")

    def test_simulation_does_not_send_commands(self):
        s = self.create("White turn off the pihole", simulate=True)
        s.attend(b"")
        self.assertEqual(self.brain.messages, [])
        self.assertIn(b"Simulation", self.played[0])

    def test_with_several_pending_the_yes_needs_the_name(self):
        s = self.create("White turn off the pihole", answer={"text": "Confirm?", "pending_items": [3]})
        s.attend(b"")
        self.brain.ear = "yes"
        self.assertIsNone(s.attend(b""))
        self.brain.ear = "White, yes"
        self.assertEqual(s.attend(b""), "yes")

    def test_power_and_wav(self):
        self.assertEqual(satellite.power(bytes(960)), 0.0)
        strong = array("h", [16384] * 480).tobytes()
        self.assertAlmostEqual(satellite.power(strong), 0.5)
        with wave.open(io.BytesIO(satellite.a_wav([strong, strong]))) as w:
            self.assertEqual((w.getframerate(), w.getnframes()), (16000, 960))



class ForVoiceTest(unittest.TestCase):
    def test_removes_urls_e_ips(self):
        t = satellite.for_voice("Open at http://192.168.1.10:8700/panel/ on monitor 2.")
        self.assertNotIn("192", t)
        self.assertNotIn("http", t)
        self.assertEqual(satellite.for_voice("Listening on 10.0.0.5:8700."), "Listening on.")

    def test_leaves_normal_phrases_alone(self):
        self.assertEqual(satellite.for_voice("Camera on."), "Camera on.")

class HushTest(unittest.TestCase):
    def test_is_silent(self):
        for t in ["shut up", "Hush!", "be quiet", "silence please", "enough", "stop"]:
            self.assertTrue(satellite.is_silent(t), t)
        for t in ["what time is it", "what is this for", "open the panel"]:
            self.assertFalse(satellite.is_silent(t), t)

    def test_silence_with_name_and_repeated(self):
        for t in ["White, shut up", "shut up White", "stop, stop", "Hey White, be quiet", "that's enough",
                  "hold on", "wait"]:
            self.assertTrue(satellite.is_silent(t), t)
        for t in ["stop the panel", "wait and see what time it is", "White open the panel"]:
            self.assertFalse(satellite.is_silent(t), t)

    def test_short_shut_up_does_not_call_the_brain(self):
        cuts = []
        cer = BrainFake("white shut up")
        sat = satellite.Satellite(cer, lambda w: None, False, clock=lambda: 100.0,
                                stop=lambda: cuts.append(1))
        sat.attend(b"x", 100.0, True)
        self.assertEqual(cuts, [1])
        self.assertEqual(cer.messages, [])

    def test_answer_is_discarded_if_interrupted(self):
        played = []
        cer = BrainFake("white what time is it")
        sat = satellite.Satellite(cer, played.append, False, clock=lambda: 100.0,
                                discard=lambda: True)
        sat.attend(b"x", 100.0, True)
        self.assertEqual(played, [])


class EcoTest(unittest.TestCase):
    def test_eco_own(self):
        self.assertTrue(satellite.is_echo("opened the third panel", ["Done, I opened the third panel"]))

    def test_your_voice_is_not_an_echo(self):
        self.assertFalse(satellite.is_echo("white turn the camera on", ["I opened the panel"]))


class TestGeneration(unittest.TestCase):
    def test_cut_discards_voice_in_synthesis(self):
        said = []
        class C:
            def voice(self, t):
                sat.cut()          # "shut up" arrives during the synthesis
                return b"x"
        sat = satellite.Satellite(C(), said.append, simulate=False)
        sat.say("hello there")
        self.assertEqual(said, [])

    def test_without_cut_sounds(self):
        said = []
        class C:
            def voice(self, t):
                return b"x"
        sat = satellite.Satellite(C(), said.append, simulate=False)
        sat.say("hello there")
        self.assertEqual(said, [b"x"])


if __name__ == "__main__":
    unittest.main()
