"""Extended catalogue: the most common parts in Arduino and ESP32 kits.

With it almost everything is found in the database (panel search and rules) without
asking the AI. Same format as `common_parts.py`: pins in a row, in the order
silkscreened on the most common module. The order may change between makers: White
says so in the description when that happens often.

Pin types: see `catalog.py`.
"""

from .extended_modules import PARTS_MODULES
from .extended_outputs import PARTS_OUTPUTS
from .extended_sensors import PARTS_SENSORS
from .part_helpers import _s

PARTS_EXTENDED = PARTS_SENSORS + PARTS_OUTPUTS + PARTS_MODULES

__all__ = ["PARTS_EXTENDED", "_s"]
