---
name: adjust
description: Handle unplanned events - injury, pain, illness, bad weather, travel, work or family events, missed sessions - by recording them and adapting the rolling training plan. Use when the user reports something that disrupts training.
---

# Adjust the plan for an event

1. Read `athlete/current-plan.md`, `athlete/journal.md`, `athlete/goals.md` and the disruption guidelines at the
   end of `athlete/session-templates.md`.
2. Understand the event. Ask only what changes the decision:
   - Injury or pain: where, since when, during or after running, does it change your stride, does it persist
     the next day, getting better or worse.
   - Illness: fever, chest or only above the neck, days off so far.
   - Weather / surface: snow, ice, heat, or high wind — and whether a safe surface or treadmill is available.
   - Life events or travel: dates, what is possible (time per day, treadmill, terrain).
3. Safety first: pain that changes gait, persists or worsens, swelling, or any chest symptoms → recommend
   stopping running and seeing a physio or doctor. Do not diagnose.
4. Check recent load and upcoming schedule: `py -3 scripts/analysis/report.py weeks --weeks 6`,
   `py -3 scripts/analysis/report.py plan --days 14`, and `py -3 scripts/planning/harness.py show`.
5. Propose a concrete adjustment with a short reason for each change: which sessions to skip, move, swap for
   weather, deload, or reflow after a disruption. Keep the block's intent and demanding standard where possible;
   never stack missed sessions.
6. While the human coach owns the plan (as stated in `current-plan.md`), present the proposal as a note for the
   coach and a suggestion for the user. When the rolling harness owns the plan, apply the agreed adjustment with:
   - `py -3 scripts/planning/harness.py adapt skip|move|weather|deload|disruption ... --reason "..."`
   and show the updated 1–2 week window (plus any reflowed future weeks). If Polar push is wanted, preview with
   `py -3 scripts/push_polar.py --from ... --days 7` and wait for explicit approval before `--apply`.
7. After the user agrees: add a dated entry to `athlete/journal.md` (event, decision, why), update
   `athlete/current-plan.md` if needed, and back up `athlete/` to Drive.
