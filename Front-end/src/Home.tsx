import { useEffect, useState } from "react";
import { invoke } from "@tauri-apps/api/core";
import { emitTo, listen } from "@tauri-apps/api/event";
import Icon, { type IconName } from "./Icon";
import {
  decisions,
  durationText,
  exampleLines,
  initials,
  listMeetings,
  preview,
  summary,
  transcript,
  type Line,
  type Meeting,
} from "./meetings";
import { Analysis, Calendar, Settings, SignIn, Tasks } from "./Workspace";
import "./App.css";
import Live from "./Live";

const nav = [
  "Home",
  "Calendar",
  "Past Meetings",
  "Analysis",
  "Settings",
] as const;
const navIcons: IconName[] = ["home", "calendar", "video", "spark", "settings"];
type View = (typeof nav)[number] | "Review" | "Sign in" | "Live AI";
const tabs = ["Summary", "Transcript", "Q&A Chat", "Tasks"];
const barHeights = [
  7, 14, 24, 36, 21, 40, 26, 14, 31, 43, 19, 12, 28, 16, 9, 21, 12, 7,
];

function Faces() {
  return (
    <div className="faces" aria-hidden>
      <i />
      <i />
      <i />
    </div>
  );
}
function State({ state }: { state: string }) {
  return <span className={"status " + state.toLowerCase()}>{state}</span>;
}
function Lines({ lines, loading }: { lines: Line[]; loading: boolean }) {
  if (!lines.length)
    return (
      <p className="empty">
        {loading ? "Loading transcript…" : "No transcript to show."}
      </p>
    );
  return (
    <div className="lines">
      {lines.map(({ speaker, at, text }, i) => (
        <div className="line" key={i}>
          <span className="avatar">{initials(speaker)}</span>
          <div>
            <strong>{speaker}</strong> <time>{at}</time>
            <p>{text}</p>
          </div>
        </div>
      ))}
    </div>
  );
}
function Past({
  meetings,
  open,
}: {
  meetings: Meeting[];
  open: (m: Meeting) => void;
}) {
  const [filter, setFilter] = useState(0);
  const [query, setQuery] = useState("");
  const now = new Date(),
    monday = new Date(now);
  monday.setDate(now.getDate() - ((now.getDay() + 6) % 7));
  monday.setHours(0, 0, 0, 0);
  const filtered = meetings.filter((m, i) => {
    if (
      ![m.title, m.platform, m.description]
        .join(" ")
        .toLowerCase()
        .includes(query.toLowerCase())
    )
      return false;
    if (filter === 1) return m.date ? m.date >= monday : i < 2;
    if (filter === 2)
      return m.date
        ? m.date >= new Date(now.getFullYear(), now.getMonth(), 1)
        : i < 2;
    return filter === 0 || !["Processed", "Completed"].includes(m.state);
  });
  return (
    <>
      <div className="between tools">
        <div className="row chips">
          {["All", "This week", "This month", "Needs attention"].map((f, i) => (
            <button
              key={f}
              className={filter === i ? "chip on" : "chip"}
              onClick={() => setFilter(i)}
            >
              {f}
            </button>
          ))}
        </div>
        <label className="search">
          <Icon name="search" />
          <input
            type="search"
            placeholder="Search past meetings..."
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
        </label>
      </div>
      <div className="meeting-grid">
        {filtered.map((m) => (
          <button
            key={m.id}
            className="card meeting-card"
            onClick={() => open(m)}
          >
            <div className="between">
              <span className="chip">{m.platform}</span>
              <State state={m.state} />
            </div>
            <h3>{m.title}</h3>
            <small>
              {m.when} • {durationText(m.duration)}
            </small>
            <p>{m.description}</p>
            <div className="between">
              <Faces />
              <small>{m.detail}</small>
            </div>
          </button>
        ))}
      </div>
      {!filtered.length && (
        <div className="card empty">
          {meetings.length
            ? "No meetings match these filters."
            : "Your recordings will appear here."}
        </div>
      )}
      <small>
        Showing {filtered.length} of {meetings.length} meetings
      </small>
    </>
  );
}

export default function Home() {
  const [view, setView] = useState<View>("Home");
  const [tab, setTab] = useState("Transcript");
  const [panel, setPanel] = useState("Transcript");
  const [email, setEmail] = useState<string | null>(null);
  const [ready, setReady] = useState(false);
  const [items, setItems] = useState<Meeting[]>([]);
  const [selected, setSelected] = useState("");
  const [lines, setLines] = useState<Line[]>([]);
  const [query, setQuery] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [revision, refresh] = useState(0);
  const [menu, setMenu] = useState("");
  const [audioSettings, setAudioSettings] = useState(false);
  const [busy, setBusy] = useState(false);
  const demo = ready && !email;
  const meetings = demo ? preview : items;
  const meeting = meetings.find((m) => m.id === selected) || meetings[0];
  const sample = demo && meeting === preview[0];
  const shown = sample ? exampleLines : lines;
  const name = demo ? "Sanika" : email?.split(/[@._-]/)[0] || "there";
  const first = name[0].toUpperCase() + name.slice(1);
  const go = (page: View) => {
    setMenu("");
    setView(page);
    setQuery("");
    setAudioSettings(false);
    if (page === "Home") setSelected("");
    document.querySelector(".workspace")?.scrollTo(0, 0);
  };
  const open = (m: Meeting, section = "Transcript") => {
    setSelected(m.id);
    setTab(section);
    go("Review");
  };
  useEffect(() => {
    invoke<{ email: string } | null>("auth_status")
      .then((a) => setEmail(a?.email || null))
      .catch(() => setEmail(null))
      .finally(() => setReady(true));
    const changed = listen("library-changed", () => refresh((n) => n + 1));
    const signIn = listen("sign-in", () => go("Sign in"));
    const live = listen("live-started", () => go("Live AI"));
    const audio = listen("audio-settings", () => {
      setMenu("");
      setView("Settings");
      setAudioSettings(true);
    });
    return () => {
      for (const p of [changed, audio, signIn, live]) void p.then((fn) => fn());
    };
  }, []);
  useEffect(() => {
    if (!email) return;
    let active = true;
    const load = () =>
      listMeetings()
        .then((data) => {
          if (active) {
            setItems(data);
            setError("");
          }
        })
        .catch((e) => {
          if (active) setError(String(e));
        });
    void load();
    const timer = setInterval(() => {
      if (!document.hidden) void load();
    }, 20000);
    window.addEventListener("focus", load);
    return () => {
      active = false;
      clearInterval(timer);
      window.removeEventListener("focus", load);
    };
  }, [email, revision]);
  useEffect(() => {
    setLines([]);
    if (!email || !meeting || !["Home", "Review"].includes(view)) return;
    let stale = false;
    setLoading(true);
    transcript(meeting.id, view === "Review", () => stale)
      .then((data) => {
        if (!stale) setLines(data);
      })
      .catch((e) => {
        if (!stale) setNotice(String(e));
      })
      .finally(() => {
        if (!stale) setLoading(false);
      });
    return () => {
      stale = true;
    };
  }, [email, meeting?.id, meeting?.state, view, revision]);
  useEffect(() => {
    if (!notice) return;
    const id = setTimeout(() => setNotice(""), 4500);
    return () => clearTimeout(id);
  }, [notice]);
  function account(value: string | null) {
    setEmail(value);
    setItems([]);
    setLines([]);
    setError("");
    setLoading(false);
    void emitTo("toggle-bar", "account-changed", Boolean(value));
    go("Home");
  }
  async function record() {
    if (busy) return;
    setBusy(true);
    try {
      await invoke("open_toggle_bar");
      if (await invoke("capture_status"))
        setNotice(
          "A session is already active. Use the floating bar to pause or stop.",
        );
      else await emitTo("toggle-bar", "request-record");
    } catch (e) {
      setNotice(String(e));
    } finally {
      setBusy(false);
    }
  }
  function exportText() {
    if (!shown.length) {
      setNotice("There is no transcript to export yet.");
      return;
    }
    const a = document.createElement("a");
    a.href = URL.createObjectURL(
      new Blob(
        [shown.map((l) => l.at + " " + l.speaker + "  " + l.text).join("\n")],
        { type: "text/plain" },
      ),
    );
    a.download = "Owlie-transcript.txt";
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  }
  if (view === "Sign in")
    return <SignIn onBack={() => go("Home")} onLogin={account} />;
  const totals = items.reduce((n, m) => n + m.duration, 0);
  const subtitle =
    view === "Settings"
      ? "Choose how Owlie captures, stores and protects your meetings."
      : view === "Calendar"
        ? "Scheduled meetings from Google Calendar, next to the ones you have recorded."
        : view === "Analysis"
          ? "Scheduled meetings, task status and patterns across your meetings."
          : view === "Review" && meeting
            ? [
                meeting.platform,
                meeting.when,
                durationText(meeting.duration),
              ].join(" • ")
            : "Every captured conversation, with its summary, chat and tasks one click away.";
  const ask = (
    <button
      className="ask"
      onClick={() =>
        meeting
          ? open(meeting, "Q&A Chat")
          : setNotice("Select a meeting first.")
      }
    >
      Ask Owlie anything about this meeting...
      <span>
        <Icon name="arrow" size={16} />
      </span>
    </button>
  );
  const insights = (
    <ul>
      {decisions.map((d) => (
        <li key={d}>{d}</li>
      ))}
    </ul>
  );
  const future = (
    <p className="muted">
      This feature is available in the sample workspace only.
    </p>
  );
  const hour = new Date().getHours();
  return (
    <div
      className="shell"
      onKeyDown={(e) => {
        if (e.key === "Escape") setMenu("");
      }}
    >
      <aside className="sidebar">
        <button className="logo" onClick={() => go("Home")}>
          <Icon name="owl" size={34} />
          Owlie<span>.ai</span>
        </button>
        <nav>
          <button aria-current={view === "Live AI" ? "page" : undefined}
            onClick={() => go("Live AI")}>
            <Icon name="spark" /> Live AI
          </button>
          {nav.map((v, i) => (
            <button
              key={v}
              aria-current={
                v === view || (view === "Review" && i === 2)
                  ? "page"
                  : undefined
              }
              onClick={() => go(v)}
            >
              <Icon name={navIcons[i]} />
              {v}
            </button>
          ))}
        </nav>
        <button
          className="account"
          onClick={() => go(email ? "Settings" : "Sign in")}
        >
          <b>Owlie.ai</b>
          <br />
          Your AI meeting companion
          <span>{email || "Sample data  ·  Sign in →"}</span>
        </button>
      </aside>
      <main className="workspace" key={view}>
        {error && (
          <div className="error">
            {error} <button onClick={() => refresh((n) => n + 1)}>Retry</button>{" "}
            · <button onClick={() => go("Sign in")}>Sign in</button>
          </div>
        )}
        {view === "Live AI" ? (
          email ? <Live key={email} record={record} /> : (
            <div className="live-page">
              <header>
                <h1>Live AI</h1>
                <p>Follow the meeting with local captions and speaker labels.</p>
              </header>
              <section className="card pad">
                <h2>Start with everyone’s consent</h2>
                <p>Sign in to enable live notes, spot possible actions and ask questions about what’s been said.</p>
                <p>Live previews run on this PC with Docker Desktop. After you stop, Owlie uploads the encrypted recording for the final transcript.</p>
                <button className="btn" onClick={() => go("Sign in")}>Sign in to continue</button>
              </section>
            </div>
          )
        ) : view === "Home" ? (
          <div className="dashboard">
            <div className="dashboard-body">
              <header>
                <h1>
                  Good{" "}
                  {demo || hour < 12
                    ? "morning"
                    : hour < 18
                      ? "afternoon"
                      : "evening"}
                  , {first}!
                </h1>
                <p>Let's make your meetings more productive.</p>
              </header>
              <div className="metrics">
                {[
                  "Total Meetings",
                  "Total Duration",
                  "Key Insights",
                  "Avg Accuracy",
                ].map((label, i) => (
                  <div key={label} className="card metric">
                    <div className="tile">
                      <Icon name={navIconsMetric[i]} size={22} />
                    </div>
                    <div>
                      <b>
                        {demo
                          ? ["24", "36h 20m", "128", "92%"][i]
                          : [items.length, durationText(totals), "—", "—"][i]}
                      </b>
                      <small>
                        {label}{" "}
                        {demo && <em>{["+12%", "+8%", "+20%", ""][i]}</em>}
                      </small>
                    </div>
                  </div>
                ))}
              </div>
              <section className="hero">
                <div className="monitor" aria-hidden>
                  <div>
                    {barHeights.map((h, i) => (
                      <i key={i} style={{ height: h }} />
                    ))}
                  </div>
                </div>
                <h2>
                  Record. Transcribe.
                  <br />
                  <span>Get Insights.</span>
                </h2>
                <p>Your AI meeting companion for smarter collaboration.</p>
                <button className="btn" onClick={record} disabled={busy}>
                  <Icon name="play" size={14} />
                  Start Recording
                </button>
              </section>
              <div className="between">
                <h2>Recent Meetings</h2>
                <button className="text" onClick={() => go("Past Meetings")}>
                  See all →
                </button>
              </div>
              <section className="card recent">
                {meetings.slice(0, 3).map((m) => (
                  <div key={m.id} className="recent-row">
                    <button className="recent-link" onClick={() => open(m)}>
                      <span className="tile">
                        <Icon name="video" size={22} />
                      </span>
                      <span className="subject">
                        <strong>{m.title}</strong>
                        <small>
                          {m.when} • {durationText(m.duration)}
                        </small>
                      </span>
                      {demo && <Faces />}
                      <State state={m.state} />
                    </button>
                    <button
                      className="more"
                      aria-label={"Options for " + m.title}
                      onClick={() => setMenu(menu === m.id ? "" : m.id)}
                    >
                      <Icon name="more" size={18} />
                    </button>
                    {menu === m.id && (
                      <div className="menu">
                        {tabs.map((t) => (
                          <button key={t} onClick={() => open(m, t)}>
                            {t}
                          </button>
                        ))}
                      </div>
                    )}
                  </div>
                ))}
                {!meetings.length && (
                  <p className="empty">
                    {ready
                      ? "Your first recording will appear here."
                      : "Loading…"}
                  </p>
                )}
              </section>
            </div>
            <div className="rail">
              <section className="card preview">
                <div className="tabs">
                  {["Transcript", "Insights", "Summary"].map((t) => (
                    <button
                      key={t}
                      aria-pressed={t === panel}
                      onClick={() => setPanel(t)}
                    >
                      {t}
                    </button>
                  ))}
                </div>
                <div className="excerpt">
                  {panel === "Transcript" ? (
                    <Lines lines={shown.slice(0, 4)} loading={loading} />
                  ) : !sample ? (
                    future
                  ) : panel === "Summary" ? (
                    <p>{summary}</p>
                  ) : (
                    insights
                  )}
                </div>
                {ask}
              </section>
              <section className="card quick">
                <h3>Quick Actions</h3>
                <div>
                  {[
                    "New Meeting",
                    "Upload Recording",
                    "View Analytics",
                    "Settings",
                  ].map((title, i) => (
                    <button
                      key={title}
                      onClick={() => {
                        if (!i) void record();
                        else if (i === 1) {
                          go("Settings");
                          setAudioSettings(false);
                          setMenu("uploads");
                        } else go(i === 2 ? "Analysis" : "Settings");
                      }}
                    >
                      <span className="tile">
                        <Icon name={quickIcons[i]} />
                      </span>
                      {title}
                    </button>
                  ))}
                </div>
              </section>
            </div>
          </div>
        ) : (
          <>
            <header className="between">
              <div>
                <h1>{view === "Review" ? meeting?.title : view}</h1>
                <p>{subtitle}</p>
              </div>
              <div className="row">
                {view === "Review" && (
                  <button className="btn pale" onClick={exportText}>
                    <Icon name="download" size={16} />
                    Export
                  </button>
                )}
                <button
                  className="circle"
                  title="Meeting updates"
                  onClick={() => {
                    const processing = meetings.find(
                      (m) => m.state === "Processing",
                    );
                    setNotice(
                      processing
                        ? processing.title + " is processing."
                        : "No processing updates.",
                    );
                  }}
                >
                  <Icon name="bell" />
                </button>
                <button
                  className="circle green"
                  title={email || "Sign in"}
                  onClick={() => go(email ? "Settings" : "Sign in")}
                >
                  {first[0]}
                </button>
              </div>
            </header>
            {view === "Past Meetings" && (
              <Past meetings={meetings} open={open} />
            )}
            {view === "Settings" && (
              <Settings
                key={audioSettings ? "audio" : menu}
                storage={menu === "uploads"}
                email={email}
                login={() => go("Sign in")}
                logout={() => account(null)}
                notify={setNotice}
              />
            )}
            {view === "Calendar" && (
              <Calendar demo={demo} meetings={meetings} open={open} />
            )}
            {view === "Analysis" && (
              <Analysis
                demo={demo}
                meetings={meetings}
                calendar={() => go("Calendar")}
              />
            )}
            {view === "Review" && meeting && (
              <>
                <div className="tabs">
                  {tabs.map((t) => (
                    <button
                      key={t}
                      aria-pressed={tab === t}
                      onClick={() => setTab(t)}
                    >
                      {t}
                    </button>
                  ))}
                </div>
                {tab === "Transcript" ? (
                  <div className="columns">
                    <div className="stack">
                      <section className="card pad">
                        <div className="between">
                          <h2>Transcript</h2>
                          <label className="search">
                            <Icon name="search" />
                            <input
                              type="search"
                              placeholder="Search in this meeting..."
                              value={query}
                              onChange={(e) => setQuery(e.target.value)}
                            />
                          </label>
                        </div>
                        <Lines
                          lines={shown.filter((l) =>
                            (l.text + l.speaker)
                              .toLowerCase()
                              .includes(query.toLowerCase()),
                          )}
                          loading={loading}
                        />
                      </section>
                      {ask}
                    </div>
                    <div className="stack">
                      <section className="card pad">
                        <h2>Speakers</h2>
                        {Array.from(new Set(shown.map((l) => l.speaker))).map(
                          (s) => (
                            <p className="row" key={s}>
                              <span className="avatar">{initials(s)}</span>
                              {s}
                            </p>
                          ),
                        )}
                        {!shown.length && <small>{meeting.state}</small>}
                      </section>
                      <section className="card pad">
                        <h2>Summary</h2>
                        <p>{sample ? summary : meeting.description}</p>
                      </section>
                    </div>
                  </div>
                ) : tab === "Summary" ? (
                  <div className="columns">
                    <div className="stack">
                      <section className="card pad">
                        <h2>Overview</h2>
                        <p>{sample ? summary : meeting.description}</p>
                      </section>
                      {sample && (
                        <>
                          <section className="card pad">
                            <h2>Key decisions</h2>
                            {insights}
                          </section>
                          <section className="card pad">
                            <h2>Topics discussed</h2>
                            {[
                              "UI design for the meeting assistant",
                              "Sharing initial mockups",
                              "Floating bar content",
                              "Consent notice wording",
                            ].map((t, i) => (
                              <p key={t}>
                                <time>{exampleLines[i].at}</time> {t}
                              </p>
                            ))}
                          </section>
                        </>
                      )}
                    </div>
                    <div className="stack">
                      <section className="card pad">
                        <h2>Meeting details</h2>
                        <p>{subtitle}</p>
                        <State state={meeting.state} />
                      </section>
                      <button
                        className="card pad between"
                        onClick={() => setTab("Tasks")}
                      >
                        Tasks <span>View all →</span>
                      </button>
                    </div>
                  </div>
                ) : tab === "Tasks" && sample ? (
                  <Tasks />
                ) : tab === "Q&A Chat" && sample ? (
                  <div className="columns">
                    <section className="card pad chat">
                      <p>What did we decide about the theme?</p>
                      <p>
                        The team agreed to keep the design minimal and green.
                      </p>
                      <p>Who is sharing the mockups, and when?</p>
                      <p>
                        Akshay said he will share the initial mockups shortly.
                        No exact date or time was mentioned.
                      </p>
                      <button
                        className="btn pale"
                        onClick={() => setTab("Transcript")}
                      >
                        Check transcript
                      </button>
                    </section>
                    <section className="card pad">
                      <h2>Moments referenced</h2>
                      <Lines lines={exampleLines.slice(1, 4)} loading={false} />
                    </section>
                  </div>
                ) : (
                  future
                )}
              </>
            )}
          </>
        )}
      </main>
      {notice && (
        <button role="status" className="notice" onClick={() => setNotice("")}>
          {notice}
        </button>
      )}
    </div>
  );
}
const navIconsMetric: IconName[] = ["calendar", "clock", "spark", "check"];
const quickIcons: IconName[] = ["video", "upload", "chart", "settings"];
