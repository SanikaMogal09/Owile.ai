import { invoke } from "@tauri-apps/api/core";

export type Meeting = {
  id: string;
  title: string;
  when: string;
  duration: number;
  platform: string;
  state: string;
  description: string;
  detail: string;
  date?: Date;
};
export type Line = { speaker: string; at: string; text: string };
export const preview: Meeting[] = [
  [
    "Zoom",
    "Processed",
    "Product Planning Sync",
    "Today • 10:30 AM",
    42,
    "Agreed on a minimal green theme and a compact floating bar for capture.",
    "4 tasks • 3 decisions",
  ],
  [
    "Microsoft Teams",
    "Processed",
    "Team Design Review",
    "Yesterday • 3:00 PM",
    72,
    "Reviewed dashboard layouts and settled the toggle bar states.",
    "5 tasks • 2 decisions",
  ],
  [
    "Google Meet",
    "Processed",
    "Sprint Retrospective",
    "30 Nov • 11:00 AM",
    38,
    "Looked at what slowed the sprint and picked two process fixes.",
    "4 tasks • 3 decisions",
  ],
  [
    "Zoom",
    "Processing",
    "Client Onboarding Call",
    "28 Nov • 4:30 PM",
    54,
    "The summary appears here once processing finishes.",
    "Processing…",
  ],
  [
    "Google Meet",
    "Processed",
    "Weekly Standup",
    "27 Nov • 9:30 AM",
    15,
    "Quick status round. One blocker on audio device selection.",
    "2 tasks • 1 decision",
  ],
  [
    "Microsoft Teams",
    "Failed",
    "Hackathon Kickoff",
    "25 Nov • 2:00 PM",
    63,
    "Upload failed. Retry to process this recording.",
    "Upload failed",
  ],
].map(([platform, state, title, when, duration, description, detail], i) => ({
  id: "example-" + i,
  platform: String(platform),
  state: String(state),
  title: String(title),
  when: String(when),
  duration: Number(duration),
  description: String(description),
  detail: String(detail),
}));
export const exampleLines: Line[] = [
  [
    "Sanika Mogal",
    "00:01:24",
    "We can start with the UI design for our meeting assistant.",
  ],
  ["Akshay Kurda", "00:01:32", "Sure! I'll share the initial mockups shortly."],
  [
    "Tanvi Abhale",
    "00:01:40",
    "Looks great. Let's keep the theme minimal and green.",
  ],
  [
    "Sankalp Panchabhai",
    "00:01:48",
    "Agreed. We can take inspiration from modern products like Meet and Teams.",
  ],
  [
    "Sanika Mogal",
    "00:01:55",
    "Let's also decide what the floating bar should show during capture.",
  ],
  [
    "Sankalp Panchabhai",
    "00:02:08",
    "Elapsed time, a recording dot, and a clear stop button are enough.",
  ],
].map(([speaker, at, text]) => ({ speaker, at, text }));
export const summary =
  "The team kicked off the UI design for their meeting assistant. They agreed on a minimal green look, a compact floating bar that shows recording state, elapsed time and a stop control. Akshay will share the first mockups.";
export const decisions = [
  "Keep the theme minimal and green",
  "Use a compact floating bar during capture",
  "Take inspiration from modern meeting products",
];
export const durationText = (n: number) =>
  n >= 60
    ? Math.floor(n / 60) + "h " + String(n % 60).padStart(2, "0") + " min"
    : n + " min";
export const initials = (name: string) =>
  name
    .split(" ")
    .map((n) => n[0])
    .join("")
    .slice(0, 2)
    .toUpperCase();
type ApiMeeting = {
  id: string;
  title: string | null;
  status: string;
  started_at: string;
  ended_at: string | null;
  processing?: { stage: string; progress: number };
};
export async function listMeetings(): Promise<Meeting[]> {
  const rows = await invoke<ApiMeeting[]>("meeting_data");
  return rows.map((m) => {
    const date = new Date(m.started_at);
    const duration = m.ended_at
      ? Math.max(
          1,
          Math.round((Date.parse(m.ended_at) - date.getTime()) / 60000),
        )
      : 0;
    const when =
      date.toLocaleDateString(undefined, { day: "numeric", month: "short" }) +
      " • " +
      date.toLocaleTimeString(undefined, {
        hour: "numeric",
        minute: "2-digit",
      });
    const state =
      m.processing?.stage === "partial"
        ? "Transcript ready"
        : m.status === "Completed"
          ? "Processed"
          : m.status;
    return {
      id: m.id,
      title: m.title || "Untitled meeting",
      platform: "Owlie.ai",
      when,
      date,
      duration,
      state,
      description:
        state === "Transcript ready"
          ? "Transcript available without speaker labels."
          : state === "Processed"
            ? "Open the timestamped transcript."
            : "Recording status · " + state,
      detail: m.processing
        ? m.processing.stage + " · " + m.processing.progress + "%"
        : state,
    };
  });
}
export async function transcript(
  meetingId: string,
  full: boolean,
  cancelled: () => boolean,
) {
  type Speaker = {
    id: string;
    display_name: string | null;
    speaker_key: string;
  };
  type Page = {
    segments: { speaker_id: string | null; start_ms: number; text: string }[];
    next_after: number | null;
  };
  const speakers = await invoke<Speaker[]>("meeting_data", {
    meetingId,
    resource: "speakers",
  });
  const names = new Map(
    speakers.map((s) => [s.id, s.display_name || s.speaker_key]),
  );
  const lines: Line[] = [];
  let after: number | null = -1;
  while (after !== null && !cancelled()) {
    const page: Page = await invoke("meeting_data", {
      meetingId,
      resource: "transcript",
      after,
    });
    for (const seg of page.segments) {
      const speaker = names.get(seg.speaker_id || "") || "Speaker";
      const prev = lines[lines.length - 1];
      if (
        !seg.speaker_id &&
        prev &&
        prev.speaker === speaker &&
        prev.text.length < 100
      )
        prev.text += seg.text;
      else
        lines.push({
          speaker,
          at: new Date(seg.start_ms).toISOString().slice(11, 19),
          text: seg.text,
        });
    }
    if (!full) break;
    after = page.next_after;
  }
  return lines;
}
