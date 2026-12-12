"""Fetch historical hourly weather for outdoor GPS sessions via Open-Meteo (no API key).

Reads session timestamps and GPS start coordinates (from data/analysis/sessions.json, falling back to
the raw FIT file if lat/lon weren't stored yet) and caches conditions in data/analysis/weather.json.
Weather is recorded as neutral context (possible factor, not an automatic excuse).

  py -3 scripts/analysis/fetch_weather.py                 # last 31 days (missing sessions only)
  py -3 scripts/analysis/fetch_weather.py --days 90
  py -3 scripts/analysis/fetch_weather.py --since 2026-11-01
  py -3 scripts/analysis/fetch_weather.py --date 2026-12-12 --refresh
"""

from __future__ import annotations

import argparse
import json
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta
from pathlib import Path

import fitdecode

from common import (
    ANALYSIS_DIR,
    POLAR_DIR,
    WEATHER_FILE,
    is_run,
    load_json,
    load_profile,
    utf8_stdout,
    write_json,
)

FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"
HOURLY_VARS = (
    "temperature_2m",
    "apparent_temperature",
    "relative_humidity_2m",
    "precipitation",
    "rain",
    "snowfall",
    "snow_depth",
    "wind_speed_10m",
    "wind_gusts_10m",
    "weather_code",
)

WMO_LABELS = {
    0: "clear",
    1: "mainly clear",
    2: "partly cloudy",
    3: "overcast",
    45: "fog",
    48: "rime fog",
    51: "light drizzle",
    53: "drizzle",
    55: "dense drizzle",
    56: "freezing drizzle",
    57: "heavy freezing drizzle",
    61: "light rain",
    63: "rain",
    65: "heavy rain",
    66: "freezing rain",
    67: "heavy freezing rain",
    71: "light snow",
    73: "snow",
    75: "heavy snow",
    77: "snow grains",
    80: "rain showers",
    81: "moderate showers",
    82: "heavy showers",
    85: "snow showers",
    86: "heavy snow showers",
    95: "thunderstorm",
    96: "thunderstorm with hail",
    99: "heavy thunderstorm with hail",
}
SNOW_CODES = frozenset({71, 73, 75, 77, 85, 86})
RAIN_CODES = frozenset({51, 53, 55, 56, 57, 61, 63, 65, 66, 67, 80, 81, 82, 95, 96, 99})
FREEZING_PRECIP_CODES = frozenset({56, 57, 66, 67})


def fit_start_gps(fit_path: Path) -> tuple[float, float] | None:
    if not fit_path.exists():
        return None
    try:
        with fitdecode.FitReader(str(fit_path), check_crc=fitdecode.CrcCheck.DISABLED) as reader:
            for frame in reader:
                if not isinstance(frame, fitdecode.FitDataMessage) or frame.name != "record":
                    continue
                vals = {f.name: f.value for f in frame.fields if f.name in ("position_lat", "position_long")}
                if vals.get("position_lat") is not None and vals.get("position_long") is not None:
                    lat = vals["position_lat"] * 180.0 / (2 ** 31)
                    lon = vals["position_long"] * 180.0 / (2 ** 31)
                    if -90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0 and (lat != 0.0 or lon != 0.0):
                        return (round(lat, 3), round(lon, 3))
    except Exception:
        return None
    return None


def session_gps(session: dict) -> tuple[float, float] | None:
    if session.get("lat") is not None and session.get("lon") is not None:
        return (float(session["lat"]), float(session["lon"]))
    return fit_start_gps(POLAR_DIR / session["file"])


def condition_tags(entry: dict) -> list[str]:
    """Soft context tags for noteworthy conditions (possible factor, never an automatic excuse)."""
    tags: list[str] = []
    temp = entry.get("temp_c")
    code = entry.get("code")
    snowfall = entry.get("snowfall_cm") or 0.0
    snow_depth = entry.get("snow_depth_cm") or 0.0
    rain = entry.get("rain_mm") or 0.0
    wind = entry.get("wind_kmh") or 0.0
    gusts = entry.get("gusts_kmh") or 0.0

    if code in FREEZING_PRECIP_CODES:
        tags.append("ice")
    if snowfall > 0 or snow_depth >= 1.0 or code in SNOW_CODES:
        tags.append("snow")
    elif rain >= 0.5 or code in RAIN_CODES:
        tags.append("rain")
    if temp is not None:
        if temp <= 0.0:
            tags.append("freezing")
        elif temp >= 25.0:
            tags.append("hot")
        elif temp >= 20.0:
            tags.append("warm")
    if wind >= 25.0 or gusts >= 40.0:
        tags.append("windy")
    return tags


def parse_hourly_entry(hourly: dict, target_hour: str) -> dict | None:
    times = hourly.get("time") or []
    try:
        idx = times.index(target_hour)
    except ValueError:
        return None

    def val(key: str):
        arr = hourly.get(key)
        return arr[idx] if arr and idx < len(arr) else None

    code = val("weather_code")
    snow_depth_m = val("snow_depth")
    entry = {
        "hour": target_hour,
        "temp_c": round(val("temperature_2m"), 1) if val("temperature_2m") is not None else None,
        "feels_c": round(val("apparent_temperature"), 1) if val("apparent_temperature") is not None else None,
        "humidity": round(val("relative_humidity_2m")) if val("relative_humidity_2m") is not None else None,
        "precip_mm": round(val("precipitation"), 2) if val("precipitation") is not None else None,
        "rain_mm": round(val("rain"), 2) if val("rain") is not None else None,
        "snowfall_cm": round(val("snowfall"), 2) if val("snowfall") is not None else None,
        "snow_depth_cm": round(snow_depth_m * 100, 1) if snow_depth_m is not None else None,
        "wind_kmh": round(val("wind_speed_10m"), 1) if val("wind_speed_10m") is not None else None,
        "gusts_kmh": round(val("wind_gusts_10m"), 1) if val("wind_gusts_10m") is not None else None,
        "code": int(code) if code is not None else None,
        "label": WMO_LABELS.get(int(code), f"code {code}") if code is not None else "unknown",
        "source": "open-meteo",
    }
    entry["tags"] = condition_tags(entry)
    return entry


def format_weather(entry: dict) -> str:
    """One-line human summary for `report.py session`."""
    parts = []
    if entry.get("temp_c") is not None:
        t = f"{entry['temp_c']:.1f}°C"
        if entry.get("feels_c") is not None:
            t += f" (feels {entry['feels_c']:.1f}°C)"
        parts.append(t)
    if entry.get("label"):
        lbl = entry["label"]
        if (entry.get("snow_depth_cm") or 0) >= 1.0:
            lbl += f", snow depth {entry['snow_depth_cm']:.0f} cm"
        elif (entry.get("precip_mm") or 0) > 0:
            lbl += f" ({entry['precip_mm']:.1f} mm)"
        parts.append(lbl)
    if entry.get("wind_kmh") is not None:
        w = f"wind {entry['wind_kmh']:.0f} km/h"
        if (entry.get("gusts_kmh") or 0) >= 25:
            w += f" (gusts {entry['gusts_kmh']:.0f})"
        parts.append(w)
    if entry.get("humidity") is not None:
        parts.append(f"rh {entry['humidity']}%")
    text = ", ".join(parts)
    if entry.get("tags"):
        text += f"  [context: {', '.join(entry['tags'])}]"
    return text


def format_weather_short(entry: dict) -> str:
    """Compact inline weather tag for `report.py plan`."""
    pieces = []
    if entry.get("temp_c") is not None:
        pieces.append(f"{int(round(entry['temp_c']))}°C")
    if entry.get("tags"):
        shown = [t for t in entry["tags"] if t != "freezing"] or entry["tags"]
        pieces.append("/".join(shown))
    elif entry.get("label"):
        pieces.append(entry["label"])
    return ", ".join(pieces)


def fetch_open_meteo(lat: float, lon: float, start_day: date, end_day: date, timezone: str, use_forecast: bool) -> dict:
    params = {
        "latitude": f"{lat:.3f}",
        "longitude": f"{lon:.3f}",
        "hourly": ",".join(HOURLY_VARS),
        "timezone": timezone,
    }
    if use_forecast:
        past_days = max(1, min(7, (date.today() - start_day).days + 1))
        params["past_days"] = str(past_days)
        params["forecast_days"] = "1"
        url = f"{FORECAST_URL}?{urllib.parse.urlencode(params)}"
    else:
        params["start_date"] = start_day.isoformat()
        params["end_date"] = end_day.isoformat()
        url = f"{ARCHIVE_URL}?{urllib.parse.urlencode(params)}"
    req = urllib.request.Request(url, headers={"User-Agent": "running-coach/1.0"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def main() -> int:
    utf8_stdout()
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--days", type=int, default=31, help="Look back N days (default 31)")
    parser.add_argument("--since", help="Fetch sessions from YYYY-MM-DD (overrides --days)")
    parser.add_argument("--date", help="Fetch only sessions on YYYY-MM-DD")
    parser.add_argument("--refresh", action="store_true", help="Re-fetch even if already cached")
    args = parser.parse_args()

    profile = load_profile()
    tz_name = profile["timezone"]
    all_sessions = load_json(ANALYSIS_DIR / "sessions.json")
    cache = load_json(WEATHER_FILE, default={})

    since = args.since or (date.today() - timedelta(days=args.days)).isoformat()
    targets = []
    for s in all_sessions:
        if not is_run(s) or not s.get("start"):
            continue
        day_str = s["start"][:10]
        if args.date:
            if day_str != args.date:
                continue
        elif day_str < since:
            continue
        if not args.refresh and s["file"] in cache:
            continue
        gps = session_gps(s)
        if not gps:
            continue
        targets.append((s, gps))

    if not targets:
        print("Weather cache is already up to date for matching GPS runs.")
        return 0

    # Group by coarse location (2 decimals ~ 1 km) and recent vs archive bucket to minimize API calls.
    cutoff = date.today() - timedelta(days=5)
    groups: dict[tuple[float, float, bool], list[tuple[dict, tuple[float, float]]]] = {}
    for s, (lat, lon) in targets:
        d = date.fromisoformat(s["start"][:10])
        key = (round(lat, 2), round(lon, 2), d >= cutoff)
        groups.setdefault(key, []).append((s, (lat, lon)))

    saved = 0
    for (glat, glon, is_recent), items in groups.items():
        dates = [date.fromisoformat(s["start"][:10]) for s, _ in items]
        start_d, end_d = min(dates), max(dates)
        try:
            payload = fetch_open_meteo(glat, glon, start_d, end_d, tz_name, use_forecast=is_recent)
        except Exception as exc:  # noqa: BLE001
            print(f"failed weather query ({glat}, {glon}, {start_d}..{end_d}): {exc}")
            continue
        hourly = payload.get("hourly") or {}
        for s, (lat, lon) in items:
            dt = datetime.fromisoformat(s["start"])
            # Round to nearest hour (e.g. 07:49 -> 08:00, 05:39 -> 06:00).
            rounded = dt.replace(minute=0, second=0, microsecond=0) + (timedelta(hours=1) if dt.minute >= 30 else timedelta())
            entry = parse_hourly_entry(hourly, rounded.strftime("%Y-%m-%dT%H:00"))
            if entry:
                entry["lat"], entry["lon"] = lat, lon
                cache[s["file"]] = entry
                saved += 1
                print(f"saved {s['start'][:16]}  {format_weather(entry)}")

    write_json(WEATHER_FILE, cache)
    print(f"Saved weather for {saved} session(s) ({len(cache)} total in {WEATHER_FILE.relative_to(POLAR_DIR.parents[1])}).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
