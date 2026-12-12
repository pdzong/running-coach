import sys
import unittest
from pathlib import Path

ANALYSIS = Path(__file__).resolve().parents[2] / "scripts" / "analysis"
sys.path.insert(0, str(ANALYSIS))

from fetch_weather import condition_tags, format_weather, format_weather_short, parse_hourly_entry  # noqa: E402


class WeatherTest(unittest.TestCase):
    def test_parse_hourly_snowy_entry_and_tags(self):
        hourly = {
            "time": ["2026-12-12T07:00", "2026-12-12T08:00"],
            "temperature_2m": [-0.3, 0.2],
            "apparent_temperature": [-5.4, -4.0],
            "relative_humidity_2m": [89, 85],
            "precipitation": [0.2, 0.0],
            "rain": [0.0, 0.0],
            "snowfall": [0.2, 0.0],
            "snow_depth": [0.02, 0.02],
            "wind_speed_10m": [19.0, 15.0],
            "wind_gusts_10m": [34.0, 26.0],
            "weather_code": [71, 3],
        }
        entry = parse_hourly_entry(hourly, "2026-12-12T07:00")
        self.assertIsNotNone(entry)
        self.assertEqual(entry["label"], "light snow")
        self.assertEqual(entry["snow_depth_cm"], 2.0)
        self.assertEqual(entry["tags"], ["snow", "freezing"])
        self.assertIn("snow depth 2 cm", format_weather(entry))
        self.assertEqual(format_weather_short(entry), "0°C, snow")

    def test_heat_and_wind_tags(self):
        entry = {
            "temp_c": 26.5,
            "feels_c": 28.0,
            "humidity": 65,
            "precip_mm": 0.0,
            "rain_mm": 0.0,
            "snowfall_cm": 0.0,
            "snow_depth_cm": 0.0,
            "wind_kmh": 27.0,
            "gusts_kmh": 42.0,
            "code": 0,
            "label": "clear",
        }
        self.assertEqual(condition_tags(entry), ["hot", "windy"])

    def test_mild_dry_conditions_have_no_context_flags(self):
        entry = {
            "temp_c": 11.0,
            "feels_c": 9.5,
            "humidity": 60,
            "precip_mm": 0.0,
            "rain_mm": 0.0,
            "snowfall_cm": 0.0,
            "snow_depth_cm": 0.0,
            "wind_kmh": 8.0,
            "gusts_kmh": 14.0,
            "code": 1,
            "label": "mainly clear",
        }
        self.assertEqual(condition_tags(entry), [])
        self.assertNotIn("context:", format_weather(entry))


if __name__ == "__main__":
    unittest.main()
