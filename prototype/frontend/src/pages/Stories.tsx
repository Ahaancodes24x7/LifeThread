import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { FaHeart, FaMicrophone, FaPause, FaPlay, FaStop, FaTimes, FaTrash } from "react-icons/fa";
import * as api from "../api";
import { DemoBanner, Footer, Nav } from "../components/Nav";
import { DEMO_KEY, isDemo } from "../lib/demo";
import { useRecorder } from "../lib/recorder";
import { track } from "../lib/metrics";
import { Link } from "../lib/router";
import { storeKey, useSession } from "../lib/session";
import { deleteNote, listNotes, saveNote, type VoiceNote } from "../lib/voiceNotes";
import { uid } from "../format";
import type { Capabilities, StoriesOut, Story, StoryFact, StoryScene } from "../types";
import { load } from "./Tool";

const AUTO_MS = 9000; // today / replay scenes advance on their own unless paused
type Step = { kind: "scene"; scene: StoryScene } | { kind: "gate" };

function steps(story: Story, skipCuts: boolean): Step[] {
  const out: Step[] = [];
  for (const sc of story.scenes) {
    if (sc.kind === "cut") { if (!skipCuts) out.push({ kind: "gate" }, { kind: "scene", scene: sc }); }
    else out.push({ kind: "scene", scene: sc });
  }
  return out;
}

export function Stories() {
  const { session } = useSession();
  const demo = useMemo(() => isDemo(), []);
  const key = demo ? DEMO_KEY : storeKey(session?.signed_in ? session.user_id : undefined);
  const saved = useMemo(() => load(key), [key]);
  const [caps, setCaps] = useState<Capabilities | null>(null);
  const [narrateAi, setNarrateAi] = useState(false);
  const [data, setData] = useState<StoriesOut | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [playing, setPlaying] = useState<number | null>(null);
  const [notes, setNotes] = useState<VoiceNote[]>([]);
  const [recordFor, setRecordFor] = useState<Story | null>(null);

  const refreshNotes = useCallback(() => { void listNotes(key).then(setNotes); }, [key]);
  useEffect(refreshNotes, [refreshNotes]);
  useEffect(() => { api.capabilities().then(setCaps).catch(() => setCaps(null)); }, []);
  useEffect(() => {
    let live = true;
    setData(null); setError(null);
    // demo mode always tells the sample persona's stories, whatever is saved in this browser
    const source = demo ? api.getSample().then((s) => ({ graph: s.graph, assumptions: saved.assumptions })) : Promise.resolve(saved);
    source.then((g) => api.stories(g.graph, g.assumptions, narrateAi))
      .then((r) => {
        if (!live) return;
        setData(r);
        const play = new URLSearchParams(window.location.search).get("play");
        if (play !== null && r.stories[Number(play)]) setPlaying(Number(play));
      })
      .catch((e: Error) => { if (live) setError(e.message); });
    return () => { live = false; };
  }, [saved, narrateAi, demo]);

  const empty = data && !data.stories.length;

  return (
    <div className="page inner stories-page">
      <Nav />
      <div className="toolbar">
        <div>
          <h1>Promise Stories <span className="phase">Phase 3 prototype</span></h1>
          <p>Short stories made from your own Promise Graph. Every number is a fact you can tap to see where it came from.</p>
        </div>
        <Link to={demo ? "/app?demo" : "/app"} className="btn-ghost sm">Back to my graph</Link>
      </div>

      <DemoBanner />
      <main className="stories-main" id="main">
        {error && <p className="alert error">{error}</p>}
        {!data && !error && <p className="muted" aria-busy="true">Putting your stories together…</p>}
        {empty && (
          <section className="panel">
            <h2>No stories yet</h2>
            <p>Stories are made from the promises in your graph. Add who relies on you first, or load the sample.</p>
            <Link to="/app" className="btn-gold">Open my graph</Link>
          </section>
        )}
        {data && !!data.stories.length && (
          <>
            <section className="story-list" aria-label="Your stories">
              {data.stories.map((s, i) => {
                const mine = notes.filter((n) => n.thread_id === s.thread_id);
                return (
                  <article key={s.thread_id} className="story-card">
                    <div>
                      <span className={`pill ${s.held ? "held" : "open"}`}>{s.held ? "Held" : "Not fully held"}</span>
                      <h3>{s.thread_label}</h3>
                      <p className="small muted">For {s.who}. Four short scenes, about a minute.</p>
                    </div>
                    <div className="row">
                      <button className="btn-gold sm" onClick={() => { setPlaying(i); track("story_played"); }}><FaPlay aria-hidden /> Play</button>
                      <button className="btn-ghost sm" onClick={() => setRecordFor(s)}>
                        <FaMicrophone aria-hidden /> {mine.length ? `Voice notes (${mine.length})` : "Add a family voice note"}
                      </button>
                    </div>
                    {mine.length > 0 && (
                      <ul className="note-list">
                        {mine.map((n) => (
                          <li key={n.id}>
                            <NotePlayer note={n} />
                            <button className="icon-btn" aria-label={`Delete note from ${n.contributor}`}
                              onClick={async () => { await deleteNote(n.id); refreshNotes(); }}><FaTrash /></button>
                          </li>
                        ))}
                      </ul>
                    )}
                  </article>
                );
              })}
            </section>

            <aside className="panel soft stories-aside">
              <h3>How these are made</h3>
              <ul className="small">
                <li>Built from your graph by fixed templates ({data.narrator}). Numbers come from your words, what you entered, or the Continuity Mirror engine {data.engine_version}.</li>
                <li>The continuity check is optional each time, and is always followed by the same day with the thread held.</li>
                <li>Nothing here is stored on our server. Voice notes stay in this browser only.</li>
              </ul>
              {caps?.llm && (
                <label className="ai-opt">
                  <input type="checkbox" checked={narrateAi} onChange={(e) => setNarrateAi(e.target.checked)} />
                  <span><b>Polish the wording with AI.</b> Sends scene wording and names to Anthropic, our AI processor, for
                    this request. Amounts are never sent; they stay as placeholders, and any AI line that adds a number is thrown away.</span>
                </label>
              )}
              {data.fallback_reason && <p className="tiny muted">{data.fallback_reason}</p>}
            </aside>
          </>
        )}
      </main>

      {playing !== null && data && (
        <Player story={data.stories[playing]} notes={notes.filter((n) => n.thread_id === data.stories[playing].thread_id)}
          onClose={() => setPlaying(null)} />
      )}
      {recordFor && (
        <RecordNote story={recordFor} ownerKey={key} onClose={() => setRecordFor(null)}
          onSaved={() => { refreshNotes(); setRecordFor(null); }} />
      )}
      <Footer />
    </div>
  );
}

// ---------------------------------------------------------------- player

function Player({ story, notes, onClose }: { story: Story; notes: VoiceNote[]; onClose: () => void }) {
  const [skipCuts, setSkipCuts] = useState(false);
  const list = useMemo(() => steps(story, skipCuts), [story, skipCuts]);
  const [i, setI] = useState(0);
  const [paused, setPaused] = useState(false);
  const [fact, setFact] = useState<StoryFact | null>(null);
  const [heavy, setHeavy] = useState(false);
  const [progress, setProgress] = useState(0);
  const dialog = useRef<HTMLDivElement>(null);
  const prog = useRef({ i: -1, p: 0 }); // progress of the current scene, kept across pauses
  const step = list[Math.min(i, list.length - 1)];
  const scene = step.kind === "scene" ? step.scene : null;
  const auto = !!scene && (scene.kind === "today" || scene.kind === "replay");
  const halted = paused || !!fact || heavy;
  const replayIndex = list.findIndex((s) => s.kind === "scene" && s.scene.kind === "replay");

  useEffect(() => { dialog.current?.focus(); }, []);
  useEffect(() => { setProgress(0); }, [i]);
  useEffect(() => {
    if (prog.current.i !== i) prog.current = { i, p: 0 };
    if (!auto || halted) return;
    const t0 = Date.now() - prog.current.p * AUTO_MS;
    const id = window.setInterval(() => {
      const p = (Date.now() - t0) / AUTO_MS;
      prog.current.p = Math.min(p, 1);
      if (p >= 1) { window.clearInterval(id); setI((x) => Math.min(x + 1, list.length - 1)); }
      else setProgress(p);
    }, 100);
    return () => window.clearInterval(id);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [i, auto, halted, list.length]);
  useEffect(() => {
    const vis = () => { if (document.hidden) setPaused(true); };
    document.addEventListener("visibilitychange", vis);
    return () => document.removeEventListener("visibilitychange", vis);
  }, []);

  const next = () => setI((x) => Math.min(x + 1, list.length - 1));
  const back = () => setI((x) => Math.max(x - 1, 0));
  // leaving during the cut never ends on it: jump to the thread held first
  const exit = () => {
    if (scene?.kind === "cut" || step.kind === "gate") { setI(replayIndex); setPaused(false); return; }
    onClose();
  };

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (fact || heavy) { if (e.key === "Escape") { setFact(null); setHeavy(false); } return; }
      if (e.key === "ArrowRight") next();
      else if (e.key === "ArrowLeft") back();
      else if (e.key === " ") { e.preventDefault(); setPaused((p) => !p); }
      else if (e.key === "Escape") exit();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  const tap = (e: React.MouseEvent<HTMLDivElement>) => {
    if ((e.target as HTMLElement).closest("button, a, audio, .sheet")) return;
    if (step.kind === "gate" || fact || heavy) return;
    const r = e.currentTarget.getBoundingClientRect();
    if (e.clientX - r.left < r.width / 3) back(); else next();
  };

  const bars = list.filter((s) => s.kind === "scene");
  const sceneNo = list.slice(0, i + 1).filter((s) => s.kind === "scene").length - (step.kind === "gate" ? 0 : 1);

  return (
    <div className="player-backdrop" role="dialog" aria-modal="true" aria-label={`Promise Story: ${story.thread_label}`}>
      <div className={`player ${scene?.kind ?? "gate"}`} ref={dialog} tabIndex={-1} onClick={tap}>
        <div className="s-bars" aria-hidden>
          {bars.map((_, k) => (
            <span key={k}><i style={{ width: `${k < sceneNo ? 100 : k === sceneNo ? (auto ? progress * 100 : step.kind === "gate" ? 0 : 100) : 0}%` }} /></span>
          ))}
        </div>
        <div className="player-top">
          <span className="tiny">{story.thread_label}</span>
          <div className="row">
            <button className="icon-btn light" onClick={() => setPaused((p) => !p)} aria-label={paused ? "Play" : "Pause"}>
              {paused ? <FaPlay /> : <FaPause />}
            </button>
            <button className="icon-btn light" onClick={exit} aria-label={scene?.kind === "cut" || step.kind === "gate" ? "Leave the check" : "Close story"}><FaTimes /></button>
          </div>
        </div>

        <div className="player-body" aria-live="polite">
          {step.kind === "gate" ? (
            <div className="gate">
              <h2>See the continuity check?</h2>
              <p>The next scene is a plain ledger: what this promise needs if {nameOf(story)}'s income stopped today, what is
                already held, and what isn't. It's followed by the same day with the thread held.</p>
              <div className="col-btns">
                <button className="btn-gold" onClick={next}>Show me the numbers</button>
                <button className="btn-outline" onClick={() => setI(replayIndex)}>Skip to the thread held</button>
              </div>
            </div>
          ) : scene && (
            <>
              <h2>{scene.title}</h2>
              <p className="scene-text"><Rich text={scene.text} story={story} onFact={setFact} /></p>
              {scene.rows.length > 0 && (
                <dl className="ledger">
                  {scene.rows.map((r) => (
                    <div key={r.fact}><dt>{r.label}</dt><dd><FactChip f={story.facts[r.fact]} onFact={setFact} /></dd></div>
                  ))}
                </dl>
              )}
              {scene.steps.length > 0 && <ol className="next-steps">{scene.steps.map((s) => <li key={s}>{s}</li>)}</ol>}
              {(scene.kind === "today" || scene.kind === "replay") && notes.length > 0 && (
                <div className="scene-notes">{notes.map((n) => <NotePlayer key={n.id} note={n} onPlay={() => setPaused(true)} />)}</div>
              )}
              {scene.kind === "close" && <button className="btn-gold" onClick={onClose}>Done</button>}
            </>
          )}
        </div>

        <div className="player-foot">
          <button className="heavy" onClick={() => { setHeavy(true); setPaused(true); track("story_heavy"); }}><FaHeart aria-hidden /> This feels heavy</button>
          <span className="tiny">Tap right for next, left for back</span>
        </div>

        {fact && (
          <div className="sheet" role="dialog" aria-label="Where this number comes from">
            <b>{fact.display}</b>
            {fact.source === "said" && <p>From your own words:<br /><q>{fact.quote}</q></p>}
            {fact.source === "entered" && <p>You entered this in your Promise Graph.</p>}
            {fact.source === "engine" && <p>Calculated, not said.</p>}
            <p className="tiny">{fact.note}</p>
            <button className="btn-outline sm" onClick={() => setFact(null)}>Close</button>
          </div>
        )}
        {heavy && (
          <div className="sheet heavy-sheet" role="dialog" aria-label="Take a moment">
            <b>It's okay to stop here.</b>
            <p>These stories are about plans, not about anything that has happened. You can come back any time, or never.</p>
            <p className="small">If something is weighing on you and you'd like to talk to someone, <b>Tele-MANAS</b> is free,
              confidential and open 24×7: call <a href="tel:14416">14416</a> or <a href="tel:18008914416">1-800-891-4416</a>.</p>
            <div className="col-btns">
              <button className="btn-outline sm" onClick={() => { setSkipCuts(true); setHeavy(false); setPaused(false); setI((x) => (x === 0 ? 0 : 1)); }}>
                Continue without the numbers</button>
              <button className="btn-gold sm" onClick={onClose}>Close stories</button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

function nameOf(story: Story): string {
  const f = story.scenes[1]?.text.match(/^If (.+?)'s income/);
  return f ? f[1] : "your";
}

function Rich({ text, story, onFact }: { text: string; story: Story; onFact: (f: StoryFact) => void }) {
  const parts = text.split(/\{(f\d{1,2})\}/);
  return <>{parts.map((p, k) => (k % 2 ? <FactChip key={k} f={story.facts[p]} onFact={onFact} /> : <span key={k}>{p}</span>))}</>;
}

function FactChip({ f, onFact }: { f?: StoryFact; onFact: (f: StoryFact) => void }) {
  if (!f) return null;
  return (
    <button className={`fact ${f.source}`} onClick={() => onFact(f)}
      aria-label={`${f.display}. ${f.source === "said" ? "From your words" : f.source === "entered" ? "You entered this" : "Calculated"}. Tap for details.`}>
      {f.display}
    </button>
  );
}

// ---------------------------------------------------------------- voice notes

function NotePlayer({ note, onPlay }: { note: VoiceNote; onPlay?: () => void }) {
  const url = useMemo(() => URL.createObjectURL(note.audio), [note]);
  useEffect(() => () => URL.revokeObjectURL(url), [url]);
  return (
    <div className="note">
      <span className="tiny">A note from <b>{note.contributor}</b> ({note.relationship})</span>
      <audio controls src={url} preload="metadata" onPlay={onPlay} />
    </div>
  );
}

function RecordNote({ story, ownerKey, onClose, onSaved }:
  { story: Story; ownerKey: string; onClose: () => void; onSaved: () => void }) {
  const [name, setName] = useState("");
  const [rel, setRel] = useState("");
  const [c1, setC1] = useState(false);
  const [c2, setC2] = useState(false);
  const [c3, setC3] = useState(false);
  const [clip, setClip] = useState<{ blob: Blob; seconds: number; url: string } | null>(null);
  const [msg, setMsg] = useState<string | null>(null);
  const rec = useRecorder(60);
  const ready = name.trim().length > 0 && rel.trim().length > 0 && c1 && c2 && c3;
  useEffect(() => () => { if (clip) URL.revokeObjectURL(clip.url); }, [clip]);

  const record = async () => {
    setMsg(null);
    const ok = await rec.start((blob, seconds) => {
      if (blob) setClip({ blob, seconds, url: URL.createObjectURL(blob) });
      else setMsg("Nothing was recorded. Try again?");
    });
    if (!ok) setMsg(rec.state === "unsupported" ? "This browser can't record audio." : "Microphone access was blocked.");
  };

  const save = async () => {
    if (!clip) return;
    await saveNote({
      id: uid("note"), owner_key: ownerKey, thread_id: story.thread_id,
      contributor: name.trim().slice(0, 40), relationship: rel.trim().slice(0, 40),
      consent: { own_voice: c1, device_only: c2, can_delete: c3, at: new Date().toISOString() },
      created_at: new Date().toISOString(), seconds: clip.seconds, audio: clip.blob,
    });
    onSaved();
  };

  return (
    <div className="player-backdrop" role="dialog" aria-modal="true" aria-label="Record a family voice note">
      <div className="panel record-card">
        <div className="row between">
          <h2>A voice note for "{story.thread_label}"</h2>
          <button className="icon-btn" onClick={() => { rec.stop(); onClose(); }} aria-label="Close"><FaTimes /></button>
        </div>
        <p className="small">Hand the phone to the person this promise is for. They record a short note in their own
          voice. It plays inside this story, on this device only.</p>
        <p className="small"><b>For the person speaking</b>, please read and tick each one yourself:</p>
        <div className="form-grid">
          <label>Your name<input value={name} maxLength={40} onChange={(e) => setName(e.target.value)} /></label>
          <label>Relationship<input value={rel} maxLength={40} placeholder="e.g. Mother, brother" onChange={(e) => setRel(e.target.value)} /></label>
        </div>
        <label className="check"><input type="checkbox" checked={c1} onChange={(e) => setC1(e.target.checked)} />
          <span>This is my own voice, and I'm choosing to record it.</span></label>
        <label className="check"><input type="checkbox" checked={c2} onChange={(e) => setC2(e.target.checked)} />
          <span>I understand it is saved only in this browser on this device, and is not uploaded to LifeThread or anyone else.</span></label>
        <label className="check"><input type="checkbox" checked={c3} onChange={(e) => setC3(e.target.checked)} />
          <span>I can ask for it to be deleted at any time, and it can be deleted from this story or the privacy page.</span></label>

        <div className="row rec-row">
          {rec.state === "recording" ? (
            <button className="mic on" onClick={rec.stop}><FaStop aria-hidden /> Stop ({rec.seconds}s of 60s)</button>
          ) : (
            <button className="mic" onClick={record} disabled={!ready}><FaMicrophone aria-hidden /> {clip ? "Record again" : "Record"}</button>
          )}
          {clip && rec.state !== "recording" && <audio controls src={clip.url} />}
        </div>
        {msg && <p className="alert error small">{msg}</p>}
        <div className="row">
          <button className="btn-gold" disabled={!clip || !ready || rec.state === "recording"} onClick={save}>Save on this device</button>
          <button className="ghost" onClick={() => { rec.stop(); onClose(); }}>Cancel</button>
        </div>
        <p className="tiny muted">Inviting family to record from their own phone comes in Phase 3, with its own consent flow.</p>
      </div>
    </div>
  );
}
