import logging
import time
from datetime import date

import requests

URL = "https://api.open-meteo.com/v1/forecast"
CACHE_SECONDS = 30 * 60
UNAVAILABLE = {"ok": False, "message": "Weather is unavailable right now."}
_cache = {}
log = logging.getLogger(__name__)


def get_weather(latitude=14.60, longitude=120.98, name="Manila"):
    """Return today's forecast, reusing a recent answer when possible."""
    place = (latitude, longitude)
    if place in _cache:
        saved_at, weather = _cache[place]
        if time.time() - saved_at < CACHE_SECONDS:
            return weather

    params = {
        "latitude": latitude,
        "longitude": longitude,
        "daily": "temperature_2m_max,precipitation_sum",
        "timezone": "auto",
        "forecast_days": 1,
    }
    try:
        response = requests.get(URL, params=params, timeout=5)
        response.raise_for_status()
        daily = response.json()["daily"]
        weather = {
            "ok": True,
            "place": name,
            "date": daily.get("time", [date.today().isoformat()])[0],
            # float() refuses an empty value, so "None °C" is never shown.
            "max_temperature": float(daily["temperature_2m_max"][0]),
            "rain_mm": float(daily["precipitation_sum"][0]),
        }
    except (
        requests.RequestException,  # no connection, timeout or an error status
        AttributeError,  # the rest: an answer with missing or wrong data
        IndexError,
        KeyError,
        TypeError,
        ValueError,
    ) as error:
        # Users only see the friendly message; the reason goes to the server
        # log, for example "429 Client Error: Too Many Requests".
        log.warning("Open-Meteo failed: %s", error)
        return UNAVAILABLE

    _cache[place] = (time.time(), weather)
    return weather
