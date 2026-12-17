import { useEffect, useRef, useState } from "react";
import { invoke } from "@tauri-apps/api/core";

type Caption = { ms: number; speaker: string; text: string };
type Update = {
  id: string;
  from: number;
  ready: boolean;
  failed: boolean;
  paused: boolean;
  system: boolean;
  notes: boolean;
  voices: boolean;
  dropped: number;
  rows: Caption[];
  highlights: { summary?: number[]; actions?: number[]; decisions?: number[] } | null;
  answer: number[] | null;
};

function quote(row: Caption) {
  return (
    <div className="live-quote">
      <time>{new Date(row.ms).toISOString().slice(11, 19)}</time>
      <strong>{row.speaker}</strong>
      <p>{row.text}</p>
    </div>
  );
}

export default function Live({ record }: { record: () => void }) {
  const [data, setData] = useState<Update | null>();
  const [question, setQuestion] = useState("");
  const [asked, setAsked] = useState("");
  const [error, setError] = useState("");
  const [enabled, setEnabled] = useState(localStorage.getItem("liveAI") === "on");
  const [recording, setRecording] = useState(false);
  const cursor = useRef({ sessionId: "", after: 0 });
  const generation = useRef(0);

  useEffect(() => {
    let active = true;
    let timer: number;
    async function poll() {
      const current = generation.current;
      try {
        const next = await invoke<Update | null>("live_update", cursor.current);
        if (!active || current !== generation.current) return;
        if ((next?.id || "") !== cursor.current.sessionId) {
          setAsked("");
          setQuestion("");
          setError("");
        }
        cursor.current = { sessionId: next?.id || "", after: next ? next.from + next.rows.length : 0 };
        setData(old => next && old?.id === next.id
          ? { ...next, rows: old.rows.concat(next.rows) }
          : next);
        if (!next) {
          const capture = await invoke("capture_status");
          if (active) setRecording(Boolean(capture));
        }
      } catch {
        if (active) {
          cursor.current = { sessionId: "", after: 0 };
          setData(undefined);
          setAsked("");
          setError("Live view unavailable. Check the floating recording bar.");
        }
      } finally {
        if (active) timer = window.setTimeout(poll, 1000);
      }
    }
    void poll();
    return () => { active = false; window.clearTimeout(timer); };
  }, []);

  async function ask() {
    const q = question.trim();
    if (!q || !data) return;
    const id = data.id;
    generation.current++;
    setError("");
    setAsked(q);
    setData({ ...data, answer: null });
    try {
      await invoke("live_update", { ...cursor.current, question: q });
      if (cursor.current.sessionId === id) setQuestion("");
    } catch {
      setAsked("");
      setError("Could not ask this question. Try again in a moment.");
    } finally {
      generation.current++;
    }
  }

  const refs = (ids?: number[] | null) => ids?.map(i =>
    data?.rows[i] && <div key={i}>{quote(data.rows[i])}</div>);
  const status = data?.failed ? "Live AI unavailable" : data?.paused ? "Paused" :
    data?.ready ? "Listening" : "Loading local models…";
  return (
    <div className="live-page">
      <header>
        <h1>Live AI</h1>
        <p>Private previews on this PC. The final transcript is processed separately after upload.</p>
      </header>
      {error && <p role="alert">{error}</p>}
      {data === undefined ? <p>Checking recording…</p> : !data ? (
        <section className="card pad">
          <h2>{recording ? "Recording without live AI" : "Follow the conversation"}</h2>
          <p>Get draft captions, speaker labels and highlights. Ask questions to find the exact words spoken. Live notes clear when you stop.</p>
          <label className="live-enable">
            <input type="checkbox" checked={enabled} onChange={e => {
              setEnabled(e.target.checked);
              localStorage.setItem("liveAI", e.target.checked ? "on" : "off");
            }} />
            Use local AI for future recordings
          </label>
          <p>Requires Docker Desktop and the local models. Confirm everyone agrees before recording.</p>
          {!recording && enabled && <button className="btn" onClick={record}>Start recording with live AI</button>}
        </section>
      ) : (
        <>
          <div className="between">
            <strong role="status">{status}</strong>
            <button className="btn pale" onClick={() => void invoke("open_toggle_bar")}>Recording controls</button>
          </div>
          {data.failed && <p role="alert">Recording continues. Check Docker Desktop and the local model setup before your next recording.</p>}
          {!data.system && <p role="alert">No system loopback detected. Only microphone captions are available.</p>}
          {data.ready && !data.voices && <p>Voice model unavailable. Remote speakers share a label.</p>}
          {data.dropped > 0 && <p role="status">Preview fell behind and missed {data.dropped} audio blocks. Local recording continues.</p>}
          <div className="live-grid">
            <section className="card pad">
              <h2>Draft captions</h2>
              <p>Latest first · Speaker labels may change</p>
              <div aria-live="polite" className="live-lines">
                {data.rows.length === 0 && <p>Captions appear after a few seconds of speech.</p>}
                {data.rows.map((row,i) => ({row,i})).sort((a,b) => b.row.ms-a.row.ms).slice(0,80)
                  .map(({row,i}) => <div key={i}>{quote(row)}</div>)}
              </div>
            </section>
            <section className="card pad">
              <h2>Ask this meeting</h2>
              <form onSubmit={e => { e.preventDefault(); void ask(); }}>
                <input aria-label="Question about this meeting" placeholder="When is the launch?" maxLength={300}
                  value={question} onChange={e => setQuestion(e.target.value)} />
                <button className="btn" disabled={!question.trim() || !data.notes || !data.rows.length || data.failed ||
                  Boolean(asked && !data.answer)}>Ask</button>
              </form>
              {data.ready && !data.notes && <p>Local notes model unavailable.</p>}
              {asked && <div aria-live="polite">
                <strong>{asked}</strong>
                {data.failed ? <p>Assistant unavailable.</p> : !data.answer ? <p>Looking for evidence…</p> :
                  !data.answer.length ? <p>No close match in this meeting yet.</p> : <><p>Closest transcript excerpts</p>{refs(data.answer)}</>}
              </div>}
              <h2>Running summary</h2>
              {refs(data.highlights?.summary) || <p>Key excerpts from recent speech will appear here.</p>}
              <h2>Possible decisions</h2>
              {data.highlights?.decisions?.length ? refs(data.highlights.decisions) : <p>None detected yet.</p>}
              <h2>Possible actions</h2>
              {data.highlights?.actions?.length ? refs(data.highlights.actions) : <p>None detected yet.</p>}
            </section>
          </div>
        </>
      )}
    </div>
  );
}
