# UI/UX: Owlie.ai — AI Meeting Desktop Companion

## Desktop companion

Use the bundled Desktop Companion UI HTML in Front-end as the visual reference. The desktop app uses its Inter and Fraunces fonts locally. The floating bar is a separate native window. Closing the workspace hides both windows and cancels pending Google sign-in. During recording or pause, the bar stays visible so Stop is always accessible. Click the tray icon to restore the bar or choose Open Owlie.ai to restore both windows and the current page. Choose Quit to exit completely.

The signed-out dashboard labels sample meetings. After sign-in the dashboard uses the account's meetings and transcripts. Sample summaries, tasks and Q&A demonstrate the design while the corresponding services are pending.

The app runs all day on a busy professional's Windows PC. It minimizes to the system tray and displays a small floating toggle bar above other windows. Speed, clarity, and unobtrusiveness matter more than visual richness.

## Principles
- **One visible control for everything.** The floating toggle bar is the entry point for all capture actions.
- **Explicit and visible.** Recording state is always obvious. Pause, resume, and stop are always one click away.
- **Consent first.** Nothing records until the user presses Start. A visible indicator stays on while capturing.
- **Keyboard shortcuts where it counts.** Frequent actions have shortcuts; complex interactions use mouse/touch.
- **Plain language.** Labels are clear and accessible. Medical/meeting terminology kept minimal.

## Floating toggle bar

The toggle bar is a compact, always-on-top strip that docks to the top or bottom of the screen. It is movable, collapsible, and stays unobtrusive during meetings.

### Toggle bar states

| State | Visible behaviour |
|---|---|
| Idle | Compact bar with Start control; no audio capture. Shows app icon. |
| Meeting detected | Non-blocking prompt: a supported meeting app appears active. User chooses Start or Dismiss. |
| Capturing | Clear recording indicator (pulsing red dot), elapsed time, pause and stop controls; optional compact audio-level meter. |
| Paused | Explicit paused state; no new audio is recorded; resume and stop remain available. |
| Uploading / processing | Progress/status indicator; capture has stopped; user can continue using the computer. |
| Saved / error | Confirmation or actionable error; failed uploads remain recoverable for retry. |

### Toggle bar layout

```
┌────────────────────────────────────────────────────┐
│ 🦉 Owlie    [00:12:34]  [⏸ Pause] [⏹ Stop]       │
│             ▲ recording indicator                   │
└────────────────────────────────────────────────────┘
```

- Left: Owlie.ai owl icon with brand name.
- Centre: elapsed timer (updates every second while capturing).
- Right: Pause/Resume toggle, Stop button.
- Recording indicator: pulsing red dot visible during capture.

## Main window screens

### Layout

```
┌ Title bar: Owlie.ai · user name · server status ──────────────────────────┐
├ Left nav (icons + labels) ┬ Main area ─────────────────────────────────────┤
│ Inbox                    │ Meeting cards / transcript / summary / tasks     │
│ Past meetings            │ depending on selected item                      │
│ Settings                 │                                                 │
│                         │                                                 │
│                         │                                                 │
│                         │                                                 │
│                         │                                                 │
└─────────────────────────┴─────────────────────────────────────────────────┘
```

### Screens

| Screen | Key elements |
|---|---|
| Inbox | Upcoming and active meetings; quick Start button for detected meetings; recent meeting cards with processing status. |
| Past meetings | Card grid/list of past meetings; each card shows date, title, duration, source app, processing status, and thumbnail. Click to open. |
| Meeting: Transcript | Timestamped transcript segments; speaker labels (editable); click a segment to play from that point; search within transcript. |
| Meeting: Summary | AI-generated summary; key decisions highlighted; action items extracted; edit and approve. |
| Meeting: Tasks | Editable task list extracted from the meeting; add, complete, assign; linked to transcript timestamps. |
| Meeting: Q&A chat | Ask questions about the meeting; answers include timestamp citations from the transcript. Chat-style interface. |
| Analysis | Cross-meeting insights; speaker talk-time breakdown; topic frequency; trends across meetings. |
| Settings | Audio devices, storage, LLM provider, notification preferences, account, workspace, retention policy. |
| Sign in | Email or Google sign-in via Supabase Auth; workspace selection. |

## Screen detail: meeting review

When the user opens a completed meeting, the main area shows:

```
┌────────────────────────────────────────────────────────────────────┐
│ Meeting title            Source: Zoom    Duration: 32:14   [Play]  │
├────────────────────────────────────────────────────────────────────┤
│ [Transcript] [Summary] [Tasks] [Q&A]                              │
├────────────────────────────────────────────────────────────────────┤
│ 00:00  SPEAKER_00  "Good morning everyone, let's get started."    │
│ 00:08  SPEAKER_01  "Sure, I wanted to follow up on the Q3 plan." │
│ 00:15  SPEAKER_00  "Let's review the numbers from last quarter." │
│ ...                                                               │
│                                                                  │
│ ▸ Search transcript...                                           │
└────────────────────────────────────────────────────────────────────┘
```

- Tab bar switches between Transcript, Summary, Tasks, and Q&A views.
- Each transcript row shows timestamp, speaker label, and text.
- Clicking a row seeks the audio player to that point.
- Speaker labels are editable inline (click to rename).

## Screen detail: meeting summary

```
┌────────────────────────────────────────────────────────────────────┐
│ Meeting Summary                                    [Edit] [Export] │
├────────────────────────────────────────────────────────────────────┤
│ Key Decisions                                                      │
│ • Approved the Q3 marketing budget of $50K                         │
│ • Deadline for campaign assets: end of July                        │
│                                                                   │
│ Action Items                                                        │
│ □ Sarah: Share campaign brief by Friday                            │
│ □ Mike: Review vendor proposals by Wednesday                       │
│                                                                   │
│ Discussion Topics                                                   │
│ Q3 budget, campaign timeline, vendor selection                      │
└────────────────────────────────────────────────────────────────────┘
```

## Screen detail: Q&A chat

```
┌────────────────────────────────────────────────────────────────────┐
│ Ask anything about this meeting                                    │
├────────────────────────────────────────────────────────────────────┤
│ [What did we decide about the budget?]                    [Send]  │
├────────────────────────────────────────────────────────────────────┤
│ The team approved a Q3 marketing budget of $50K.                    │
│ (Source: 00:02:14 — "Let's go with fifty thousand for Q3.")        │
│                                                                   │
│ You: What about the deadline?                                     │
│                                                                   │
│ Campaign assets are due by end of July.                            │
│ (Source: 00:05:32 — "We need everything by end of July.")         │
└────────────────────────────────────────────────────────────────────┘
```

## Meeting detection (best-effort)

The app may observe:
- Process names (Zoom.exe, Teams.exe, chrome tabs pointing at Meet).
- Window metadata (meeting app is the active window).
- Audio activity (system audio + mic levels indicate a live conversation).

These signals indicate a possible meeting but cannot prove one is occurring. A meeting app may be open while idle. Detection should only offer a prompt; the user must explicitly start capture.

## Visual style

- Clean, light-themed interface with dark mode option.
- Neutral greys, one accent colour (teal/blue), status colours (green done, amber pending, red error/critical).
- Inter font family for readability at small sizes.
- Accessible labels, keyboard navigation, tooltips on icon buttons.
- Segoe UI for Windows-native feel in the toggle bar.
- Recording state uses a persistent red indicator that cannot be accidentally dismissed.

## Responsiveness and performance

- The toggle bar must remain responsive while audio capture and upload run in background threads.
- Transcript rendering should be virtualized for long meetings (thousands of segments).
- Audio playback should start within 2 seconds of clicking a transcript segment.
