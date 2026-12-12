# Running coach assistant (Antigravity)

This workspace shares its project guide and skills with Claude Code to avoid duplication.

## Required reading at the start of every conversation

1. Read `CLAUDE.md` for all project rules, scripts, data layout, and conventions.
2. Before giving any training advice, read the personal files listed in `CLAUDE.md` under `athlete/` (`profile.md`, `current-plan.md`, `journal.md`, `goals.md`, `coach-review.md`, and when planning/judging sessions: `method.md`, `session-templates.md`, `history.md`).

## Shared skills

The coaching skills (`sync`, `review`, `session`, `adjust`, `coach-feedback`) are shared directly from `.claude/skills/` via `.agents/skills.json`.

## Antigravity-specific notes

- **Google Drive uploads (`gdrive` plugin):** When the `gdrive` plugin CLI is installed and signed in, prefer it over Playwright browser login (`scripts/upload_polar_drive.py`) for uploading new FIT files from `data/polar/` and backup archives from `data/backups/` to the folder ID configured in `config/drive.json`:
  - Check existing files first with `gdrive readonly search --parent-id <folder_id> ...` and upload only missing files with `gdrive mutate upload <file> --parent <folder_id>`.
  - For athlete notes backups, run `py -3 scripts/backup_athlete.py --no-upload` to create the zip, then upload it with `gdrive mutate upload`.
- **Sandboxed local commands:** On Windows, `py -3` may fail inside the terminal sandbox when reading the Python Launcher registry; invoke the installed `python.exe` directly for local-only commands (`build_dataset.py`, `report.py`, `harness.py`, unit tests, `backup_athlete.py --no-upload`), and only run network/browser scripts (`update_polar.py`, `fetch_polar.py`, `fetch_weather.py`, and approved `push_polar.py`) outside the sandbox.

## Critical guardrails (also in `CLAUDE.md`)

- **Public repo:** Never commit `data/`, `athlete/`, `config/drive.json`, browser profiles, or personal analysis. Commit only when asked, via pull requests with conventional commit messages.
- **No credentials:** Never ask for, type, read, or store Polar or Google passwords.
- **No Polar writes without approval:** Never call Polar write endpoints (`scripts/push_polar.py --apply` / `POST /api/trainingtarget`) without the user's explicit go-ahead.
- **Human coach authority:** Respect whoever owns the active plan in `athlete/current-plan.md` (human coach's TrainingPeaks plan through end of 2026; rolling harness + optional direct Polar push from 28 Dec onward).
