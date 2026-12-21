"""The weather: temperature and sky now and today's forecast (Open-Meteo, no key).

The city comes from WEATHER_CITY or from the one said in the order.
"""

import json
import os
import urllib.parse
import urllib.request

from .base import Result, tool

SKY = {0: "despejado", 1: "casi despejado", 2: "with some clouds", 3: "nublado",
         45: "with fog", 48: "with fog", 51: "with drizzle", 53: "with drizzle",
         55: "with drizzle", 61: "with rain", 63: "with rain", 65: "with heavy rain",
         71: "with snow", 73: "with snow", 75: "with snow", 80: "with showers",
         81: "with showers", 82: "with heavy showers", 95: "with a storm",
         96: "with a storm", 99: "with a storm"}


def _json(url: str) -> dict:
    with urllib.request.urlopen(url, timeout=8) as r:
        return json.loads(r.read().decode())


def _phrase(city: str, d: dict) -> str:
    """Short spoken answer."""
    a, h = d["current"], d["daily"]
    sky = SKY.get(int(a.get("weather_code", 0)), "variable")
    t = f"In {city} it is {round(a['temperature_2m'])} degrees, {sky}."
    mx, mn = round(h["temperature_2m_max"][0]), round(h["temperature_2m_min"][0])
    t += f" Today between {mn} and {mx}."
    if (h["precipitation_probability_max"][0] or 0) >= 50:
        t += f" {round(h['precipitation_probability_max'][0])}% chance of rain, take an umbrella."
    return t


@tool("weather", "Current weather and today's forecast. \"city\" is optional "
             "(home by default).",
             parameters={"city": {"type": "string"}})
def weather(ctx, params) -> Result:
    city = ((params or {}).get("city") or os.environ.get("WEATHER_CITY") or "Madrid").strip()
    try:
        g = _json("https://geocoding-api.open-meteo.com/v1/search?count=1&language=es&name="
                  + urllib.parse.quote(city))
        if not g.get("results"):
            return Result(f"I can't find \"{city}\" on the map.", ok=False)
        p = g["results"][0]
        d = _json("https://api.open-meteo.com/v1/forecast?latitude=%s&longitude=%s"
                  "&current=temperature_2m,weather_code&timezone=auto&forecast_days=1"
                  "&daily=temperature_2m_max,temperature_2m_min,precipitation_probability_max"
                  % (p["latitude"], p["longitude"]))
        return Result(_phrase(p["name"], d), {"city": p["name"]})
    except Exception:
        return Result("I can't check the weather right now.", ok=False)
