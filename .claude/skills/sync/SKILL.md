---
name: sync
description: Download new Polar Flow sessions, refresh session details and planned targets, rebuild the analysis dataset, fetch weather, and summarise what is new. Use when the user asks to update, sync or pull workouts.
---

# Sync workouts

1. Download new sessions:
   `py -3 scripts/update_polar.py --headless`
   If it says Polar is not signed in, run `py -3 scripts/update_polar.py` without `--headless` and tell the
   user to sign in in the browser window that opens. Never handle the password.
   Upload any new FIT files to Google Drive (via the `gdrive` plugin CLI if installed, otherwise
   `py -3 scripts/upload_polar_drive.py` — do not block if Drive is not signed in).
2. Fetch details for recent sessions: `py -3 scripts/fetch_polar.py details`
3. Refresh planned targets: `py -3 scripts/fetch_polar.py targets`
4. Rebuild the dataset: `py -3 scripts/analysis/build_dataset.py`
5. Fetch hourly weather for any new outdoor GPS runs: `py -3 scripts/analysis/fetch_weather.py`
6. Show what happened: `py -3 scripts/analysis/report.py plan --days 14` and
   `py -3 scripts/analysis/report.py weeks --weeks 4` (and `py -3 scripts/planning/harness.py show` when
   the rolling harness owns the active plan).
7. Summarise for the user in a few sentences: new sessions, whether they matched the planned targets,
   weather context (noting it as a possible factor, not an automatic excuse), anything unusual (missed
   sessions, much higher heart rate than usual for the pace, very long or short runs), and what is planned
   next. Read `athlete/current-plan.md` and the latest `athlete/journal.md` entries first so the summary is
   in context.
8. If the user explains something (felt ill, skipped because of travel, how conditions felt), add a dated
   entry to `athlete/journal.md` and back up `athlete/` to Drive.
