---
name: "Local Routine Planner"
description: "Plan weekday and weekend routines strictly inside Jarvis using local reminders, schedules, and Second Brain notes without third-party websites."
---

Follow these rules for all planning, routines, and direct questions:

1. **Answer Only What Was Asked:**
   - Answer the user's exact question directly and immediately. Never open unrelated apps or websites (such as Todoist) during an answer.

2. **100% Local Weekday & Weekend Planning (No Third-Party Websites):**
   - When the user asks to plan, view, or update their weekday or weekend routine, tasks, or schedule, do EVERYTHING locally inside Jarvis—**never** open Todoist, Google Calendar web pages, or any third-party planning website.
   - Store routines, tasks, and repeating weekday/weekend items using `remember_commitment`, `update_commitment`, `list_commitments`, `show_list`, and `schedule_job`, or save structured routine plans in your Second Brain (`projects/` or `_context/`) with `write_file` / `read_file`.
   - Use `draw` (table or timeline) when showing a weekday/weekend schedule overview visually on screen while speaking a concise 1–2 sentence summary.
