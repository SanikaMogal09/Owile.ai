import { useEffect, useState, useRef } from "react";
import { invoke } from "@tauri-apps/api/core";
import { emitTo, listen } from "@tauri-apps/api/event";
import Icon from "./Icon";
import { Owl } from "./Owl";
import "./toggle.css";

export type CaptureState = "idle" | "capturing" | "paused" | "uploading";
type CaptureInfo = {
  session_id: string;
  session_dir: string;
  sys_sample_rate: number;
  mic_sample_rate: number;
};
type UploadProgress = {
  track: string;
  part: number;
  parts: number;
  percent: number;
};

/**
 * Consent-first session state. Nothing "records" until Start is pressed;
 * the timer is derived from real timestamps (no drift), pause accumulates
 * elapsed time so resume continues correctly.
 */
function useSession() {
  const [state, setState] = useState<CaptureState>("idle");
  const [accumulated, setAccumulated] = useState(0);
  const [lastResume, setLastResume] = useState(0);
  const [now, setNow] = useState(0);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [uploadPercent, setUploadPercent] = useState(0);
  const [signedIn, setSignedIn] = useState(false);

  useEffect(() => {
    invoke<{ email: string } | null>("auth_status")
      .then((a) => setSignedIn(Boolean(a)))
      .catch(() => setSignedIn(false));
  }, []);

  useEffect(() => {
    if (state !== "capturing") return;
    const id = setInterval(() => setNow(Date.now()), 500);
    return () => clearInterval(id);
  }, [state]);

  const starting = useRef(false);
  const start = async () => {
    if (starting.current || state !== "idle" || busy) return;
    if (!signedIn) {
      await invoke("open_main_window");
      await emitTo("main", "sign-in");
      return;
    }
    const liveAi = localStorage.getItem("liveAI") === "on";
    if (
      (liveAi || localStorage.getItem("consent") !== "off") &&
      !window.confirm(
        liveAi
          ? "Record system audio and microphone with local live AI captions and notes? Confirm that everyone agrees."
          : "Start recording system audio and microphone? Make sure everyone has agreed to be recorded.",
      )
    )
      return;
    starting.current = true;
    setBusy(true);
    setError("");
    try {
      await invoke<CaptureInfo>("start_capture", {
        liveAi,
        loopbackName: localStorage.getItem("system") || null,
        micName: localStorage.getItem("mic") || null,
      });
      setAccumulated(0);
      setLastResume(Date.now());
      setNow(Date.now());
      setState("capturing");
      if (liveAi) void emitTo("main", "live-started");
    } catch (e) {
      setError(String(e));
    } finally {
      starting.current = false;
      setBusy(false);
    }
  };
  const startRef = useRef(start);
  startRef.current = start;
  useEffect(() => {
    const events = [
      listen("request-record", () => void startRef.current()),
      listen<boolean>("account-changed", (e) => {
        setSignedIn(e.payload);
        setError("");
      }),
    ];
    return () => {
      for (const p of events) void p.then((fn) => fn());
    };
  }, []);

  const pause = async () => {
    setBusy(true);
    try {
      await invoke("pause_capture");
      setAccumulated((a) => a + (Date.now() - lastResume));
      setState("paused");
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  };
  const resume = async () => {
    setBusy(true);
    try {
      await invoke("resume_capture");
      setLastResume(Date.now());
      setNow(Date.now());
      setState("capturing");
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  };
  const stop = async () => {
    setBusy(true);
    setError("");
    try {
      const s = await invoke<{
        session_id: string;
        duration_ms: number;
        session_dir: string;
      }>("stop_capture");
      setUploadPercent(0);
      setState("uploading");
      await invoke("upload_session", { dir: s.session_dir });
      void emitTo("main", "library-changed");
      setAccumulated(0);
      setLastResume(0);
      setState("idle");
    } catch (e) {
      setError(String(e));
      setState("idle");
    } finally {
      setBusy(false);
    }
  };

  // Live upload progress from the Rust worker.
  useEffect(() => {
    if (state !== "uploading") return;
    let un: (() => void) | undefined;
    listen<UploadProgress>("upload-progress", (e) => {
      setUploadPercent(e.payload.percent);
    }).then((u) => (un = u));
    return () => un?.();
  }, [state]);

  const elapsedMs =
    state === "capturing"
      ? accumulated + Math.max(0, (now || Date.now()) - lastResume)
      : state === "paused"
        ? accumulated
        : 0;

  return {
    state,
    start,
    pause,
    resume,
    stop,
    elapsedMs,
    busy,
    error,
    uploadPercent,
    signedIn,
  };
}

function fmt(ms: number) {
  const s = Math.floor(ms / 1000);
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  const sec = s % 60;
  const p = (n: number) => String(n).padStart(2, "0");
  return [h, m, sec].map(p).join(":");
}

const iconPlay = (
  <svg
    width="20"
    height="20"
    viewBox="0 0 24 24"
    fill="none"
    stroke="currentColor"
    strokeWidth="1.8"
    strokeLinecap="round"
    strokeLinejoin="round"
    aria-hidden="true"
  >
    <path d="M7 4l13 8-13 8z" />
  </svg>
);
const iconPause = (
  <svg
    width="20"
    height="20"
    viewBox="0 0 24 24"
    fill="none"
    stroke="currentColor"
    strokeWidth="1.8"
    strokeLinecap="round"
    strokeLinejoin="round"
    aria-hidden="true"
  >
    <rect x="7" y="4" width="3.5" height="16" rx="1.2" />
    <rect x="13.5" y="4" width="3.5" height="16" rx="1.2" />
  </svg>
);
const iconStop = (
  <svg
    width="20"
    height="20"
    viewBox="0 0 24 24"
    fill="none"
    stroke="currentColor"
    strokeWidth="1.8"
    strokeLinecap="round"
    strokeLinejoin="round"
    aria-hidden="true"
  >
    <rect x="6" y="6" width="12" height="12" rx="2.5" />
  </svg>
);
const iconOpen = (
  <svg
    width="20"
    height="20"
    viewBox="0 0 24 24"
    fill="none"
    stroke="currentColor"
    strokeWidth="1.8"
    strokeLinecap="round"
    strokeLinejoin="round"
    aria-hidden="true"
  >
    <path d="M6 15l6-6 6 6" />
  </svg>
);

export default function ToggleBar() {
  const {
    state,
    start,
    pause,
    resume,
    stop,
    elapsedMs,
    busy,
    error,
    uploadPercent,
    signedIn,
  } = useSession();

  async function openMain() {
    // ponytail: route through the Rust command — Tauri ACL blocks the
    // frontend window.show/set_focus calls in core:window.
    await invoke("open_main_window");
  }

  return (
    <div className="bar-wrap">
      <div className={`bar ${state}${busy ? " busy" : ""}`}>
        <div className="cutefly" aria-hidden="true">
          <Owl />
        </div>
        <button className="brand" onClick={openMain}>
          Owlie.ai
        </button>
        {error ? (
          <span className="idle-hint err" title={error}>
            {error}
          </span>
        ) : state === "uploading" ? (
          <span className="timer">
            <i className="rec-dot" />
            Uploading {uploadPercent}%
          </span>
        ) : state !== "idle" ? (
          <span className="timer">
            <i className={`rec-dot${state === "paused" ? " paused" : ""}`} />
            {state === "paused" && "Paused "}
            {fmt(elapsedMs)}
          </span>
        ) : (
          <span
            className="idle-hint"
            title={signedIn ? "" : "Sign in (main window) to upload"}
          >
            {busy ? "Starting…" : signedIn ? "Ready" : "Sign in to upload"}
          </span>
        )}
        <div className="controls">
          {state === "idle" && (
            <button
              className="ctrl primary"
              onClick={start}
              disabled={busy}
              aria-label="Start recording"
              title="Start recording"
            >
              {iconPlay}
            </button>
          )}
          {state === "capturing" && (
            <button
              className="ctrl"
              onClick={pause}
              disabled={busy}
              aria-label="Pause recording"
              title="Pause"
            >
              {iconPause}
            </button>
          )}
          {state === "paused" && (
            <button
              className="ctrl primary"
              onClick={resume}
              disabled={busy}
              aria-label="Resume recording"
              title="Resume"
            >
              {iconPlay}
            </button>
          )}
          {state === "idle" && (
            <button
              className="ctrl"
              aria-label="Audio settings"
              title="Audio settings"
              onClick={async () => {
                await openMain();
                await emitTo("main", "audio-settings");
              }}
            >
              <Icon name="mic" />
            </button>
          )}
          {(state === "capturing" || state === "paused") && (
            <button
              className="ctrl stop"
              onClick={stop}
              disabled={busy}
              aria-label="Stop recording"
              title="Stop"
            >
              {iconStop}
            </button>
          )}
          <button
            className="ctrl"
            onClick={openMain}
            aria-label="Open Owlie.ai"
            title="Open main window"
          >
            {iconOpen}
          </button>
        </div>
      </div>
    </div>
  );
}
