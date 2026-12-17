import { useEffect, useState } from "react";
import { invoke } from "@tauri-apps/api/core";
import Icon, { type IconName } from "./Icon";
import type { Meeting } from "./meetings";

export function SignIn({
  onLogin,
  onBack,
}: {
  onLogin: (email: string) => void;
  onBack: () => void;
}) {
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [google, setGoogle] = useState(false);
  useEffect(() => {
    if (!google) return;
    return () => {
      void invoke("cancel_google_login");
    };
  }, [google]);

  async function googleLogin() {
    setError("");
    setGoogle(true);
    try {
      const user = await invoke<{ email: string }>("google_login");
      onLogin(user.email);
    } catch (err) {
      setError(
        typeof err === "string" ? err : "Google sign-in failed. Try again.",
      );
    } finally {
      setGoogle(false);
    }
  }
  return (
    <main className="login">
      <section>
        <div className="row">
          <Icon name="owl" size={42} />
          Owlie.ai
        </div>
        <div>
          <h1>
            Record. Transcribe.
            <br />
            Get Insights.
          </h1>
          <p>
            Your AI meeting companion for Zoom, Teams, Meet and every call in
            between.
          </p>
        </div>
        <span>Recording only starts when you press start.</span>
      </section>
      <form
        onSubmit={async (e) => {
          e.preventDefault();
          if (google || busy) return;
          setBusy(true);
          setError("");
          const form = new FormData(e.currentTarget);
          try {
            const user = await invoke<{ email: string }>("login", {
              email: form.get("email"),
              password: form.get("password"),
            });
            onLogin(user.email);
          } catch {
            setError(
              "Sign-in failed. Check your email, password and connection.",
            );
          } finally {
            setBusy(false);
          }
        }}
      >
        <h1>Welcome back</h1>
        <p>Sign in to your Owlie workspace.</p>
        <button
          type="button"
          className="google-login"
          disabled={busy || google}
          onClick={googleLogin}
        >
          <svg width="20" height="20" viewBox="0 0 24 24" aria-hidden="true">
            <path
              fill="#4285F4"
              d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92a5.06 5.06 0 0 1-2.2 3.32v2.76h3.57c2.09-1.92 3.27-4.75 3.27-8.09Z"
            />
            <path
              fill="#34A853"
              d="M12 23c2.97 0 5.46-.98 7.29-2.66l-3.57-2.76c-.99.66-2.25 1.06-3.72 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84A11 11 0 0 0 12 23Z"
            />
            <path
              fill="#FBBC05"
              d="M5.84 14.11a6.65 6.65 0 0 1 0-4.22V7.05H2.18a11 11 0 0 0 0 9.9Z"
            />
            <path
              fill="#EA4335"
              d="M12 5.36c1.62 0 3.06.56 4.2 1.64l3.15-3.15A10.55 10.55 0 0 0 12 1 11 11 0 0 0 2.18 7.05l3.66 2.84C6.71 7.29 9.14 5.36 12 5.36Z"
            />
          </svg>
          Continue with Google
        </button>
        {google ? (
          <div role="status">
            Finish signing in in your browser. You have three minutes.
            <button
              type="button"
              className="text"
              onClick={() => void invoke("cancel_google_login")}
            >
              Cancel Google sign-in
            </button>
          </div>
        ) : (
          <small className="email-divider">or sign in with email</small>
        )}
        <label>
          Email
          <input
            required
            type="email"
            name="email"
            autoComplete="username"
            placeholder="you@college.edu"
          />
        </label>
        <label>
          Password
          <input
            required
            type="password"
            name="password"
            autoComplete="current-password"
            placeholder="Enter your password"
          />
        </label>
        <small>
          You'll stay signed in on this device until you sign out or your
          session expires.
        </small>
        {error && (
          <p role="alert" className="error">
            {error}
          </p>
        )}
        <button className="btn" disabled={busy || google}>
          {busy ? "Signing in…" : "Sign in"}
        </button>
        <button
          type="button"
          className="text"
          disabled={busy || google}
          onClick={onBack}
        >
          ← Back to dashboard
        </button>
      </form>
    </main>
  );
}

type Device = { name: string; is_loopback: boolean };
type Session = { id: string; started_at: number; dir: string; status: string };
const settings = [
  "Audio & Capture",
  "Toggle bar",
  "Consent & Privacy",
  "Storage & Retention",
  "Account",
];
const icons: IconName[] = ["mic", "settings", "lock", "storage", "person"];
export function Settings({
  storage,
  email,
  login,
  logout,
  notify,
}: {
  storage: boolean;
  email: string | null;
  login: () => void;
  logout: () => void;
  notify: (msg: string) => void;
}) {
  const [part, setPart] = useState(storage ? 3 : 0);
  const [devices, setDevices] = useState<Device[]>([]);
  const [sessions, setSessions] = useState<Session[]>([]);
  const [mic, setMic] = useState(localStorage.getItem("mic") || "");
  const [system, setSystem] = useState(localStorage.getItem("system") || "");
  const [reminder, setReminder] = useState(
    localStorage.getItem("consent") !== "off",
  );
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    invoke<Device[]>("list_input_devices")
      .then(setDevices)
      .catch(() => notify("Audio devices unavailable."));
    if (part === 3)
      invoke<Session[]>("list_sessions")
        .then((s) => setSessions(s.sort((a, b) => b.started_at - a.started_at)))
        .catch(() => notify("Could not load recordings."));
  }, [part, notify]);
  function save() {
    localStorage.setItem("mic", mic);
    localStorage.setItem("system", system);
    localStorage.setItem("consent", reminder ? "on" : "off");
    notify("Settings saved for your next recording.");
  }
  return (
    <div className="settings-grid">
      <div className="card settings-list">
        {settings.map((s, i) => (
          <button
            className={part === i ? "active" : ""}
            key={s}
            onClick={() => setPart(i)}
          >
            <Icon name={icons[i]} />
            {s}
          </button>
        ))}
      </div>
      <section className="card pad">
        <h2>{settings[part]}</h2>
        {part === 0 && (
          <>
            {["System audio source", "Microphone"].map((title, i) => (
              <label className="setting" key={title}>
                <span>
                  <strong>{title}</strong>
                  <small>
                    {i
                      ? "Recorded as a separate track so your voice stays distinct."
                      : "Captures what your speakers or headset play, so remote participants are recorded."}
                  </small>
                </span>
                <select
                  value={i ? mic : system}
                  onChange={(e) => (i ? setMic : setSystem)(e.target.value)}
                >
                  <option value="">
                    {i ? "Default microphone" : "Automatic loopback"}
                  </option>
                  {devices
                    .filter((d) => d.is_loopback === !i)
                    .map((d) => (
                      <option key={d.name}>{d.name}</option>
                    ))}
                </select>
              </label>
            ))}
            <div className="setting">
              <span>
                <strong>Process-specific capture</strong>
                <small>
                  Current capture includes system sounds from other apps.
                </small>
              </span>
              <span className="chip">Unavailable</span>
            </div>
            <div className="setting">
              <span>
                <strong>Meeting detection prompts</strong>
                <small>
                  Start manually from the floating bar. Owlie never starts on
                  its own.
                </small>
              </span>
              <span className="chip">Manual</span>
            </div>
          </>
        )}
        {(part === 0 || part === 2) && (
          <>
            <label className="setting">
              <span>
                <strong>Show consent reminder before every capture</strong>
                <small>
                  Remind you to tell participants and follow your organisation’s
                  policy.
                </small>
              </span>
              <input
                type="checkbox"
                role="switch"
                checked={reminder}
                onChange={(e) => setReminder(e.target.checked)}
              />
            </label>
            <button className="btn" onClick={save}>
              Save changes
            </button>
          </>
        )}
        {part === 1 && (
          <>
            <p>
              The floating bar stays above your other windows. Use the arrow to
              reopen the dashboard.
            </p>
            <button className="btn" onClick={() => invoke("open_toggle_bar")}>
              Show toggle bar
            </button>
          </>
        )}
        {part === 3 && (
          <>
            <p>
              Recordings on this PC are encrypted and retained after upload.
              Only upload your own recordings.
            </p>
            {!sessions.length && <small>No local recordings found.</small>}
            {sessions.map((s) => (
              <div className="setting" key={s.id}>
                <span>
                  {new Date(s.started_at).toLocaleString()}
                  <small>{s.status}</small>
                </span>
                {s.status === "completed" && (
                  <button
                    disabled={busy}
                    className="btn pale"
                    onClick={async () => {
                      if (!email) {
                        login();
                        return;
                      }
                      if (
                        !window.confirm(
                          "Upload this recording to " + email + "?",
                        )
                      )
                        return;
                      setBusy(true);
                      try {
                        await invoke("upload_session", { dir: s.dir });
                        notify("Upload verified.");
                      } catch {
                        notify(
                          "Could not upload. Check your account and connection.",
                        );
                      } finally {
                        setBusy(false);
                      }
                    }}
                  >
                    {email ? "Upload / resume" : "Sign in"}
                  </button>
                )}
              </div>
            ))}
          </>
        )}
        {part === 4 && (
          <>
            <p>
              {email || "Sign in to view your own recordings and transcripts."}
            </p>
            <button
              className="btn"
              onClick={async () => {
                if (email) {
                  try {
                    await invoke("logout");
                    logout();
                  } catch {
                    notify("Could not sign out. Stop any active recording first.");
                  }
                } else login();
              }}
            >
              {email ? "Sign out" : "Sign in"}
            </button>
          </>
        )}
      </section>
    </div>
  );
}
const events = [
  [7, "9:30", "Weekly Standup"],
  [8, "4:30", "Client Onboarding"],
  [10, "2:00", "Demo prep"],
  [12, "11:00", "Research Interview"],
  [14, "9:30", "Weekly Standup"],
  [17, "11:00", "Project Review"],
  [21, "9:30", "Weekly Standup"],
] as const;
function Upcoming({ demo }: { demo: boolean }) {
  return demo ? (
    <>
      {events.slice(0, 4).map(([day, time, title]) => (
        <div className="event row" key={day}>
          <span>
            DEC<b>{day}</b>
          </span>
          <div>
            <strong>{title}</strong>
            <small>
              {time} •{" "}
              {day === 8
                ? "Zoom"
                : day === 10
                  ? "Microsoft Teams"
                  : "Google Meet"}
            </small>
          </div>
        </div>
      ))}
    </>
  ) : (
    <p className="muted">No scheduled meetings.</p>
  );
}
export function Calendar({
  demo,
  meetings,
  open,
}: {
  demo: boolean;
  meetings: Meeting[];
  open: (m: Meeting) => void;
}) {
  const [date, change] = useState(demo ? new Date(2026, 11, 7) : new Date());
  const [mode, setMode] = useState(0);
  const [chosen, choose] = useState("");
  const month = date.getMonth(),
    year = date.getFullYear();
  const start = new Date(year, month, mode === 0 ? 1 : date.getDate());
  if (mode !== 2) start.setDate(start.getDate() - ((start.getDay() + 6) % 7));
  const count =
    mode === 2
      ? 1
      : mode === 1
        ? 7
        : Math.ceil(
            (((new Date(year, month, 1).getDay() + 6) % 7) +
              new Date(year, month + 1, 0).getDate()) /
              7,
          ) * 7;
  function move(step: number) {
    change(
      mode === 0
        ? new Date(year, month + step, 1)
        : new Date(year, month, date.getDate() + step * count),
    );
    choose("");
  }
  return (
    <div className="columns calendar">
      <section className="card">
        <div className="between">
          <div className="row">
            <h2>
              {date.toLocaleString("en", { month: "long", year: "numeric" })}
            </h2>
            <button onClick={() => move(-1)} aria-label="Previous period">
              ‹
            </button>
            <button onClick={() => move(1)} aria-label="Next period">
              ›
            </button>
          </div>
          <div className="row chips">
            {["Month", "Week", "Day"].map((m, i) => (
              <button
                key={m}
                className={mode === i ? "chip on" : "chip"}
                onClick={() => setMode(i)}
              >
                {m}
              </button>
            ))}
          </div>
        </div>
        <div className={"dates " + (mode === 2 ? "day" : "")}>
          {mode !== 2 &&
            ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"].map((d) => (
              <b key={d}>{d}</b>
            ))}
          {Array.from({ length: count }, (_, i) => {
            const d = new Date(start);
            d.setDate(start.getDate() + i);
            const num = d.getDate(),
              example = demo && d.getMonth() === 11 && d.getFullYear() === 2026;
            const event = example && events.find((e) => e[0] === num);
            const list = meetings.filter((m, j) =>
              demo
                ? example && [5, 4, 1][j] === num
                : m.date?.toDateString() === d.toDateString(),
            );
            return (
              <div className={d.getMonth() !== month ? "outside" : ""} key={i}>
                <button
                  className={
                    date.toDateString() === d.toDateString() ? "active" : ""
                  }
                  onClick={() => {
                    change(d);
                    choose("");
                  }}
                >
                  {num}
                </button>
                {event && (
                  <button
                    className="appointment"
                    onClick={() => {
                      change(d);
                      choose(event[1] + " · " + event[2]);
                    }}
                  >
                    {event[1]} {event[2]}
                  </button>
                )}
                {list.map((m) => (
                  <button
                    className="appointment recorded"
                    key={m.id}
                    onClick={() => open(m)}
                  >
                    ✓ {m.title}
                  </button>
                ))}
              </div>
            );
          })}
        </div>
      </section>
      <div className="stack">
        <section className="card pad">
          <h3>Google Calendar</h3>
          <p>
            {demo
              ? "Sample schedule · December 2026"
              : "Calendar sync is not connected."}
          </p>
          <small>Owlie never starts recording automatically.</small>
        </section>
        <section className="card pad">
          <h3>{chosen ? "Selected event" : "Upcoming"}</h3>
          {chosen ? <p>{chosen}</p> : <Upcoming demo={demo} />}
        </section>
      </div>
    </div>
  );
}
export function Analysis({
  demo,
  meetings,
  calendar,
}: {
  demo: boolean;
  meetings: Meeting[];
  calendar: () => void;
}) {
  const counts = Array.from(
    { length: 8 },
    (_, i) =>
      meetings.filter(
        (m) =>
          m.date &&
          Math.floor((Date.now() - m.date.getTime()) / 604800000) === 7 - i,
      ).length,
  );
  const values = demo ? [4, 6, 5, 8, 6, 9, 7, 10] : counts;
  return (
    <>
      <div className="metrics">
        {[
          "Meetings scheduled",
          "Tasks done",
          "Tasks in progress",
          "Tasks overdue",
        ].map((label, i) => (
          <div className="card metric" key={label}>
            <span className="tile">
              <Icon name={i === 0 ? "calendar" : i === 1 ? "check" : "clock"} />
            </span>
            <div>
              <b>{demo ? [6, "18 / 41", 12, 3][i] : "—"}</b>
              <small>{label}</small>
            </div>
          </div>
        ))}
      </div>
      <div className="analysis">
        <section className="card pad">
          <div className="between">
            <h2>Scheduled meetings</h2>
            <button className="text" onClick={calendar}>
              Open calendar
            </button>
          </div>
          <Upcoming demo={demo} />
        </section>
        <section className="card pad">
          <h2>Meetings per week</h2>
          <div className="chart">
            {values.map((v, i) => (
              <div key={i}>
                <b>{v}</b>
                <i style={{ height: (v / Math.max(...values, 1)) * 150 }} />
                <small>
                  {demo ? "W" + (41 + i) : i === 7 ? "Now" : "-" + (7 - i)}
                </small>
              </div>
            ))}
          </div>
        </section>
        <section className="card pad">
          <h2>Task status</h2>
          {demo ? (
            <div className="row">
              <div className="donut" />
              <div>
                {["Done  18", "In progress  12", "To do  8", "Overdue  3"].map(
                  (x) => (
                    <p key={x}>{x}</p>
                  ),
                )}
              </div>
            </div>
          ) : (
            <p>No tasks yet.</p>
          )}
        </section>
        <section className="card pad">
          <h2>Done by person</h2>
          {demo ? (
            ["Sanika", "Akshay", "Tanvi", "Sankalp"].map((name, i) => (
              <p className="between" key={name}>
                {name}
                <progress value={[6, 4, 5, 3][i]} max={[9, 10, 11, 11][i]} />
                {["6/9", "4/10", "5/11", "3/11"][i]}
              </p>
            ))
          ) : (
            <p>No task history yet.</p>
          )}
        </section>
      </div>
    </>
  );
}
export function Tasks() {
  const [filter, setFilter] = useState("All");
  const [rows, setRows] = useState([
    ["Share initial mockups", "Akshay Kurda", "7 Dec", "High", "In progress"],
    ["Review minimal green theme", "Tanvi Abhale", "8 Dec", "Medium", "To do"],
    [
      "Define floating bar states for capture",
      "Sanika Mogal",
      "9 Dec",
      "High",
      "Done",
    ],
    [
      "Collect inspiration from modern meeting products",
      "Sankalp Panchabhai",
      "10 Dec",
      "Low",
      "To do",
    ],
  ]);
  const states = ["To do", "In progress", "Done"];
  return (
    <>
      <div className="row chips">
        {["All", ...states].map((f) => (
          <button
            key={f}
            className={filter === f ? "chip on" : "chip"}
            onClick={() => setFilter(f)}
          >
            {f} {rows.filter((r) => f === "All" || r[4] === f).length}
          </button>
        ))}
      </div>
      <section className="card pad">
        <div className="task">
          {["Task", "Assignee", "Due", "Priority", "Status"].map((t) => (
            <strong key={t}>{t}</strong>
          ))}
        </div>
        {rows.map((r, i) =>
          filter === "All" || filter === r[4] ? (
            <div className="task" key={i}>
              {r.map((v, j) => {
                const change = (s: string) =>
                  setRows(
                    rows.map((a, k) =>
                      i === k ? a.map((x, l) => (j === l ? s : x)) : a,
                    ),
                  );
                return j === 4 ? (
                  <select
                    key={j}
                    aria-label="Status"
                    value={v}
                    onChange={(e) => change(e.target.value)}
                  >
                    {states.map((s) => (
                      <option key={s}>{s}</option>
                    ))}
                  </select>
                ) : (
                  <input
                    aria-label={["Task", "Assignee", "Due", "Priority"][j]}
                    key={j}
                    value={v}
                    onChange={(e) => change(e.target.value)}
                  />
                );
              })}
            </div>
          ) : null,
        )}
        <button
          className="btn pale"
          onClick={() => {
            setRows([
              ...rows,
              ["New task", "Unassigned", "—", "Medium", "To do"],
            ]);
            setFilter("All");
          }}
        >
          + Add task
        </button>
        <p>
          <small>Sample edits last until you leave this tab.</small>
        </p>
      </section>
    </>
  );
}
