# ModeSwitch — Specification

**Status:** v2 ribbon, timeline and review panel built (2026-10-13). Minimise, per-day project totals in review, and autostart added (2026-10-20). Ribbon reserves its screen space and can be dragged to any monitor edge (2026-10-21). Outlook sync working through classic Outlook (2026-10-22); Microsoft Graph route built but waiting on IT admin consent. Themes, fuller Settings and a multi-purpose tracker chart added (2026-10-27). End of day locked to the 8h mark, with a hollow node marking the mark, and Break projects that count like lunch (2026-11-02). Autostart on wake and unlock (2026-11-03). Minimise from the screen corner and edge; tracker bar view and all-projects view; overlapping meetings, Connect to Outlook page and Getting started guide (2026-11-05). Paid toggle per project, and holidays counted in the All projects totals (2026-11-16). Leave page for holidays, bank holidays and bonus days (2026-12-08). Full-day briefcase for work travel and works dos; holidays drawn as a yellow fill in review (2026-12-09). Pomodoro timer on the ribbon, replacing the minimise arrow (2026-12-17). Last updated 2026-12-17.

This file is the source of truth for what ModeSwitch is meant to do. Read it before changing the code. When a decision is made or a preference stated, record it here (section 11) in the same change as the code.

Markers used below:

- **[decided]** — stated by Patrick. Do not change without asking.
- **[assumed]** — a gap filled in by Claude. Safe to build on, but Patrick has not confirmed it.
- **[open]** — needs an answer before that part is built. Collected in section 10.

---

## 1. Purpose

ModeSwitch is a personal Windows desktop tool for logging which project Patrick's attention is on through the working day, so that time per project code can be read off at the end of the day or week. It also tracks arrival, lunch, departure, and the running credit or debit against an 8-hour day.

It records what the time was **actually spent on**. Only one thing can be logged at any moment, so sections never overlap **[decided]**. The calendar is a guide to draw against, not the log itself.

What carries over from v1 **[decided]**: the principle — a day made of time blocks, each assigned to a project, with in / lunch / out times and credits — and any v1 functions and fields that still apply (section 12).

What changes in v2 **[decided]**: the UI becomes a vertical ribbon with a draggable day timeline, and Outlook meetings are shown behind it.

## 2. Platform and stack

- Windows 11, single user, single machine.
- Python 3.11, PyQt6, SQLite, pywin32 (also reads the calendar through classic Outlook), msal (Microsoft sign-in, for the dormant Graph route). Packaged with PyInstaller. **[assumed: v2 keeps this stack]**
- Database at `%LOCALAPPDATA%\ModeSwitch\modeswitch.db`.
- **[decided]** The tray menu has **Refresh**, which restarts ModeSwitch so changes are picked up without closing and starting it by hand. **[assumed]** It closes the app and launches a fresh copy the same way autostart does, handing over the single-instance lock. It does not ask "Save out time?", since edits are saved as they are made and a restart is not the end of the day.
- **[decided]** Colleagues' copies update themselves from GitHub (`Othrwy/ModeSwitch`, branch `main`), since it is shared through that repo. **[assumed]**
  - Copies are installed with `git clone`, so an update is a `git pull`. The app fetches 30 s after starting and every 6 hours, in the background, and compares with the branch it follows.
  - When there is something new, a tray notification lists the changes, once per new set, and the tray menu's **Check for updates** becomes **Update now (N changes)**. Clicking it pulls, installs `requirements.txt` if it changed, and restarts (as Refresh). It is not applied without a click, so it never restarts mid-edit.
  - Only a clean fast-forward is applied. A copy with edited files or commits of its own (Patrick's development copy) is told why and left alone. A failed background check (offline, not signed in to GitHub) stays silent; a clicked one says what went wrong. Git is never allowed to stop and ask for a password.
  - Hidden in a copy not installed with git. `python -m modeswitch.updater` prints whether an update is waiting.
- Runs from the system tray. **[decided]** The tray and window icon is two green triangles, drawn from Patrick's reference picture. The top one sits against the right edge pointing left, the bottom one against the left edge pointing right, and the dark gap between them makes a rough S. **[assumed]** Green `#26e600` with rounded corners on a dark (`#191a1b`) rounded tile, so it shows on light and dark taskbars. Drawn in code at each size, so it stays sharp at any display scaling.
- **[decided]** Starts automatically when Patrick logs in to Windows, and also when the laptop is unlocked or wakes from sleep or hibernation, if it is not already running (added 2026-11-03: the laptop often sleeps instead of shutting down, so there is no fresh logon). Starting on wake must not change how the start of day is found (D1); it does not, because the start time comes from the event log, not from when the app opens. Toggled in Settings. **[assumed]** Done with a Windows scheduled task named `ModeSwitch` for this user (logon, unlock and Power-Troubleshooter event 1 triggers; ignores a trigger while already running; runs on battery). It replaced the Startup-folder shortcut, and an old shortcut is swapped for the task on launch. A named mutex makes any second copy exit at once. When run from source the task launches `.venv\Scripts\pythonw.exe main.py`, so no console window is left open.

## 3. The ribbon window

- **R1 [decided]** A vertical ribbon docked along the left or right edge of a monitor (right edge of the main screen by default), about 160px wide.
- **R2 [decided]** It reserves its strip of the screen, as if its inner edge were the edge of the screen: other windows snap to it instead of going behind it, and when it is minimised or expanded, maximised and snapped windows on that monitor shrink or grow with it.
- **R2a [assumed]** Done by registering as a Windows app bar (`SHAppBarMessage`), the same mechanism as the taskbar. Windows resizes maximised and snapped windows when the reserved space changes; ordinary free-floating windows are not moved. Frameless, with square corners and no Windows 11 window border, full height of the work area, always on top, but it steps behind full-screen apps (presentations, full-screen video). The space is given back when the ribbon is hidden from the tray or the app exits.
- **R8 [decided]** The ribbon can be moved to the left or right edge of any monitor by dragging it by its header. On release it snaps to the nearest vertical edge.
- **R8a [assumed]** The nearest edge is whichever side of the monitor under the cursor the cursor is on. A highlighted outline shows where it will land while dragging. The chosen monitor and edge are remembered (`dock_screen`, `dock_edge` settings); if that monitor is not connected, it docks on the main screen and moves back when the monitor returns. It cannot be dragged while minimised, because the header is hidden.
- **R3 [decided]** Top-left: a small house-icon button toggling "working from home" for the day (section 6).
- **R3a [decided]** Beside it, a small sandwich-icon button toggling lunch on or off for the day (T21b). The icon is a sandwich wedge drawn from Patrick's reference picture: a peach triangle of bread on top, then the crust, lettuce, a sliver of filling with tomato on the right, and the bottom slice.
- **R3b [decided]** Beside the sandwich, a briefcase-icon button marking the day as a **full day** (D5c). **[assumed]** To fit three icons, the ribbon's header icons are 22px and the date is shortened to `Wed 09`, with the full date on hover.
- **R4 [decided]** Main area: the day timeline (section 4).
- **R5 [decided]** Below the timeline: the project summary (section 7).
- **R6 [decided]** Very bottom: a Review button (section 8), with an arrow pointing the way the review panel opens (`◀ Review` when docked on the right, `Review ▶` on the left).
- **R7 [decided]** Clicking the outermost column of pixels down the screen edge collapses the ribbon to just the slider's width, still docked up the edge. Clicking anywhere on the slider expands it again.
- **R7a [decided]** There is no minimise button: the edge column (R7b) does the job, so the top-right spot beside the date holds the pomodoro tomato (R10). **[assumed]** Collapsed, the ribbon is 24px wide and shows sections, meetings, nodes and the now-line, with no text or boxes; hover tooltips still work, but nothing can be edited. Collapsing closes the review panel, and opening Review from the tray expands the ribbon. The collapsed state is remembered across restarts (`ribbon_collapsed` setting).
- **R7b [decided]** The outermost column of pixels down the screen edge minimises the ribbon when clicked. The top corner belongs to the pomodoro tomato (R10): it works all the way up to the corner of the screen, so it can be hit by throwing the mouse there. **[assumed]** The corner area is the tomato stretched up to the ribbon's top and out to its edge, and it takes the edge column beside it, so the very corner pixel starts the timer rather than minimising. Below that, the edge column toggles, so it also expands a minimised ribbon; while minimised, a click anywhere on the ribbon expands it, and the corner area is gone with the header. Docked on the left, the tomato stays at the top right, so its corner area is the ribbon's top-right corner, not the screen's; the edge column still works all the way up.
- **R10 [decided]** A small stand-alone pomodoro timer, started from a tomato icon at the top right of the ribbon (R7a). Nothing it does is logged against the day or any project.
  - **[decided]** Left-click the tomato to start a focus period; while one runs, left-click pauses and resumes it. Right-click opens a small pop-up of timer settings. Defaults: **25 min** focus, **5 min** break.
  - **[decided]** Progress shows as a bar a few pixels (**4px**) wide down the ribbon's outermost pixels, on the screen-edge side, top to bottom, filling downwards: **bright red** while focusing, **green/teal** on a break; the part still to fill is **black**. The ribbon widens by the bar's width while the timer is active, expanded or minimised, and gives the space back when it stops. Clicking the edge to minimise and expand still works over the bar (R7b).
  - **[decided]** At the end of the focus period the bar **pulses green** and waits: the break only starts when the tomato is clicked, so a run in the zone is never cut off. At the end of the break the timer stops; a new run is started by hand. A tray notification marks each end. Hovering the tomato shows the minutes left. A running timer survives a restart or Refresh.
  - **[assumed]** The pop-up opens beside the ribbon, level with its top, and has the focus and break lengths (`pomodoro_work`, `pomodoro_break` settings), the current state, and Start / Pause / Resume / Start break (the same as a left-click), **Skip** (focus goes straight to the break; a break ends) and **Stop**. The corner area (R7b) takes right-clicks too. The tomato is grey when idle and red with a tinted background while active: dark red focusing, dark green waiting for the break, dark teal on a break; paused, the background goes plain and the bar dims. The state is kept in the `pomodoro_state` setting, timed by the wall clock, so a period that ran out while the app was closed has ended when it starts again, without a notification. There is no long break.
- **R9 [decided]** Every button and setting shows a short explanation of what it does when the mouse rests on it for a moment. **[assumed]** Qt's standard tooltip delay (about 0.7 s). **[decided]** The house button's tip is "Working From Home (Commute Toggle)" and the sandwich's is "Lunch Toggle". **[assumed]** The briefcase button describes its current state and what clicking will do; colour swatches show the colour's hex code.

Layout sketch (not to scale):

```
┌──────────────────────┐
│ [⌂]                  │
│                      │
│  08:30 ●             │
│  30m   │ [0000]      │
│  Daily │ [A]         │
│  09:00 ●             │
│  3h    │ [1234]      │
│        │ [A]         │
│  12:00 ●             │
│  1h    │             │
│  Lunch │             │
│  13:00 ●             │
│  ...   │             │
│  17:30 ●             │
│                      │
│ 0000 | 0h 30m | A    │
│ 1234 | 7h 30m | A    │
│ [      Review      ] │
└──────────────────────┘
```

## 4. The day timeline

### 4.1 Two layers

- **T1 [decided]** A vertical slider running top (start of day) to bottom (end of day).
- **T2 [decided]** **Background layer: Outlook meetings.** Meetings are drawn behind the slider as a guide. They are not sections, cannot be dragged or edited, and may overlap each other.
- **T3 [decided]** **Foreground layer: sections.** Sections are drawn by Patrick over the top of the background and are the actual time log.

### 4.2 Nodes and sections

- **T4 [decided]** **Nodes** mark the start and end times of sections. The top node of a section is its start time, the bottom node its end time.
- **T5 [decided]** A **section** is the span between two nodes: project time, lunch, or commute.
- **T6 [decided]** The timeline has no gaps and no overlaps. Time between the day's start node and end node that is not lunch or commute is a blank section that can be assigned to a project.
- **T7 [assumed]** Because there are no gaps, adjacent sections share a node. Moving it shortens one and lengthens the other.
- **T8 [assumed]** A new day starts as: (commute,) one blank section, lunch, one blank section (, commute). Patrick splits and drags from there.

### 4.3 What is drawn

- **T9 [decided]** Left of each node: the time at that node (HH:MM).
- **T10 [decided]** Left of each section: its duration (e.g. `1h 30m`), plus "Lunch" or "Commute" for those sections. Text wraps to fit within the section's height. Titles are **not** shown here (changed 2026-10-22; see T11).
- **T11 [decided]** Event titles only appear when the mouse is over the event, and only on the half of the timeline away from the screen edge (the left half when docked on the right, the right half when docked on the left). **[assumed]** The title appears instantly, in a small box drawn over the text column at the top of the meeting. Overlapping meetings are listed together (T15b). A section with a hand-typed title (from before subtasks replaced Set title, P2a) but no meeting shows that title the same way. Hover tooltips still give times, project and subtask anywhere, but no titles. When collapsed, titles come from the tooltip, on the inner half only.
- **T12 [decided]** Right of each section: a narrower column, just wide enough for a 4-digit project code in a small box.
- **T13 [decided]** ~~Below the code box: a small square box holding a single letter, A–D.~~ Replaced 2026-10-27 by subtasks (P2a). There is no box under the code box. **[assumed]** A section's subtask name is written in small muted text under the code box, cut short with … if it does not fit, and in full in the hover tooltip.
- **T14 [assumed]** A section's title comes from the background meeting it lines up with (same start and end, or the meeting covering most of the section). Sections with no matching meeting have no title.
- **T15 [assumed]** Sections are filled with the project's colour (the `color` field already exists on projects). Background meetings are drawn as translucent bands so the two layers are easy to tell apart.
- **T15a [decided]** Meeting colours: **grey** once a meeting has ended, **dark red** for later meetings, and a **pulsing red** for one starting within 30 minutes (T22). **[assumed]** A meeting that is on right now is a steady, brighter red. Every meeting on a past day is grey.
- **T15b [decided]** Overlapping meetings on busy days are shown by their translucency stacking, without adding clutter, and hovering must never let one meeting hide another. **[assumed]**
  - The overlap reads as a deeper band. Days without overlaps look the same as before.
  - A faint hairline marks each overlapping meeting's start and end, which would otherwise be lost inside the deeper band.
  - On the ribbon, the coloured strips down the meetings' left sides sit side by side in lanes (like a calendar's columns), showing how many there are and how far each runs.
  - Hovering picks meetings by the time under the mouse, not by which is drawn on top, so every meeting there is listed, earliest first. Each title has its start time on a muted line above it **[decided]**; where they overlap, that line gives the start and end, and each hovered meeting is outlined, nested a step in per lane, so its full extent shows.
- **T16 [assumed]** If a section is too short for the code box and the subtask name, the name is dropped and shown on hover. Below about 12px the code box is dropped too.
- **T16b [decided]** Today's timeline runs half an hour past the end of the day or the current time, whichever is later, so there is room to drag the end node down. **[assumed]** Past days in the review panel have no extra room; they share one time scale (V6).
- **T16a [decided]** A **white** tick on the slider marks the current time. **[assumed]** In the light theme it is near-black, so it stays visible; in a custom theme it is the "Current time line" colour.

### 4.4 Interactions

| Action | Result | Status |
|---|---|---|
| Drag a node | Moves that node only; the section's duration changes. The end-of-day node cannot be dragged while it is locked (D2b). Snaps to a grid (**5 min**), to the start or end of a background meeting when within **5 min** of it, and to the current time (T17a). Both distances are set in Settings. | decided |
| Drag a section body | Moves both its nodes together; duration stays fixed. Snaps to **15 min**. Neighbouring sections stretch or shrink to fit. | decided |
| Click the project code box | Dropdown to pick a project code. | decided |
| Double-click the section line | Splits the section in two. The existing project code stays on the **top** half. | decided |
| Right-click a section | Menu with Delete. The section **above** expands to fill the space. | decided |
| Right-click a section, including its project code box | **Assign subtask**: pick one of the project's subtasks from a dropdown, or **New subtask…** and type a name (P2a). The menu also offers Split here. | decided |
| Click a node's time | Type a time directly, using v1's shorthand entry (`930` → `09:30`). | assumed |

- **T17 [assumed]** When a meeting edge and the grid both apply, the meeting edge wins. Meeting snap applies to node drags only, not section-body drags. **[decided]** Holding **Alt** while dragging snaps only to meeting starts and ends from the calendar: the node jumps to whichever is nearest, however far away, ignoring the grid and the current time. **[assumed]** On a day with no meetings, Alt makes no difference. To place a node near a meeting edge without it jumping there, set the meeting-edge snap to Off in Settings.
- **T17a [decided]** On today's timeline, a node dragged near the current time snaps to the current time rather than the grid marks either side of it. **[assumed]** The current time is treated as one more snap point, and the node goes to whichever of the nearest grid mark and the current time is closer.
- **T17b [decided]** The grid step and the meeting-edge snap distance are set in Settings ("Dragging nodes"), both defaulting to **5 min**. The meeting-edge distance can be set to Off. **[assumed]** Section-body drags still snap to 15 min, as decided in the table above. The grid step also sets where a split lands.
- **T18 [assumed]** A split happens at the point clicked, snapped to 5 min. The new bottom half is unassigned, with no subtask.
- **T19 [assumed]** A node cannot be dragged past its neighbouring node; the minimum section length is 5 min.
- **T20 [assumed]** Deleting the first section of the day makes the section below expand instead, since there is nothing above (a commute above does not count). The last remaining project section cannot be deleted.
- **T20a [assumed]** Dragging the start-of-work or end-of-work node on a commute day carries the commute section with it at its current length. Dragging the commute's outer node changes the commute's length.
- **T21 [decided]** Lunch can be moved and resized. It cannot be split, or deleted from the right-click menu.
- **T21b [decided]** The sandwich button (R3a) takes lunch off a day, or puts it back. **[assumed]** Taken off, its time goes to the section above, the same as Delete (T20). Put back, it is a `lunch_minutes` block (1h) at 12:00, cut out of whatever sections are there. It is moved inside the working day if 12:00 does not fit. While the end time is still the computed default (D2), the end moves an hour earlier or later with it.
- **T21a [decided]** Moving lunch's start node moves its end node too, so the whole lunch slides and keeps its length. The end node still changes lunch's length. **[assumed]** This applies to typing a time into the start node as well as dragging it.

### 4.5 Upcoming-meeting alert

- **T22 [decided]** A meeting that starts within the next 30 minutes glows and pulses slightly to catch the eye, in red.
- **T23 [assumed]** The pulse is on the background meeting and stops once its start time has passed.

## 5. Day start, end, lunch and credits

- **D1 [decided]** Start time is auto-populated from when the laptop was turned on.
- **D2 [decided]** Once the start time is known, the day defaults to a 1-hour lunch and an 8-hour working day excluding lunch and breaks, so end = start + 8h + lunch + breaks (the **8h mark**). The end node updates as start, lunch or breaks change. Breaks are sections on a project that does not count as work (P10).
- **D2b [decided]** The end node is **locked** to the 8h mark by default, and stays on it as lunch and breaks change. Locked, it cannot be dragged or typed over. Past the mark it follows the clock (D2a). It can be unlocked to leave early, but must not be moved by accident. **[assumed]**
  - Lock and unlock with **Lock end of day to 8h mark** at the bottom of the timeline's right-click menu (today only). Locked, a small padlock shows beside the end node, and clicking or hovering the node explains how to unlock it.
  - Unlocked, the end behaves as a hand-set end (`manual` or `held`, D2a).
  - Whenever the end is not on the 8h mark (unlocked, or running over), a **hollow node** marks where the 8h mark is, with its time in faint text. Hovering it gives the time.
  - Dragging the end node near the hollow node snaps it there (within the larger of the grid step and the meeting-edge distance). Dropping it there, or typing that time, locks it again. The exception is when the mark has already passed: then dropping it there records stopping work at the mark (`held`).
  - Locked is stored as the existing `computed` end-time source. Other edits that would move a locked end, such as sliding the last section, leave the end on the mark.
  - When the app opens, or Settings or the Break tick box change, today's locked end is moved to the new mark.
- **D2a [decided]** If the current time goes past today's end node, the end node follows the clock: still at the computer means still working. The day's credit counts the extra time as it happens. This applies whether the end is locked (D2b) or was set by hand to a later time. **[assumed]** An end set by hand to a time already past (dragged or typed earlier than now, or saved on Exit) is **held**: it stays put, so "I stopped at 17:00" can be recorded while the laptop stays on. The end-time source is stored as `computed`, `manual` (set by hand, follows once passed), `held` or `detected`.
- **D3 [decided]** If Patrick does not set the end time himself, it is filled in from when the laptop was turned off.
- **D4 [assumed]** Precedence for the end time: set by hand > detected turn-off > computed default (D2). Dragging or typing the end node counts as setting it by hand, and so does answering Yes to "Save out time?" on Exit. Exit only asks when the end is not already held (D2a).
- **D5 [decided]** Leaving earlier or later than the 8-hour target is tracked as credits: credit = time worked − 8h, positive or negative.
- **D5a [decided]** The working-day length is set in Settings: one length for every day ("Same length every day", 8h by default), or, with that unticked, a length for each working day. A day's credit, its computed end time (D2) and the credit chart (V9a) all use that day's own length. **[assumed]** Changing the lengths re-reckons past days' credit too. It does not move past days' end times. Today's end moves only if it is locked (D2b).
- **D5b [assumed]** Leave (section 14) comes off the day's length: a part day of 4h makes an 8h day a 4h day, so the 8h mark, the credit and the tracker all follow it. A full day off has nothing to work, so anything logged on it is credit. Like D5a, past days' end times are not moved; today's end moves if it is locked.
- **D5c [decided]** A day marked with the briefcase (R3b), for work travel or a works do, counts as **at least** a full day, so hours spent travelling never leave Patrick owing time. Real work past the day's length still earns credit. The sections stay as logged, so project tracking is unchanged. **[assumed]** Counted time = the larger of time worked (D6, so commute still does not count) and the day's length (D5a, less any leave, D5b). Credit and the credit chart use the counted time. While it is under the day's length the ribbon reads "full day" instead of time left; past it, the overtime as usual. A review day's total shows the counted time, with the time actually worked on hover. Stored as a `full_day` column on days.
- **D6 [decided]** Time worked = end − start − lunch − breaks. Commute does not count as work. Breaks are time on a project that does not count as work (P10).
- **D7 [decided]** Credits are tracked as a running balance on a chart in the review panel (V9a). The ribbon still shows today's time left, or today's credit once the end is real.

How on/off times are detected **[assumed]**:

- Start: the earliest boot, wake-from-sleep or logon in the Windows System event log for today, ignoring anything before 05:00 (the `day_floor` setting). If the log has nothing, the time the app launched.
- End: while running, the app stamps the day with a last-seen time every minute. On the next launch, any earlier day still on its computed end time gets its last-seen time as the end.
- While the end is still ahead of the clock, the ribbon shows "time left". Once the end is following the clock it shows "overtime: +…" (or the credit, if that is still negative). A held or detected end shows the day's credit.
- Whether sleep and lid-close count as "off" is **[open Q3]**. As built, the last-seen stamp simply stops when the machine sleeps.

## 6. Working from home and commute

- **W1 [decided]** The house button toggles WFH for the day. WFH means no commute sections.
- **W2 [decided]** Defaults: WFH on Monday, Tuesday and Thursday; commute on Wednesday.
- **W3 [decided]** Commute sections default to 1 hour each. The usual commute time (each way) is set in Settings, and so is the usual lunch length. **[assumed]** Both apply to new days and when a commute or lunch is added back to a day, not to days already logged.
- **W4 [decided]** On a commute day there are two commute sections: one ending at the day's start node, one beginning at the day's end node. They sit outside the 8 working hours.
- **W5 [assumed]** Working days are Monday to Thursday (the v1 `working_days` setting is `1,2,3,4`, and the review panel hides Friday to Sunday).

## 7. Projects, subtasks and the summary

- **P1 [decided]** Projects are identified by a 4-digit code (e.g. `0000`).
- **P2 [decided]** Each section carries one project code and, optionally, one subtask of that project (P2a). This replaced the letters A–D on 2026-10-27.
- **P2a [decided]** Subtasks are assigned by right-clicking a section's project code and choosing **Assign subtask**: pick an existing subtask of that project from a dropdown, or create one and type its name. They replace both the A–D letter box and the hand-typed section titles (Set title… is gone). **[assumed]**
  - A subtask belongs to one project, so changing a section's project clears its subtask. Assign subtask is greyed out on unassigned sections.
  - "None" in the dropdown takes the subtask off.
  - Subtasks can also be added, renamed and deleted in the review panel's project table (V7b). Deleting one leaves its sections on the project with no subtask.
  - Existing letters were converted once: B, C and D became subtasks of that name on their project, and A became no subtask. On this machine only A had been used, so nothing was converted.
- **P3 [decided]** ~~The letters A–D have no fixed meaning.~~ Superseded by subtasks (P2a), which are free text.
- **P4 [decided]** Smart defaults: the tool should know, for example, that the morning meeting titled "Daily" is `0000`.
- **P5 [assumed]** Smart defaults work as title rules: a case-insensitive match on a section's title (T14) maps to a project code and subtask. When Patrick assigns a code or subtask to a titled section by hand, that title is remembered and reused next time. **[decided]** There is no table for editing rules; they are only learned this way. Assigning a different project to the same title overwrites the rule.
- **P6 [assumed]** The code dropdown lists most recently used projects first (v1's `last_used` ordering).
- **P7 [decided]** Below the timeline: a summary of projects worked on today and time spent on each, in the form `0000 | 2h 35m`. **[assumed]** Under a project, one indented row per subtask worked on: `⤷ Calcs | 1h 20m`. Time on the project with no subtask is only in the project's total. Subtask names are cut short with … to fit the ribbon.
- **P7a [decided]** ~~If every row has the same letter, the letter column is left off.~~ No longer needed: the summary has no letter column (P7).
- **P7b [decided]** Each project row in the summary starts with a small ✦ in the project's colour: `✦ 0000 | 2h 35m`. **[assumed]** Unassigned time gets the theme's unassigned-track colour.
- **P8 [assumed]** The summary excludes lunch and commute. Break projects (P10) are still listed, like any project.
- **P10 [decided]** A project can be marked as not counting as work, such as Patrick's "Break" project (`OUT`). Its sections behave like lunch: they are taken off time worked (D6) and push the 8h mark later (D2). Unlike lunch, they are put in wherever needed by assigning the project to a section. **[assumed]** Marked with the **Work** tick box in the review panel's project table (V7), stored in the projects table's existing `counts_as_work` column. If a break is the last section of the day, it does not push the mark later, since the end decides its length.
- **P11 [decided]** Each project has a **Paid** toggle saying whether its time is paid work. Unpaid projects, such as Break (`OUT`), are left out of the All projects totals (V9d). **[assumed]** It is a tick box beside Work in the project table (V7), stored in a new `is_paid` column on projects. It is separate from Work, which only decides whether time counts toward the working day (P10). Existing projects started paid if they counted as work, so `OUT` started unpaid; new projects start paid.
- **P9 [open Q4]** v1 has built-in projects with non-numeric codes (`LNCH`, `COMM`, `OW`). Lunch and commute become section types in v2; what happens to `OW` (Other Way) is undecided.

## 8. Review panel

- **V1 [decided]** The Review button expands the window, or opens a pop-out, to the **left** of the ribbon. **[assumed]** When the ribbon is docked on a left edge, it opens to the right instead. Days still run oldest to newest, left to right.
- **V1a [decided]** The review panel is not kept on top: clicking another window brings that window in front of it. **[assumed]** The ribbon stays on top. If another app has been clicked since the panel was last used, the Review button brings the panel back to the front instead of closing it; otherwise it closes it as before.
- **V2 [decided]** It shows the day sliders for this week, last week and the two weeks before that (four weeks; V2b condenses the older ones), **past days only**. Today is left out, because it is already on the ribbon.
- **V2a [decided]** Each week is set apart by a thin line between one week's last day and the next week's Monday, and by its background, which gets a step darker (light theme) or lighter (dark theme) for each week back. **[assumed]** The newest week is plain. The step is the theme's "Last week's shading" colour, so a custom theme can change it.
- **V2b [decided]** Older weeks are condensed. The newest week shown keeps full-width days. One other week, last week by default, has narrower days: node times, code boxes, the day's total and per-project totals, but no durations or space for hover titles. The rest are just the slider, with no annotations, and narrower still. **[decided]** Each slider-only week has a small **+** at the bottom, where the totals would be; clicking it shows that week narrow and returns the previously narrow week to slider only. The newest week is not affected. **[assumed]**
  - Narrow days are 100px; slider-only days are 24px, like the collapsed ribbon.
  - Narrow days can still be edited. Their summaries leave out subtask rows, and meeting titles move into the hover tooltip.
  - Slider-only days are read-only, with times, projects and titles in the hover tooltip. The header is just the day of the month (full date on hover).
  - "Newest" means the newest week shown, so on a Monday last week is full width.
  - Reopening the panel goes back to the default weeks and last week narrow.
- **V2c [assumed]** Background meetings have no coloured strip down their left side in the review panel (the ribbon keeps it).
- **V3 [decided]** Friday, Saturday and Sunday are not shown.
- **V4 [decided]** It can scroll further back in time.
- **V5 [decided]** It contains the table for editing project codes and related settings, and a **⚙ Settings** button next to "+ Add project" that opens Settings (V9).
- **V6 [assumed]** Each day is a column using the same vertical timeline widget as the ribbon, fully editable, with the day's total and credit beneath it. Columns run oldest to newest, left to right, so yesterday sits nearest the ribbon when it is docked on the right. All columns share one time scale.
- **V6b [decided]** Beneath each day's slider, the total time per project for that day, in the same `✦ 0000 | 2h 35m` form, with subtask rows, as the ribbon summary (P7).
- **V6c [assumed]** Every column reserves room for as many summary rows as the longest day, so the timelines stay level on the shared time scale.
- **V6a [decided]** "Earlier" adds every older week back to the first day with anything logged, all at once, in a sideways-scrolling strip. It is greyed out when there is nothing older to show. The panel never grows wider than its default width (wide enough for the default four weeks); extra weeks scroll. **[assumed]** A day with nothing logged shows "Add day", which creates it starting at 08:30.
- **V7 [assumed]** The project table covers code, name, **Work** (ticked if the project counts as work, unticked for a break, P10), **Paid** (P11) and colour. It replaces the v1 Edit Modes dialog and the projects part of Settings.
- **V7a [decided]** Lunch and Commute are listed at the top of the project table so their colours can be changed. They cannot be deleted or renamed. **[assumed]** Their colours are stored as the `lunch_color` and `commute_color` settings.
- **V7b [decided]** Each project in the table has a small ⤷ arrow that expands the table to show that project's subtasks underneath it. **[assumed]** The arrow is faint when the project has no subtasks yet. Expanded, each subtask can be renamed in place or deleted (✕), and a "+ Add subtask" row adds one. Which projects are expanded is not remembered between sessions.
- **V9a [decided]** Beside the project table, in place of the old title rules table, is a credit chart. A solid line shows the nominal day (8h, Mon–Thu), and a dashed line plots the hours actually worked each day, so Patrick can see whether he needs to make time up. **[assumed]**
  - It covers the same past days as the columns above, so "Earlier" lengthens it.
  - Above the chart is the running balance ("1h 15m in credit", "30m to make up", or "On target") and how many days it covers.
  - Points are credit-coloured at or above the day's length and debit-coloured below. Hovering shows the day's hours and credit.
  - Holidays and days with nothing logged are on the axis but not counted.
  - Where day lengths differ (D5a), the solid line steps to each day's own length.
- **V9b [decided]** A "Track" dropdown above the chart switches it between Credit, Lunch, Commute and any one project. **[assumed]**
  - For a project, lunch or commute, the dashed line is the time spent each day in that thing's colour, and the headline is the total and the average per day.
  - Lunch also shows the usual lunch length as the solid line; commute and projects have no solid line.
  - The choice is remembered (`chart_series` setting).
  - **[decided]** The list is in alphabetical order. **[assumed]** The overall views (All projects, Commute, Credit, Lunch) come first, then the projects by code and name.
- **V9c [decided]** The chart can switch between a line and a bar chart. **[assumed]** A second dropdown beside Track picks Line or Bars. Bars start from zero and are credit- or debit-coloured (Credit) or in the thing's colour; the nominal line is drawn over them. Remembered (`chart_style`).
- **V9d [decided]** Track has an **All projects** view: every project together, as stacked bars or pies, summarised by week, fortnight, month or all time (an average day). **[assumed]**
  - It covers every logged day before today, not just the columns shown. Lunch and commute are left out, and so are unpaid projects such as Break (P11). Unassigned time is included.
  - **[decided]** On a full day (D5c) short of its length, the time it is topped up by counts as **OW** (Other Way, the code for work not on a particular project). **[assumed]** If OW has been deleted, it shows as Unassigned.
  - **[decided]** Holiday time is included in the totals, so a week with a holiday is not counted short. **[assumed]** A full day off on a working day (holiday or bank holiday, section 14) counts as that day's working length (D5a), shown as a gold **Holiday** segment or slice, and counts as a day for the all-time average. A part day adds its hours off to whatever was logged that day. Days off on non-working days are not counted. The note top right says how many days had time off.
  - Week, fortnight and month show each period's total; all time shows an average day (total ÷ days logged). The newest fortnight is this week and last week.
  - **[decided]** The "a week on average" headline must not be skewed by part weeks, such as this week so far. **[assumed]** Each period counts as the share of its working days that were logged (holidays included), so a week and a day on a Mon–Thu week is 1¼ weeks. Days logged outside the working days add their time but not to the share. Unlogged working days inside a period are treated as missing, not as zero. Hovering a part period says how many of its working days were logged. The same applies to fortnights and months.
  - Bars: one stack per period, the biggest project overall at the foot. Pies: one per period, as many of the newest as fit. Empty periods between logged ones show as gaps.
  - A legend on the right lists the projects; hovering a segment or slice gives its time, share and average a day.
  - The style and period are remembered (`chart_mix_style`, `chart_period`).
- **V8 [decided]** Days off show on the review panel as a **yellow background fill** over the standard 8 hours. The sun button that used to sit on each day was removed to make room for the briefcase (R3b); days off are booked and cancelled on the leave page (section 14). **[assumed]**
  - A full day off is filled from the usual start (08:30) for the day's length (D5a), labelled "Holiday" (or "Bank holiday", in its darker yellow). Its timeline is not shown, as before, and it cannot be edited.
  - A part day keeps its timeline, with its hours off filled beside the time logged: before it if work started after midday, otherwise after it. A part day with nothing logged still offers Add day.
  - The fill is behind meetings and sections, across the column, and counts toward the shared time scale (V6). Hovering it gives the kind and length.
- **V11 [decided]** A **☀ Leave** button under the project table, beside "+ Add project", opens the leave page (section 14).
- **V9 [decided]** Settings opens from the tray menu and from the review panel. It holds:
  - **Getting started:** Connect to Outlook (O3e) and a short guide to ModeSwitch (V10).
  - **Appearance:** dark, light or custom (section 13).
  - **Working days:** seven round toggles, M T W T F S S. **[assumed]** Work-from-home default days use the same toggles.
  - **Working-day length:** see D5a.
  - **Usual commute time and lunch length:** see W3.
  - **Dragging nodes:** grid step and meeting-edge snap distance; see T17b.
  - **Launch at startup.**

  **[assumed]** Saving applies everything straight away, with no restart. Number and time boxes have no arrow buttons: type a value or use the mouse wheel.
- **V10 [decided]** A brief top-level feature list and explainer, for colleagues. **[assumed]** A **Getting started** window: what ModeSwitch is for, how the timeline works, what it does, the mouse controls, and the first steps to set up, with buttons to Connect to Outlook and open Settings. It opens from Settings and the tray menu, and by itself once on a brand-new user's first launch (nothing logged yet; `guide_seen` setting). The README carries the same feature list and the install steps.

## 9. Outlook calendar integration

- **O1 [decided]** Patrick's Outlook calendar auto-populates into the timeline's background layer (T2), with meeting titles.
- **O2 [decided]** This machine runs the **new Outlook** app, which has no COM interface.
- **O2a** Classic Outlook (`OUTLOOK.EXE`) is still installed alongside it, with a working mail profile named "Outlook", and it does have COM. Found 2026-10-22.
- **O3 [decided]** Calendar must work **without admin approval**. Method: read the calendar through classic Outlook's COM interface with pywin32. No app registration or consent is needed.
- **O3a [assumed]** Classic Outlook is kept open in the background (no window) between syncs, because its local copy only updates while it runs. On a fresh start its copy can be stale for a minute or so: the first test found 8 meetings for the fortnight, and 20 a few minutes later. Outlook's date filter reads dates in the Windows regional format (`dd/MM/yyyy` here), so dates are formatted by Windows rather than hard-coded.
- **O3b [assumed]** Microsoft Graph is kept as a second route. Patrick registered an app in the company's Entra ID tenant (single tenant, public client, redirect `http://localhost`, delegated `Calendars.Read`; client ID `389ea0da-4306-471d-bddc-e4f19a2807fe`, tenant ID `c5bab71a-cd6b-46b8-99b8-1e019a84b9ed`, identifiers not secrets). Signing in shows "Need admin approval", because the tenant does not let users consent themselves. If IT ever grants consent, run `python -m modeswitch.calendar_sync --graph` once to sign in. From then on the app uses Graph instead of classic Outlook. The token cache is `%LOCALAPPDATA%\ModeSwitch\msal_cache.bin`, encrypted with Windows DPAPI.
- **O3c [assumed]** The tray menu has "Sync calendar now", which pops up how many meetings were found, or why it failed. Background syncs only update the tray tooltip.
- **O3d [assumed]** Classic Outlook logs on with the mail profile chosen on the Connect to Outlook page (`outlook_profile` setting), or the Windows default profile when none is chosen. It used to be hard-coded to "Outlook", which is the default profile on Patrick's machine, so nothing changes there.
- **O3e [decided]** ModeSwitch is to be shared with colleagues, so Settings has a **Connect to Outlook** setup page with a guide for the steps that cannot be done automatically. **[assumed]**
  - Three checked steps, each with a ✓, ✗ or ○ and how to fix it: classic Outlook installed (from the registry's App Paths), opened and signed in once (a mail profile exists, with a profile picker), and **Test connection**, which reads today's meetings on a fresh connection and reports the count or a plain-words error. **Sync now** starts a normal sync, reported from the tray.
  - It explains what is synced and when (O5), and offers Microsoft Graph as an optional route, with sign in and sign out, saying it needs IT approval first (O3b).
  - Settings shows a one-line calendar status above the button. Sync failures in the tray use the same plain-words errors.
- **O4** The ICS-link fallback is not needed.
- **O5 [assumed]** Sync on launch and every 5 minutes, covering Monday of last week through today. Skipped: all-day events, cancelled or declined meetings, and events marked Free.
- **O6 [assumed]** Meetings are cached locally per day so the review panel can show past days' backgrounds and the app works offline. Syncing never moves, resizes or adds sections. When a day's meetings change, its section titles are re-derived (T14) and unassigned titled sections pick up a project from the title rules (P5). Meetings crossing midnight are split per day.

## 10. Open questions

3. **On/off detection** — does sleep or closing the lid count as turning off? What if the laptop is left on overnight?
4. **`OW` project** — keep, or convert to a numeric code?

## 11. Decision log

Newest first. Add a line whenever a decision is made or an open question is answered, and update the section above to match.

| Date | Decision |
|---|---|
| 2026-12-17 | The ribbon turns off Windows 11's rounded corners and thin window border, which let the desktop show at the corner and drew a light grey line down the outer edge of the pomodoro bar (R2a). |
| 2026-12-17 | The unfilled part of the pomodoro bar is black (R10). |
| 2026-12-17 | Pomodoro timer on the ribbon (R10). The minimise arrow is removed, since the edge column minimises; its place top right is a tomato: left-click starts, pauses and resumes; right-click opens timer settings. The screen corner now belongs to the tomato (R7a, R7b). A 4px bar down the outer edge fills top to bottom, bright red for focus and green/teal for a break, widening the ribbon while active, minimised too. 25 min focus, 5 min break; at the end of focus the bar pulses green and the break waits for a click; after the break the timer stops. Tray notification at each end, minutes left on hover, survives restarts, nothing logged. |
| 2026-12-09 | The tracker's Track list is in alphabetical order (V9b). |
| 2026-12-09 | A briefcase beside the sandwich marks a day of work travel or a works do as a full day: it counts as at least the day's length, so travelling never costs credit, but real work past it still earns it. The time it tops up counts as OW in the All projects totals (R3b, D5c, V9d). Days off show in review as a yellow fill over the standard 8 hours, and the sun button on each day is gone (V8). |
| 2026-12-09 | The review panel is no longer always on top, so other windows can be clicked in front of it (V1a). The ✕ in the leave page's holiday list turns dark red on hover (L6). |
| 2026-12-08 | Hovering the calendar greys out the header's month names except the one under the mouse; the dots stay as they are (L3). |
| 2026-12-08 | The holiday list never scrolls: sized for a full allowance day by day (24 lines), with shorter rows. The calendar stretches to match, and the view toggle moves to the bottom beside Close (L3, L6). |
| 2026-12-08 | The holiday list has a three-way toggle: as booked (with an empty line per day left to book), days, or blocks of adjacent days across weekends. Copying follows the chosen view. Hovering a day on the calendar highlights its lines in the list, as well as the other way round (L6, L8). |
| 2026-12-08 | Summary gains a Bonus days earned line (`3 / 4`), and the allowance graphic is centred against the summary lines instead of pinned to the top (L7). The line through taken days in the graphic is a lighter grey (L7). |
| 2026-12-08 | Hexagons dropped: bonus days are circles on the calendar and in the allowance graphic (L4, L7). Hovering a booking highlights its days on the calendar (L6). |
| 2026-12-08 | Day numbers were still off centre, high and to the left by different amounts per column; now exact in every column (L3). |
| 2026-12-08 | Leave page: Set time… becomes Edit…, which also changes a holiday's booking date and whether it earns a bonus day (L5). |
| 2026-12-08 | The light theme's background is `#fafafa` instead of `#f4f4f2`, on the ribbon and everywhere else (C1a). |
| 2026-12-08 | Leave page: allowance settings move to an Allowance pop-up at the bottom left, with whole-day entitlement (L2). The summary is Total allowance, Booked (taken included), Taken, Remaining; bank holidays are no longer listed (L7). The allowance graphic is pale yellow for free, bright yellow for booked, struck through for taken, with dashed bonus days until earned (L7). Day numbers centred by their own ink (L3). A `#fafafa` background asked for was meant for the sidebar, not the chosen days, so chosen days are back to the accent colour. |
| 2026-12-08 | Leave page: grid widened to fill its space, day numbers centred in the dots, months in capitals sized to the column, today's ring clear of its neighbours (L3, L4). Picked days get a yellow background until added (L5). Bonus holidays are hexagons. The bonus box is replaced by an allowance graphic beside the summary (circles for entitlement, hexagons for bonus days), with the explanation as hover text; the bookings table takes the space (L6, L7). Bank holidays never come out of the entitlement; the tick box is gone (L7). Copying the year copies holidays only (L8). |
| 2026-12-08 | Leave page: Add holiday is clicked first and then the days are picked, in a panel beside the page rather than over it, so days are not added by accident. Day numbers sit inside bigger dots, in narrower columns (L3, L5). |
| 2026-12-08 | Leave page from a Leave button under the project table: renewal date, entitlement and bonus limit; a year of dots split at the renewal date (holiday yellow, bank holiday dark yellow, part days as part dots, non-working days grey, today ringed red); add holiday as full days or set hours; a summary of taken and left; bonus days (up to 4) for booking a month ahead, ticked by itself but changeable; copy the dates to share (section 14, V11). The sun becomes an indicator: cancelling asks first, turning it on books a full day (V8). Leave comes off the day's length (D5b). |
| 2026-11-17 | Colleagues' copies offer updates from GitHub in the tray menu and update with one click (section 2). Releases go to `main` on `Othrwy/ModeSwitch`; the README's clone link now points there. |
| 2026-11-17 | The tray menu has Refresh, which restarts ModeSwitch to pick up changes (section 2). |
| 2026-11-17 | The All projects weekly (fortnightly, monthly) average counts a part period by the share of its working days logged, so this week so far no longer counts as a whole week (V9d). |
| 2026-11-16 | Each project has a Paid toggle; unpaid projects such as Break are left out of the All projects totals (P11, V9d). Holidays count toward those totals as a full working day, so the weekly average is not dragged down by time off (V9d). |
| 2026-11-10 | Hovering a meeting always shows its start time above the title, not only where meetings overlap (T15b). |
| 2026-11-05 | Overlapping meetings stack their translucency, with hairlines at their edges and side-by-side strips; hovering lists every meeting under the mouse with its times and outlines each, so none hides another (T15b). For sharing with colleagues: a Connect to Outlook setup page in Settings (O3e), a Getting started guide (V10) and a README with install steps. |
| 2026-11-05 | Minimise works from the top corner of the screen, and clicking the outermost pixel column of the screen edge minimises too (R7b). The tracker can show bars instead of a line (V9c), and has an All projects view as stacked bars or pies by week, fortnight, month or all time as an average day (V9d). |
| 2026-11-03 | Tray icon is two green triangles whose gap makes an S, from Patrick's picture. It replaced a first attempt drawn as a miniature timeline (section 2). |
| 2026-11-03 | ModeSwitch also starts on unlock and on wake, not only at logon. The start-of-day detection is unchanged (section 2). |
| 2026-11-02 | End of day is locked to the 8h mark by default and follows the clock past it. Lunch and breaks move it. It can be unlocked to leave early, and a hollow node always marks the 8h mark (D2, D2b). A project can be marked as not counting as work, so Patrick's Break project behaves like lunch (P10, D6). |
| 2026-10-27 | Today's end node follows the clock whenever the clock passes it, unless it was set by hand to a time already past (D2a). Slider-only review weeks have a + to show them narrow (V2b). Earlier adds all older logged weeks at once and scrolls, without widening the panel (V6a). New sandwich icon from Patrick's picture (R3a). |
| 2026-10-27 | Review opens on four weeks: this week, last week (narrow) and two more (slider only) (V2). In overtime, today's end follows the clock while it is still the computed default (D2a). Today's timeline runs 30 min past the end or the current time, whichever is later (T16b). |
| 2026-10-27 | Older review weeks get darker in the light theme and lighter in the dark theme (V2a); it was the other way round. |
| 2026-10-27 | Holding Alt while dragging a node snaps only to meeting starts and ends (T17). It used to switch the meeting and current-time snaps off. |
| 2026-10-27 | Review weeks condense with age: the newest full width, the week before narrow, older ones slider only; each week back shaded a step further (V2a, V2b). Minimise is an arrow into the screen edge (R7a). New tooltip text for the house and sandwich (R9). The sandwich icon is an angled triangle (R3a). |
| 2026-10-27 | **Subtasks replace the A–D letters and Set title.** Right-click a section's code for Assign subtask (pick or create). Summaries list subtasks under their project; the review project table expands with ⤷ to show them (P2a, P7, V7b). |
| 2026-10-27 | Hover tooltips explain every button and setting (R9). |
| 2026-10-27 | Nodes snap to the current time when that is nearer than the grid (T17a). Meeting-edge snap distance drops from 15 to 5 min, and it and the grid step are adjustable in Settings (T17b). |
| 2026-10-27 | **Themes:** dark, light and custom. A custom theme is a few hand-picked base colours, with everything else derived from them (and overridable). Every colour pick offers lighter/darker shades, colour-wheel matches and a readability check (section 13). |
| 2026-10-27 | **Settings** opens from the review panel too. It now covers appearance, working days (seven M–S toggles), working-day length (same every day, or per day), usual commute and lunch (V9, D5a, W3). Day lengths feed credit and the chart. |
| 2026-10-27 | Review panel: weeks set apart by alternate shading and a line between them; no left strip on meetings (V2a). Lunch and Commute in the project table for their colours (V7a). Summary rows start with a ✦ in the project's colour (P7b). The chart can track a project, lunch or commute (V9b). |
| 2026-10-22 | **Open Q2 answered:** credits are a running balance, shown as a chart in the review panel: nominal 8h line, dashed line of hours worked each day (D7, V9a). It replaces the title rules table; rules are still learned automatically (P5). |
| 2026-10-22 | Review panel shows past days only; today is on the ribbon (V2). The Review button has an arrow showing which way the panel opens (R6). The minimise button is `−` (R7a). |
| 2026-10-22 | Holiday button is a sun icon (V8). Summaries leave the letter off when every row has the same one (P7a). New sandwich button takes lunch off a day or puts it back (R3a, T21b). |
| 2026-10-22 | Meetings are coloured by time: grey once ended, dark red later on, pulsing red when starting within 30 min. The now-line is white (T15a, T16a). |
| 2026-10-22 | Titles are no longer written on the timeline. They show only while the mouse is over the event, on the half away from the screen edge (T10, T11). |
| 2026-10-22 | **Calendar must work without admin approval.** It reads through classic Outlook's COM interface, which is installed alongside the new Outlook (O3). Graph stays as a dormant second route (O3b). |
| 2026-10-22 | **Open Q5 answered:** Patrick registered the Graph app himself, but signing in hit "Need admin approval", so Graph needs IT consent (O3b). |
| 2026-10-22 | Moving lunch's start node moves the whole lunch (T21a). |
| 2026-10-21 | **Open Q1 answered:** the ribbon reserves its screen space, so other windows snap to it, and maximised and snapped windows resize when it is minimised or expanded (R2). |
| 2026-10-21 | The ribbon can be dragged by its header to the left or right edge of any monitor and snaps to the nearest edge (R8). |
| 2026-10-20 | Ribbon gets a minimise button that collapses it to the slider's width; clicking the slider expands it (R7). |
| 2026-10-20 | Review panel shows each day's time per project beneath its slider (V6b). |
| 2026-10-20 | ModeSwitch starts automatically at login. Startup shortcut switched to `pythonw.exe` and turned on. |
| 2026-10-13 | v2 built: ribbon, vertical timeline, review panel, start/end detection. Build-time choices are marked [assumed] in sections 4, 5 and 8. Retired v1 UI files moved to `legacy_v1/` rather than deleted, because v1 was never committed. |
| 2026-10-13 | **Meetings are background, not sections.** The tool logs what time was actually spent on, so overlap is impossible. Outlook meetings are drawn behind the slider; Patrick draws sections over the top. Node drags snap to a meeting's start or end when within 15 min. |
| 2026-10-13 | This machine uses the new Outlook app, so COM is ruled out. |
| 2026-10-13 | Letters A–D mean whatever Patrick wants; the tool gives them no meaning. |
| 2026-10-13 | Titles that do not fit are cropped, with the full title on hover. |
| 2026-10-13 | Commute sections sit outside the start and end nodes and do not count toward the 8 hours (confirmed). |
| 2026-10-13 | v2 is a new UI, but should borrow v1 functions and fields where they apply (shorthand time typing, extra fields). See section 12. |
| 2026-10-13 | The sentence cut off at "there needs to be" in the original brief is dropped; nothing is missing. |
| 2026-10-13 | v2 brief given by Patrick: vertical 160px ribbon on the right, node-and-section timeline, project code and A–D letter per section, permanent lunch, WFH toggle, commute defaults, auto start and end times, credits, 30-minute meeting pulse, project summary, review panel, Outlook integration. |
| 2026-10-13 | This file created as the source of truth. |

## 12. Code map

| File | Role |
|---|---|
| `main.py`, `modeswitch/app.py` | Entry point, tray icon (Show / Hide / Review / Sync calendar now / Settings / Getting started / Check for updates / Refresh / Exit), background calendar sync, applying settings changes, save-out-time prompt on exit |
| `modeswitch/theme.py` | Colour themes: the tokens, dark and light presets, derived colours, colour maths (shades, harmonies, contrast), and the app-wide stylesheet |
| `modeswitch/day_model.py` | The rules of the timeline: nodes, sections, move, split, delete, commute, credits, titles, title rules. No Qt, no database |
| `modeswitch/days.py` | Loads, creates and saves whole days; backfills forgotten end times |
| `modeswitch/system_times.py` | Reads power-on time from the Windows event log |
| `modeswitch/app_icon.py` | The tray and window icon, drawn in code |
| `modeswitch/autostart.py` | Starts the app at logon, unlock and wake (scheduled task), and keeps it to one running copy |
| `modeswitch/appbar.py` | Registers the ribbon as a Windows app bar so it reserves its strip of the screen |
| `modeswitch/calendar_sync.py` | Reads meetings from classic Outlook (COM), or from Graph once signed in. Run `python -m modeswitch.calendar_sync` to print today's meetings |
| `modeswitch/updater.py` | Checks GitHub for a newer version and applies it with `git pull` |
| `modeswitch/timeutil.py` | Time formatting, snapping, contrast colour |
| `modeswitch/db/schema.py`, `models.py` | SQLite tables and CRUD helpers |
| `modeswitch/widgets/day_timeline.py` | The vertical timeline widget: painting and all mouse interaction. Used by both the ribbon and the review panel |
| `modeswitch/widgets/house_button.py` | The WFH toggle |
| `modeswitch/widgets/icon_buttons.py` | The lunch (sandwich) and full day (briefcase) toggles |
| `modeswitch/widgets/time_input.py` | Shorthand time parsing (`930` → `09:30`), from v1 |
| `modeswitch/windows/ribbon.py` | The ribbon window: docking, dragging to another edge, minimise, heartbeat, summary and time-left readouts |
| `modeswitch/pomodoro.py` | The pomodoro timer's state: focus, waiting, break, pause; kept in settings (R10). No widgets |
| `modeswitch/widgets/pomodoro.py` | The pomodoro tomato button, the progress bar down the ribbon's edge, and the settings pop-up |
| `modeswitch/windows/review_panel.py` | Review panel: day columns grouped by week, projects table (with Lunch and Commute, and expandable subtasks), tracker chart |
| `modeswitch/widgets/credit_chart.py` | The tracker chart: credit against the nominal day, or time on a project, lunch or commute, as a line or bars |
| `modeswitch/widgets/mix_chart.py` | The tracker's All projects view: stacked bars or pies per period |
| `modeswitch/leave.py` | Leave rules: the leave year, day shares, the taken and left summary, bonus days, England and Wales bank holidays, the text and table to share. No Qt |
| `modeswitch/widgets/leave_grid.py` | The leave year as dots, with selecting |
| `modeswitch/dialogs/leave_dialog.py` | The leave page, the Add holiday and Set time dialogs |
| `modeswitch/windows/settings_dialog.py` | Settings: appearance, working days, day lengths, usual lunch and commute, autostart |
| `modeswitch/dialogs/colour_picker.py` | Colour picker with shades, colour-wheel matches, colours in use and a readability check |
| `modeswitch/dialogs/theme_editor.py` | Custom theme editor |
| `modeswitch/dialogs/add_project.py` | New-project dialog, from v1 |
| `modeswitch/dialogs/outlook_setup.py` | Connect to Outlook: setup checks, guide, connection test, Graph sign-in |
| `modeswitch/dialogs/guide.py` | Getting started: explainer, feature list, controls, first steps |
| `legacy_v1/` | Retired v1 UI files, kept for reference only. They no longer run. Safe to delete |

### 12.1 Carried over from v1

- Shorthand time typing, now used when clicking a node's time.
- End time computed as start + 8h + lunch, recalculated when start or lunch change.
- "Time left" / "overtime" readout, refreshed every minute.
- Per-project colour, with black or white text chosen for contrast.
- Projects listed most recently used first.
- `is_holiday` flag on days.
- Working-days setting and target minutes (480) stored in `settings`.
- Tray icon, launch at Windows startup, and the prompt to save the out time on exit.

### 12.2 Data model

- Database: `%LOCALAPPDATA%\ModeSwitch\modeswitch.db`. Set the `MODESWITCH_DB` environment variable to point the app at a different file for testing.
- `projects`: `code`, `name`, `color`, `last_used`, `counts_as_work` (P10), `is_paid` (P11).
- `days`: date, `in_time` / `out_time` (start and end of work, excluding commute), `in_source` (manual / detected), `out_source` (manual / detected / computed), `wfh`, `last_seen`, `full_day` (D5c), `is_holiday` (no longer read; see L9).
- `leave_days`: one row per day off — `date` (unique), `kind` (holiday / bank), `minutes` (NULL for a full day), `booking_id` (holidays only).
- `leave_bookings`: `booked_on`, `bonus`. Deleting a booking deletes its days.
- `time_blocks`: one row per section — `kind` (work / lunch / commute), start, end, nullable `project_id`, nullable `subtask_id`, `title`, `title_manual`. The old `category` column (A–D) is left in place but no longer used; `title_manual` is only set on titles typed before Set title was removed. A day's rows are replaced as a set on every save.
- `meetings`: cached calendar events per day.
- `subtasks`: `project_id`, `name`, unique per project. Deleted with their project.
- `title_rules`: lower-case text, project, subtask. Matched anywhere in a section's title; the longest match wins. Assigning a project to a titled section adds or updates a rule. There is no UI for them.
- `settings`: `working_days`, `wfh_days`, `target_minutes`, `target_same`, `target_by_day` (`1:480,2:450,…`), `lunch_minutes`, `commute_minutes`, `node_snap`, `meeting_snap`, `day_floor`, `lunch_color`, `commute_color`, `theme` (dark / light / custom), `theme_custom` (JSON: `{"base": "dark", "tokens": {…}}`), `chart_series`, `chart_style`, `chart_mix_style`, `chart_period`, `outlook_profile`, `guide_seen`, `leave_renewal`, `leave_entitlement`, `leave_bonus_limit`, `leave_view`, `leave_moved`, plus the ribbon's `ribbon_collapsed`, `dock_screen`, `dock_edge`, and the pomodoro timer's `pomodoro_work`, `pomodoro_break`, `pomodoro_state`.
- Lunch and commute are section kinds, not projects; the v1 `LNCH` and `COMM` projects are gone. `OW` is still seeded (open Q4).
- A v1-shaped database, if one is found, is renamed to `modeswitch.v1.bak` and a fresh one started. None existed on this machine at build time.

## 13. Colours and themes

- **C1 [decided]** Three themes, chosen in Settings: **dark** (the original look), **light**, and **custom**.
- **C1a [decided]** The light theme's background is `#fafafa`, a neutral near-white. It was the warmer grey `#f4f4f2`. Panels and boxes stay white.
- **C2 [decided]** In a custom theme every colour can be picked with a colour picker. Picking should make it easy to choose colours that go together, following good UI practice and colour theory rather than one fixed "shadow of" button.
- **C3 [assumed]** How that is done:
  - **Base and derived colours.** Only the base colours are picked by hand: background, panels, text, accent, credit, debit, now-line, nodes, and the four meeting states. Secondary and faint text, borders, hover and pressed buttons, chart grid lines, the unassigned track and the alternate-week shading are derived from them. That way the whole theme stays consistent when one base colour changes. Each derived colour has an **Auto** tick; untick it to pick that colour by hand.
  - **The picker** offers four things:
    - nine lighter-to-darker shades of the current colour, for borders, shadows and highlights; this is the "shadow of" idea;
    - colour-wheel matches to the accent colour: complementary, analogous, triadic and split-complementary;
    - colours already in use by projects and the theme;
    - a readability check (WCAG contrast ratio) when the colour is text on the background.

    "More…" opens the full Windows colour dialog.
  - **Starting point.** A custom theme starts as a copy of the dark or light preset, with a button to start again from either. The theme editor also shows the readability of text on the background.
- **C4 [assumed]** The same picker is used for project colours and the Lunch and Commute colours. Those belong to the projects, not the theme, so they stay the same across themes.
- **C5 [assumed]** Changing the theme applies at once, with no restart. The house, sandwich and briefcase icons keep their own "on" colours in every theme.

## 14. Leave

- **L1 [decided]** A leave page, opened from the review panel (V11), logs holidays and bank holidays in the past and the future.
- **L2 [decided]** It holds the **renewal date** (when the leave year starts), the **entitlement** and the **bonus days limit**. **[decided]** They are set in an **Allowance** pop-up from a button at the bottom left of the page, and the entitlement is whole days. **[assumed]** One entitlement for every year, saved as it changes (`leave_renewal` as `MM-DD`, `leave_entitlement`, `leave_bonus_limit`). Defaults: 1 January, 25 days, 4.
- **L3 [decided]** The year is a calendar of dots: months along the top, days 1–31 down the side, split at the renewal date. **[assumed]**
  - It shows one leave year, with ◀ ▶ to step back or on and **This year** to come back.
  - When the renewal day is not the 1st, the renewal month appears at both ends: the first column starts at the renewal day and the last stops there, with an accent line at the split and the other leave year's days faded.
  - Months with fewer than 31 days have no dots past their end.
  - **[decided]** Each dot has its day of the month written inside it, centred on the dot. The grid is as wide as the space beside it allows. Month names are in capitals (`APR`, `MAY`), as large as the column width allows. **[assumed]** There is no separate column of day numbers. The calendar stretches to fill the page's height, with rows at least 19px; the dots and their numbers scale with the cells (17px across at the smallest, 19px at the page's usual size). Columns are at least 26px.
  - **[decided]** While the mouse is over the calendar, every month name in the header but the one under it is greyed out, so it is clear which month is being pointed at. The dots are not faded. **[assumed]** The other names fade to about a third, with their year; the hovered month's name turns to full text colour. The renewal month at each end of a split year counts as two separate months. Everything returns when the mouse leaves. The number is black or white for contrast, centred across by its own ink and down by the digits' height, so every number sits in the middle of its dot. Numbers are drawn as outlines, not hinted text, and columns start on whole pixels, so the centring is exact and the same in every column.
- **L4 [decided]** Colours: holiday **yellow**, bank holiday **dark yellow**, non-working days **greyed out**, today with a **red outline**. A part day is a **part-filled dot** (a half day is half a dot). The red outline may touch today's dot but not the dots around it. **[decided]** Every day is a circle; bonus bookings are not marked on the calendar (hexagons were tried and dropped). **[assumed]** Today's dot is drawn a little smaller so the ring fits inside its row. **[assumed]** Holiday `#ffd34d` (the sun's gold), bank holiday `#b8860b`. The dot fills clockwise from 12 o'clock by the share of that day's length taken off. Hovering a dot gives the date and what it is.
- **L5 [decided]** **Add holiday** is clicked first, then the days are picked on the dots, so days are never added by accident. The holiday's panel opens beside the leave page, not over it. Days are full days by default; the time can be changed to a set number of hours. **[assumed]**
  - While picking: click a dot to add or drop it, Shift-click for a run, drag to sweep. The panel lists the days as they change, and its **Add holiday** button books them; Cancel books nothing. Dots that cannot be chosen are faded, and the page's other buttons are greyed out until the panel closes.
  - **[decided]** Picked days get a bright yellow background behind the dot; the dot itself only turns yellow once the holiday is added. **[assumed]** Bank holidays being picked get the dark yellow background. Days chosen outside picking keep the accent colour. There is no instruction text under the calendar; the panel carries it.
  - A holiday can only be picked on working days with nothing off yet. **Add bank holiday…** works the same way, on any day not already a bank holiday; making a booked holiday a bank holiday asks first.
  - The panel goes to the right of the page if there is room, otherwise to the left.
  - Otherwise, clicking dots only chooses them, for **Edit…**, **Remove** (asks first) and copying. Double-clicking a day off edits it; nothing adds a day off without the panel.
  - **[decided]** **Edit…** (once called Set time…) changes days already off, including whether a holiday counts toward the bonus days. **[assumed]** It sets full day or hours for the chosen days. For holidays, it also shows the booking they belong to, its **Booked on** date and an **Earns a bonus day** tick, which apply to the whole booking, not only the chosen days. The tick is set by hand here; the hint says what the month-ahead rule would give. Days from several bookings show a mixed tick that leaves each booking as it is unless clicked, and no Booked on.
  - **Fill bank holidays** adds the usual England and Wales bank holidays for the leave year (worked out, not downloaded) after listing them. One-off holidays are added by hand.
- **L6 [decided]** Up to the bonus limit (4) bonus days a year are earned by booking a holiday a month in advance. Holidays can be back-dated. When adding one, the bonus box is ticked by itself if it is booked a month or more ahead, and it can be changed by hand. **[assumed]**
  - Each Add holiday is one booking, which earns at most one bonus day. The add dialog has a **Booked on** date (today by default, changeable for back-dated holidays) and the bonus tick, which follows the rule until it is clicked.
  - "A month ahead" means the first day is on or after the same date next month (31 Jan → 28 Feb).
  - A booking counts toward the leave year its first day is in. Ticks beyond the limit add nothing.
  - The **Holidays** list (once Bookings) takes the space below the summary. **[decided]** A three-way toggle above it lists holidays **As booked**, as single **Days**, or in **Blocks** of adjacent days (joined across weekends). As booked has empty lines at the bottom, one for each day left to book. The Days column is hidden in the Days view. **[assumed]**
    - As booked: one line per booking, with its bonus tick (to change it later) and ✕ to cancel the booking. Empty lines are the remaining days rounded up.
    - Days: one line per day, a part day with its hours. Blocks: full days joined across non-working days and bank holidays, part days alone. Neither has a bonus column, as the bonus belongs to a booking; ✕ cancels that line's days.
    - **[decided]** The ✕ turns dark red (`#a01010`) when the mouse is over it.
    - Cancelling asks first. A booking left with no days is removed. Bank holidays are not listed. The view is remembered (`leave_view`).
    - **[decided]** The list never scrolls. It is as tall as the Days view of a full allowance (entitlement plus the bonus limit: 24 lines for 20 + 4), with rows squashed to about 80% (24px) so the page grows only about 10%. The calendar stretches to the same height. The view toggle sits at the bottom of the page, beside Close. **[assumed]** If there are ever more lines than that (many part days), the list grows to show them all.
  - **[decided]** Hovering a line in the list highlights its days on the calendar, and hovering a day on the calendar highlights the lines that hold it. **[assumed]** A soft light square behind the days, and a light band across the lines; the list scrolls to show them. Both clear when the mouse leaves.
- **L7 [decided]** A summary shows how much has been taken and how much is left, with a calculator for the bonus days. The page's right side is just the summary and the bookings. **[decided]** The summary has five lines: **Total allowance**, **Bonus days earned** (as `3 / 4`), **Booked** (everything booked, taken included, without saying so), **Taken**, **Remaining** (in larger text). **[assumed]**
  - Total allowance = entitlement + bonus days earned, with the split in brackets once a bonus is earned. Taken = holiday up to and including today. Remaining = total allowance − booked, in the debit colour if below zero.
  - Days are counted as the share of that day's working length (D5a), so 4h of an 8h day is 0.5. Time off on non-working days counts for nothing.
  - **[decided]** Bank holidays do not come out of the entitlement, and are not in the summary.
  - **[decided]** Beside the summary is a small graphic of the allowance: one circle per day of entitlement, four to a row, then a row of bonus days, hollow until earned (20 days and 4 bonus make 24). It fills up as holiday is taken and booked. **[decided]** Pale yellow is a free day, bright yellow a booked one, and a diagonal line through it means taken. Bonus days start as empty dashed grey outlines and become solid pale yellow once earned. Its colours are kept clear of the bank holiday's dark yellow. **[assumed]** Days fill in order, entitlement first, then earned bonus days. A part day fills (and is struck through) by its share, clockwise from 12 o'clock. Free `#fff0b3`, booked the holiday yellow, the line `#7a7a7a` (lighter grey). The bonus row is circles like the rest. Hovering it gives the totals and the bonus explanation. It is centred against the summary's lines; a small gap sets the bonus row apart from the entitlement rows.
  - **[decided]** The bonus calculator's explanation is hover text, not shown on the page. **[assumed]** It is on the graphic and on the Bonus column's header: bonus days earned of the limit, and the first start date that would earn one if booked today. The add panel still shows it for the days being booked.
- **L8 [decided]** The dates can be copied in a simple text or table form to share over Teams or by email. **[decided]** Copying the year copies only holidays, not bank holidays. **[decided]** Copying uses the list's current view: as booked, days or blocks. **[assumed]** **Copy ▾** offers upcoming holidays, holidays this leave year, or the chosen days (which can include bank holidays, with a Type column). The clipboard gets both plain text (aligned columns) and an HTML table, so Teams and Outlook paste a table and plain editors paste text. The Days column is left out in the Days view. A total of holiday days is added.
- **L9 [assumed]** Leave is the single record of days off; the days table's `is_holiday` flag is no longer read. Days marked with the sun before the leave page existed were moved across once as full-day holidays, each its own booking with no bonus.
