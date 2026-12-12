---
name: coach-feedback
description: Apply feedback from the human coach to the training framework - update the athlete notes, plans and skills, record verdicts in athlete/coach-review.md, and log the changes. Use when the user brings back the coach's comments, answers or decisions, or wants to prepare items for the coach to review.
---

# Coach feedback

The human coach's verdicts outrank this assistant's proposals. `athlete/coach-review.md` lists the items under
review (R-nn), their status and the verdicts.

## Applying feedback

1. Read `athlete/coach-review.md` and the files each item points to.
2. Match each piece of feedback to an item. If it doesn't fit any, add a new item (next R-nn number) with
   status `open`.
3. For each item, record the verdict: the coach's words (quote, Polish is fine) plus a one-line English summary.
   Set the status: `accepted`, `changed`, `rejected` or `open`. If something is ambiguous, ask the user rather
   than guess, and leave the item `open`.
4. Apply the change where it belongs:
   - methods, rules, glossary: `athlete/method.md`
   - session types, progressions, disruption rules: `athlete/session-templates.md`
   - paces, zones: `athlete/profile.md`, and `athlete/profile.json` if heart-rate settings change
   - targets: `athlete/goals.md`; calendar and blocks: `athlete/current-plan.md`
   - how Claude reviews, analyses or adjusts: the matching `.claude/skills/*/SKILL.md`. Keep skills generic: no
     personal numbers, names or results in skill files (the repo is public); personal values belong in athlete/.
   - checks that should be computed every time: propose a change to `scripts/analysis/` instead of prose.
   Mark text that came from the coach as "(coach, YYYY-MM-DD)" so later sessions know it is verified.
5. Add a change-log line at the top of the change log in `coach-review.md` (date, items, files changed) and a
   short entry in `athlete/journal.md`.
6. Run `py -3 scripts/backup_athlete.py`. If skill or script files changed, tell the user these are repo changes
   and offer a pull request (conventional commit message); do not commit unless asked.
7. Summarise for the user: which items are settled, what changed, and what is still open for the next
   conversation with the coach.

## Preparing proposals for the coach

The coach is not sent questionnaires. Proposals are concrete plans written as the athlete's own ideas, and his
reactions verify the framework.

1. Pick checklist items in `coach-review.md` that are still `pending` or `open` and group them around one
   natural topic (the next training block, a race build-up, how to handle a missed week).
2. Write `athlete/proposals/P-nn-<topic>.md` with:
   - a short message in the coach's language, ready to send: the big picture first (phases, dates, top weekly
     km), then the key features of each phase in a few bullets, ending with an open "what would you change?";
     use the coach's own session names from `athlete/method.md`;
   - the weekly detail and reasoning behind it, for later Claude sessions (not part of the message);
   - the checklist items it covers, and a "Coach's response" section left empty.
3. Add the proposal to the Proposals table in `coach-review.md` and to the change log.

When the answer comes back, paste it into the proposal's "Coach's response" section, then apply it with the
steps above. Silence on a point is not acceptance: leave those items `open` unless the coach approved the
proposal as a whole.
