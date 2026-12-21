"""Simple orders solved with rules, without calling any AI (0 tokens).

Each rule is a regular expression plus a function. The first one that fits wins.
If none fits, `resolve()` returns None and the request goes on to Claude.

Rules use the same tools as Claude, through `ctx.white.run()`, so confirmations
and the action log apply to both.

| Module          | Orders about                                                    |
|-----------------|-----------------------------------------------------------------|
| `base.py`       | shared types and text helpers                                   |
| `control.py`    | yes / no, undo, unfinished tasks, job queue, White's own state  |
| `chat.py`       | greetings, small talk, help                                     |
| `information.py`| time, weather, spending, alerts, bots, encyclopedia             |
| `notes.py`      | reminders, facts, notes, diary, strongbox, files                |
| `machines.py`   | services, containers, packages, power and terminal of machines  |
| `eyes.py`       | camera and screen watching                                      |
| `workshop.py`   | parts, projects, 3D models, exploded view                       |
| `flipper.py`    | the "how is a Flipper Zero built" demo                          |
| `desktop.py`    | windows of the desktop app                                      |
| `resolver.py`   | the ordered list of rules and `resolve()`                       |

To add an order: write the function and the `Rule(...)` in the module of its
subject. More specific rules go before more general ones.
"""

from .base import Answer, Context, Rule, clean, normalize
from .resolver import RULES, is_simulation, resolve

__all__ = ["Answer", "Context", "RULES", "Rule", "clean", "is_simulation", "normalize", "resolve"]
