import logging
import time
from datetime import date

import requests

URL = "https://api.open-meteo.com/v1/forecast"
CACHE_SECONDS = 30 * 60  # ask Open-Meteo again after 30 minutes
RETRY_SECONDS = 5 * 60  # after a failure, wait 5 minutes before asking again
KEEP_SECONDS = 6 * 60 * 60  # an older answer may still be shown for 6 hours
UNAVAILABLE = {"ok": False, "message": "Weather is unavailable right now."}
_cache = {}  # place -> (time it was saved, weather)
_failed = {}  # place -> time of the last failure
log = logging.getLogger(__name__)


def last_good_answer(place):
    """Return the saved answer if it is not too old, else the friendly message.

    On the free plan Render shares its internet address with other apps, so
    Open-Meteo sometimes refuses us with 429 Too Many Requests. An answer from
    a few hours ago is still more useful than no weather.
    """
    if place in _cache:
        saved_at, weather = _cache[place]
        if time.time() - saved_at < KEEP_SECONDS:
            return weather
    return UNAVAILABLE


def get_weather(latitude=14.60, longitude=120.98, name="Manila"):
    """Return today's forecast, reusing a recent answer when possible."""
    place = (latitude, longitude)
    if place in _cache:
        saved_at, weather = _cache[place]
        if time.time() - saved_at < CACHE_SECONDS:
            return weather
    # Do not make every page wait for a service that just failed.
    if time.time() - _failed.get(place, 0) < RETRY_SECONDS:
        return last_good_answer(place)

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
        # Visitors never see the error itself; it goes to the server log,
        # for example "429 Client Error: Too Many Requests".
        log.warning("Open-Meteo failed: %s", error)
        _failed[place] = time.time()
        return last_good_answer(place)

    _cache[place] = (time.time(), weather)
    _failed.pop(place, None)
    return weather
