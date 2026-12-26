import { useEffect, useRef, useState } from "react";
import * as api from "../api";
import { CardReview } from "../components/CardReview";
import { Editor } from "../components/Editor";
import { Mirror } from "../components/Mirror";
import { PromiseGraph } from "../components/PromiseGraph";
import { DemoBanner, Footer, Nav } from "../components/Nav";
import { DEMO_KEY, isDemo, spotlight } from "../lib/demo";
import { storeKey, useFlash, useSession } from "../lib/session";
import { StoryInput } from "../components/StoryInput";
import { uid } from "../format";
import { Link } from "../lib/router";
import { FaChevronRight, FaInfoCircle, FaPlay, FaPlus, FaProjectDiagram, FaShieldAlt } from "react-icons/fa";
import { HeaderShield } from "../components/Art";
import { track } from "../lib/metrics";
import {
  ANCHOR_KINDS, KIND_LABEL, THREAD_KINDS, isAnchorKind,
  type Anchor, type AnchorKind, type Assumptions, type Capabilities, type Graph, type MirrorResult, type ProposedCard, type Thread, type ThreadKind,
} from "../types";

const EMPTY: Graph = { owner: "You", threads: [], anchors: [] };
const DEFAULT_ASSUMPTIONS: Assumptions = { inflation_pct: 6, return_pct: 7 };

interface Saved { graph: Graph; assumptions: Assumptions }

export function load(key: string): Saved {
  try {
    const raw = localStorage.getItem(key);
    if (raw) return JSON.parse(raw) as Saved;
  } catch { /* corrupted or blocked storage: start fresh */ }
  return { graph: EMPTY, assumptions: DEFAULT_ASSUMPTIONS };
}

function blankThread(kind: ThreadKind, label?: string): Thread {
  return { id: uid(kind), kind, label: label ?? KIND_LABEL[kind], who: null, amount: 0, period: kind === "support" ? "month" : "year", years: 0, outstanding: 0, co_borrower: null };
}

function blankAnchor(kind: AnchorKind, label?: string): Anchor {
  return { id: uid(kind), kind, label: label ?? KIND_LABEL[kind], amount: 0, linked_thread_id: null, ends_on_job_change: kind === "group_cover" };
}

function cardToGraph(g: Graph, c: ProposedCard, linkTo: string | null): Graph {
  if (isAnchorKind(c.kind)) {
    const a = { ...blankAnchor(c.kind, c.label), amount: c.amount ?? 0, linked_thread_id: c.kind === "credit_life" ? linkTo : null };
    return { ...g, anchors: [...g.anchors, a] };
  }
  const t: Thread = {
    ...blankThread(c.kind, c.label),
    who: c.who ?? null,
    amount: c.amount ?? 0,
    period: c.period ?? "year",
    years: c.years ?? 0,
    outstanding: c.outstanding ?? 0,
    co_borrower: c.co_borrower ?? null,
    source: c.source_span?.trim().slice(0, 600) || null,
  };
  return { ...g, threads: [...g.threads, t] };
}

export function Tool() {
  const { session } = useSession();
  // demo mode keeps its own copy, so exploring the sample never overwrites anyone's real graph
  const demo = useRef(isDemo()).current;
  const key = demo ? DEMO_KEY : storeKey(session?.signed_in ? session.user_id : undefined);
  const [initialStory, setInitialStory] = useState("");
  const initial = useRef(load(key)).current;
  const [graph, setGraph] = useState<Graph>(initial.graph);
  const [assumptions, setAssumptions] = useState<Assumptions>(initial.assumptions);
  const [jobSwitch, setJobSwitch] = useState(false);
  const [result, setResult] = useState<MirrorResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [cards, setCards] = useState<ProposedCard[]>([]);
  const [busy, setBusy] = useState(false);
  const [selected, setSelected] = useState<string | null>(null);
  const [caps, setCaps] = useState<Capabilities | null>(null);
  const [readerNote, setReaderNote] = useState<string | null>(null);
  const seq = useRef(0);
  const flash = useFlash();

  useEffect(() => {
    localStorage.setItem(key, JSON.stringify({ graph, assumptions }));
    const mine = ++seq.current;
    const timer = setTimeout(() => {
      api.mirror(graph, assumptions, jobSwitch)
        .then((r) => { if (mine === seq.current) { setResult(r); setError(null); if (r.status !== "empty") track("mirror_viewed", true); } })
        .catch((e: Error) => { if (mine === seq.current) setError(e.message); });
    }, 150);
    return () => clearTimeout(timer);
  }, [graph, assumptions, jobSwitch, key]);

  useEffect(() => { api.capabilities().then(setCaps).catch(() => setCaps(null)); }, []);

  // ?demo loads the sample persona; ?demo&switch also opens the job-switch scenario
  useEffect(() => {
    const q = new URLSearchParams(window.location.search);
    if (!q.has("demo")) return;
    if (q.has("switch")) setJobSwitch(true);
    const ready = q.has("cards") ? readSample() : sample();
    void ready.then(() => window.setTimeout(() => spotlight(q.get("focus")), 700));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const read = async (story: string, useAi: boolean) => {
    setBusy(true);
    try {
      const r = await api.extract(story, useAi);
      setCards(r.cards);
      if (r.cards.length) track("story_read");
      setReaderNote(r.fallback_reason ?? (r.extractor.startsWith("claude")
        ? "Read with AI. Amounts were checked against your exact words; anything not found is left for you to fill in."
        : null));
      if (!r.cards.length) setError("I couldn't find a promise in that. Try naming who relies on you and an amount.");
    } catch (e) { setError((e as Error).message); }
    finally { setBusy(false); }
  };

  // demo step: the sample story typed in and read, with its cards waiting to be confirmed
  const readSample = async () => {
    setBusy(true);
    try {
      const s = await api.getSample();
      setGraph({ ...EMPTY, owner: s.graph.owner });
      setInitialStory(s.story);
      const r = await api.extract(s.story);
      setCards(r.cards);
    } catch (e) { setError((e as Error).message); }
    finally { setBusy(false); }
  };

  const sample = async () => {
    setBusy(true);
    try {
      const s = await api.getSample();
      setGraph(s.graph);
      setAssumptions(DEFAULT_ASSUMPTIONS);
      setCards([]);
      setSelected(null);
    } catch (e) { setError((e as Error).message); }
    finally { setBusy(false); }
  };

  const confirm = (i: number) => (c: ProposedCard, link: string | null) => {
    setGraph((g) => cardToGraph(g, c, link));
    track("cards_confirmed", true);
    setCards((cs) => cs.filter((_, j) => j !== i));
  };

  const add = (kind: ThreadKind | AnchorKind) => {
    if (isAnchorKind(kind)) {
      const a = blankAnchor(kind);
      setGraph((g) => ({ ...g, anchors: [...g.anchors, a] }));
      setSelected(a.id);
    } else {
      const t = blankThread(kind);
      setGraph((g) => ({ ...g, threads: [...g.threads, t] }));
      setSelected(t.id);
    }
  };

  const reset = () => {
    if (!confirmReset()) return;
    setGraph(EMPTY); setAssumptions(DEFAULT_ASSUMPTIONS); setCards([]); setSelected(null); setJobSwitch(false);
  };

  return (
    <div className="page inner app">
      <Nav />
      <div className="toolbar tool-hero">
        <div className="tool-hero-copy">
          <span className="status-pill">
            <span>Phase 3 prototype</span>
            <span className="dot" aria-hidden />
            <span className="gold-text">{demo ? "Demo (sample only)" : session?.signed_in ? "Signed in (this browser only)" : "Guest mode (local only)"}</span>
          </span>
          <h1>Your Promise Graph</h1>
          <p>Tell us about the people who rely on you, in your own words.</p>
        </div>
        <HeaderShield />
        <div className="row tool-actions">
          <label className="owner-input">Name on graph
            <input value={graph.owner} maxLength={60} onChange={(e) => setGraph({ ...graph, owner: e.target.value || "You" })} />
          </label>
          <button className="btn-ghost sm" onClick={reset}>Start over</button>
          {graph.threads.some((t) => t.kind !== "dream") && (
            <>
              <Link to={demo ? "/stories?demo" : "/stories"} className="btn-gold sm"><FaPlay aria-hidden /> Promise Stories</Link>
              <Link to={demo ? "/bridge?demo" : "/bridge"} className="btn-ghost sm"><FaShieldAlt aria-hidden /> Protection Bridge</Link>
            </>
          )}
        </div>
      </div>
      <DemoBanner />
      {flash && <p className="alert ok tool-flash">{flash}</p>}

      <main className="layout" id="main">
        <div className="col">
          <StoryInput busy={busy} caps={caps} initialStory={initialStory} readerNote={readerNote} onRead={read} onSample={sample} />
          <CardReview
            cards={cards}
            loans={graph.threads.filter((t) => t.kind === "liability")}
            onConfirm={(i, c, link) => confirm(i)(c, link)}
            onSkip={(i) => setCards((cs) => cs.filter((_, j) => j !== i))}
          />
          <section className="panel" id="graph">
            <div className="row between">
              <h2 className="h-icon"><FaProjectDiagram aria-hidden /> Promise Graph</h2>
              <AddMenu onAdd={add} />
            </div>
            <PromiseGraph graph={graph} result={result} selected={selected} onSelect={setSelected} />
            <p className="tiny muted pg-foot">Tap a card to edit, add or remove a commitment. The gold part of a thread is what's already held.</p>
          </section>
          {selected && <Editor graph={graph} id={selected} onChange={setGraph} onClose={() => setSelected(null)} />}
        </div>
        <div className="col">
          <Mirror result={result} error={error} assumptions={assumptions} jobSwitch={jobSwitch}
            onAssumptions={setAssumptions} onJobSwitch={setJobSwitch} />
          <details className="panel soft fold">
            <summary><FaInfoCircle aria-hidden className="fold-i" /> <span>What this is, and isn't</span> <FaChevronRight aria-hidden className="fold-chev" /></summary>
            <ul className="small">
              <li>It maps what others rely on you for. It is not a sales quote. No product is shown on this screen.</li>
              <li>Your graph is stored only in this browser. The calculator receives it to compute the Mirror and keeps nothing.</li>
              <li>Life cover only. Health and general insurance are out of scope.</li>
              <li>{session?.signed_in ? "Saved only in this browser, under your account." : "Guest mode: saved only in this browser. Nothing is sent to an account."}</li>
            </ul>
          </details>
        </div>
      </main>
      <Footer />
    </div>
  );
}

function confirmReset(): boolean {
  return window.confirm("Clear your graph from this browser?");
}

function AddMenu({ onAdd }: { onAdd: (k: ThreadKind | AnchorKind) => void }) {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const close = (e: MouseEvent | KeyboardEvent) => {
      if (e instanceof KeyboardEvent ? e.key === "Escape" : !ref.current?.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("mousedown", close);
    document.addEventListener("keydown", close);
    return () => { document.removeEventListener("mousedown", close); document.removeEventListener("keydown", close); };
  }, [open]);
  const pick = (k: ThreadKind | AnchorKind) => { onAdd(k); setOpen(false); };
  return (
    <div className="add-menu" ref={ref}>
      <button type="button" className="btn-gold sm" aria-expanded={open} aria-haspopup="menu" onClick={() => setOpen((o) => !o)}>
        <FaPlus aria-hidden /> Add promise
      </button>
      {open && (
        <div className="add-pop" role="menu">
          <span className="add-h">A promise</span>
          {THREAD_KINDS.map((k) => <button key={k} role="menuitem" type="button" onClick={() => pick(k)}>{KIND_LABEL[k]}</button>)}
          <span className="add-h">Something that holds</span>
          {ANCHOR_KINDS.map((k) => <button key={k} role="menuitem" type="button" onClick={() => pick(k)}>{KIND_LABEL[k]}</button>)}
        </div>
      )}
    </div>
  );
}
