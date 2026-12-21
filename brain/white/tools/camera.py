"""Turning the server's camera on and off (see camera.py)."""

from ..camera import WithoutCamera
from ..gaps import no_available
from .base import Result, tool


@tool(
    "use_camera",
    "Turns on or off the camera plugged into the server, when the user asks. "
    "The image is seen in the panel and is not recorded.",
    parameters={"turn_on": {"type": "boolean", "description": "true to turn on, false to turn off"},
                "size": {"type": "integer", "description": "size of the image in the panel, from 1 to 4"}},
    required=[],
    control=True,          # the log records when it was turned on or off (never the image)
    level="admin",
)
def use_camera(ctx, params) -> Result:
    camera = ctx.camera
    if camera is None:
        return no_available("camera")
    if "size" in params:
        try:
            settings = camera.adjust({"size": params["size"]})
        except ValueError as e:
            return Result(str(e), {})
        return Result("Fact.", {"camera": settings})
    turn_on = bool(params.get("turn_on"))
    try:
        status = camera.put(turn_on)
    except WithoutCamera:
        return no_available("camera")
    if turn_on:
        return Result("Camera on. It is in the panel, with its indicator in sight.",
                         {"camera": status})
    return Result("Camera off.", {"camera": status})
