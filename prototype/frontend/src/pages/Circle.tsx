import { useCallback, useEffect, useMemo, useState } from "react";
import { FaCheck, FaCopy, FaUserFriends } from "react-icons/fa";
import * as api from "../api";
import { DemoBanner, Footer, Nav } from "../components/Nav";
import { isDemo } from "../lib/demo";
import { del, post, put } from "../lib/http";
import { useT } from "../lib/i18n";
import { track } from "../lib/metrics";
import { Link } from "../lib/router";
import { useSession } from "../lib/session";
import type { Circle, CircleView } from "../types";

const DAY = 86400;
const now = () => Math.floor(Date.now() / 1000);
const date = (t: number) => new Date(t * 1000).toLocaleDateString("en-IN", { day: "numeric", month: "short" });

/** Illustrative only, shown at /circle?demo. Nothing here exists on the server. */
function demoView(): CircleView {
  const t = now();
  return {
    circles: [{
      id: "demo", name: "Hostel B friends", role: "owner", created_at: t - 20 * DAY, invite_active: false,
      members: [
        { id: "m1", name: "Ritika", role: "owner", me: true, joined_at: t - 20 * DAY },
        { id: "m2", name: "Aman", role: "member", me: false, joined_at: t - 19 * DAY },
        { id: "m3", name: "Neha", role: "member", me: false, joined_at: t - 18 * DAY },
        { id: "m4", name: "Kabir", role: "member", me: false, joined_at: t - 12 * DAY },
      ],
      pacts: [
        { id: "p1", kind: "map_promises", title: "We each map our promises this month",
          detail: "Write down who relies on you. Only you see your map.", ends_at: t + 12 * DAY, active: true,
          mine: { done: true, shared: true, at: t - 3 * DAY }, shared_by: ["Neha"] },
        { id: "p2", kind: "check_work_cover", title: "We each find out what our work cover is",
          detail: "Ask HR or check your offer letter, and whether it ends when you leave.", ends_at: t + 25 * DAY, active: true,
          mine: null, shared_by: [] },
      ],
      inbox: [{ id: "n1", from: "Aman", text: "If you have questions about how I did it, just ask.", at: t - DAY, seen: false }],
    }],
    nudges_off: false,
    pact_options: [
      { kind: "map_promises", title: "We each map our promises this month", detail: "", days: 30 },
      { kind: "check_work_cover", title: "We each find out what our work cover is", detail: "", days: 30 },
      { kind: "family_talk", title: "We each have one conversation at home", detail: "", days: 30 },
      { kind: "revisit_after_change", title: "We revisit our maps after a big change", detail: "", days: 90 },
    ],
    nudge_options: [
      { kind: "hello", text: "Thinking of you. No rush on anything." },
      { kind: "did_mine", text: "I did mine. Happy to sit with you on it, if you'd like." },
      { kind: "ask_me", text: "If you have questions about how I did it, just ask." },
    ],
    limits: { members: 8, circles: 5 },
  };
}

export function CirclePage() {
  const { session } = useSession();
  const t = useT();
  const demo = useMemo(() => isDemo(), []);
  const signedIn = !!session?.signed_in;
  const [view, setView] = useState<CircleView | null>(demo ? demoView() : null);
  const [error, setError] = useState<string | null>(null);
  const [note, setNote] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    if (demo || !signedIn) return;
    try { setView(await api.circles()); setError(null); } catch (e) { setError((e as Error).message); }
  }, [demo, signedIn]);
  useEffect(() => { void refresh(); }, [refresh]);

  /** every change goes through here: demo mode explains instead of sending */
  const act = async (fn: () => Promise<unknown>, ok?: string) => {
    if (demo) { setNote("This is the demo circle, so nothing was sent. Sign in to start a real one."); return; }
    try { await fn(); await refresh(); setNote(ok ?? null); setError(null); }
    catch (e) { setError((e as Error).message); setNote(null); }
  };

  return (
    <div className="page inner circle-page">
      <Nav />
      <div className="toolbar">
        <div>
          <h1>{t("circle.title")} <span className="phase">{t("phase3")}</span></h1>
          <p>{t("circle.sub")}</p>
        </div>
        {!demo && <Link to="/circle?demo" className="btn-ghost sm">See a demo circle</Link>}
      </div>
      <DemoBanner />

      <main className="circle-main" id="main">
        <div className="circle-col">
          {error && <p className="alert error">{error}</p>}
          {note && <p className="alert ok" role="status">{note}</p>}

          {!signedIn && !demo && (
            <section className="panel">
              <h2><FaUserFriends aria-hidden /> {t("circle.signin")}</h2>
              <p>A circle needs an account so only the people you invite can see it. Signing up asks for a name and a verified email or mobile, nothing else.</p>
              <div className="row">
                <Link to="/auth?tab=signup" className="btn-gold">Sign up</Link>
                <Link to="/auth" className="btn-ghost-dark">Log in</Link>
                <Link to="/circle?demo" className="btn-plain">See a demo circle first</Link>
              </div>
            </section>
          )}

          {view && (signedIn || demo) && (
            <>
              {view.circles.map((c) => <CircleCard key={c.id} c={c} view={view} act={act} />)}
              {!view.circles.length && <p className="muted">You're not in a circle yet. Start one, or join with a code a friend sent you.</p>}
              <StartOrJoin act={act} defaultName={(session?.name ?? "").split(" ")[0]} full={view.circles.length >= view.limits.circles} />
              <section className="panel soft">
                <label className="check">
                  <input type="checkbox" checked={view.nudges_off}
                    onChange={(e) => void act(() => put("/api/circle/prefs", { nudges_off: e.target.checked }),
                      e.target.checked ? "Notes from your circles are turned off. Anyone who sends one won't be told." : "Notes are on again.")} />
                  <span>Don't send me notes from my circles. Senders aren't told.</span>
                </label>
              </section>
            </>
          )}
        </div>

        <aside className="panel soft circle-aside" aria-labelledby="never-h">
          <h2 id="never-h">{t("circle.never")}</h2>
          <ul className="small">
            <li>Your Promise Graph, or any amount from it.</li>
            <li>Your cover, your policies, or whether you bought anything. There is no place for that in a circle.</li>
            <li>Whether you've done a pact, unless you choose to share it.</li>
            <li>Counts like "3 of 5 done". Nobody is ever shown as not done.</li>
          </ul>
          <h3>How it's kept apart</h3>
          <ul className="small">
            <li>Circles live in a separate database. You appear there under a code, not your account.</li>
            <li>Others see only the name you pick for each circle.</li>
            <li>Circles stay small, up to 8 people. Leave any time; your marks and notes go with you.</li>
          </ul>
        </aside>
      </main>
      <Footer />
    </div>
  );
}

type Act = (fn: () => Promise<unknown>, ok?: string) => Promise<void>;

function CircleCard({ c, view, act }: { c: Circle; view: CircleView; act: Act }) {
  const t = useT();
  const [code, setCode] = useState<string | null>(null);
  const [pact, setPact] = useState("");
  const [to, setTo] = useState("");
  const [msg, setMsg] = useState(view.nudge_options[0]?.kind ?? "hello");
  const [shareNext, setShareNext] = useState<Record<string, boolean>>({});
  const others = c.members.filter((m) => !m.me);
  const running = new Set(c.pacts.filter((p) => p.active).map((p) => p.kind));
  const startable = view.pact_options.filter((p) => !running.has(p.kind));
  const unseen = c.inbox.some((n) => !n.seen);

  useEffect(() => {
    if (unseen && c.id !== "demo") void post(`/api/circle/${c.id}/inbox/seen`).catch(() => {});
  }, [unseen, c.id]);

  return (
    <article className="panel circle-card" aria-labelledby={`c-${c.id}`}>
      <header className="circle-head">
        <div>
          <h2 id={`c-${c.id}`}>{c.name}</h2>
          <p className="small muted">{c.members.length} {c.members.length === 1 ? "person" : "people"}. Started {date(c.created_at)}.</p>
        </div>
        <button className="btn-plain sm" onClick={() => {
          if (window.confirm(`Leave ${c.name}? Your marks and notes in it are removed.`)) void act(() => post(`/api/circle/${c.id}/leave`), `You left ${c.name}.`);
        }}>Leave</button>
      </header>

      <h3>{t("circle.members")}</h3>
      <ul className="member-chips">
        {c.members.map((m) => (
          <li key={m.id} className={m.me ? "me" : ""}>{m.name}{m.me ? " (you)" : ""}{m.role === "owner" ? ", started it" : ""}</li>
        ))}
      </ul>
      {c.members.length < view.limits.members && (
        <div className="invite">
          {code ? (
            <p className="small">Invite code: <code className="code-chip">{code}</code>{" "}
              <button className="link" onClick={() => void navigator.clipboard.writeText(code).catch(() => {})}><FaCopy aria-hidden /> Copy</button>
              <br /><span className="muted">Send it to friends yourself. It works for 7 days. Making a new one cancels this one.</span>
              {" "}<button className="link" onClick={() => void act(async () => { await del(`/api/circle/${c.id}/invite`); setCode(null); }, "Invite cancelled.")}>Cancel invite</button>
            </p>
          ) : (
            <button className="btn-ghost-dark sm" onClick={() => void act(async () => {
              const r = await post<{ code: string }>(`/api/circle/${c.id}/invite`); setCode(r.code);
            })}>Invite someone</button>
          )}
        </div>
      )}

      <h3>{t("circle.pacts")}</h3>
      {!c.pacts.length && <p className="small muted">No pacts yet. A pact is something you each do on your own, in your own time.</p>}
      <ul className="pact-list">
        {c.pacts.map((p) => (
          <li key={p.id} className={p.active ? "" : "ended"}>
            <div>
              <b>{p.title}</b>
              <p className="small muted">{p.detail} {p.active ? `Runs until ${date(p.ends_at)}.` : "Ended."}</p>
              {p.shared_by.length > 0 && <p className="small">{p.shared_by.join(", ")} shared that they've done theirs.</p>}
            </div>
            <div className="pact-me">
              {p.mine ? (
                <>
                  <span className="pill held"><FaCheck aria-hidden /> You've done yours</span>
                  <label className="check small">
                    <input type="checkbox" checked={p.mine.shared}
                      onChange={(e) => void act(() => put(`/api/circle/pacts/${p.id}/mine`, { shared: e.target.checked }))} />
                    <span>Let the circle see that</span>
                  </label>
                  <button className="link" onClick={() => void act(() => del(`/api/circle/pacts/${p.id}/mine`))}>Undo</button>
                </>
              ) : p.active && (
                <>
                  <label className="check small">
                    <input type="checkbox" checked={!!shareNext[p.id]} onChange={(e) => setShareNext((s) => ({ ...s, [p.id]: e.target.checked }))} />
                    <span>Let the circle see when I've done it</span>
                  </label>
                  <button className="btn-wine sm" onClick={() => void act(() => put(`/api/circle/pacts/${p.id}/mine`, { shared: !!shareNext[p.id] }),
                    "Marked as done. Only you can see that unless you chose to share it.")}>I've done my part</button>
                </>
              )}
            </div>
          </li>
        ))}
      </ul>
      {startable.length > 0 && (
        <form className="row" onSubmit={(e) => { e.preventDefault(); if (pact) void act(async () => { await post(`/api/circle/${c.id}/pacts`, { kind: pact }); track("pact_started"); setPact(""); }, "Pact started."); }}>
          <label className="ff grow"><span className="sr-only">Pact</span>
            <select value={pact} onChange={(e) => setPact(e.target.value)}>
              <option value="">Start a pact…</option>
              {startable.map((p) => <option key={p.kind} value={p.kind}>{p.title} ({p.days} days)</option>)}
            </select>
          </label>
          <button className="btn-ghost-dark sm" disabled={!pact}>Start</button>
        </form>
      )}

      {others.length > 0 && (
        <>
          <h3>Send a note</h3>
          <form className="row" onSubmit={(e) => { e.preventDefault(); if (to) void act(() => post(`/api/circle/${c.id}/nudges`, { to, kind: msg }), "Sent. One note per person a week, so it stays gentle."); }}>
            <label className="ff"><span className="sr-only">To</span>
              <select value={to} onChange={(e) => setTo(e.target.value)}>
                <option value="">To…</option>
                {others.map((m) => <option key={m.id} value={m.id}>{m.name}</option>)}
              </select>
            </label>
            <label className="ff grow"><span className="sr-only">Message</span>
              <select value={msg} onChange={(e) => setMsg(e.target.value)}>
                {view.nudge_options.map((n) => <option key={n.kind} value={n.kind}>{n.text}</option>)}
              </select>
            </label>
            <button className="btn-ghost-dark sm" disabled={!to}>Send</button>
          </form>
          <p className="tiny muted">Notes are a fixed set of kind messages. There's no free text, so nobody can be pressured or asked about amounts.</p>
        </>
      )}

      {c.inbox.length > 0 && (
        <>
          <h3>{t("circle.notes")}</h3>
          <ul className="inbox">
            {c.inbox.map((n) => <li key={n.id} className={n.seen ? "" : "new"}><b>{n.from}:</b> {n.text} <span className="tiny muted">{date(n.at)}</span></li>)}
          </ul>
        </>
      )}
    </article>
  );
}

function StartOrJoin({ act, defaultName, full }: { act: Act; defaultName: string; full: boolean }) {
  const t = useT();
  const [name, setName] = useState("");
  const [me, setMe] = useState(defaultName);
  const [code, setCode] = useState("");
  const [me2, setMe2] = useState(defaultName);
  if (full) return <p className="small muted">You're in as many circles as you can be. Leave one to start or join another.</p>;
  return (
    <div className="start-join">
      <form className="panel" onSubmit={(e) => { e.preventDefault(); void act(async () => { await post("/api/circle", { name, display_name: me }); track("circle_created"); setName(""); }, "Circle started. Invite your friends with a code."); }}>
        <h2>{t("circle.create")}</h2>
        <label className="ff"><span>Circle name</span><input value={name} maxLength={40} onChange={(e) => setName(e.target.value)} placeholder="Hostel B friends" required /></label>
        <label className="ff"><span>Your name in this circle</span><input value={me} maxLength={30} onChange={(e) => setMe(e.target.value)} required /></label>
        <button className="btn-gold sm" disabled={!name.trim() || !me.trim()}>Start circle</button>
      </form>
      <form className="panel" onSubmit={(e) => { e.preventDefault(); void act(async () => { await post("/api/circle/join", { code, display_name: me2 }); setCode(""); }, "You've joined."); }}>
        <h2>{t("circle.join")}</h2>
        <label className="ff"><span>Invite code</span><input value={code} maxLength={20} onChange={(e) => setCode(e.target.value.toUpperCase())} placeholder="ABCD-EFGH-JKLM" autoComplete="off" required /></label>
        <label className="ff"><span>Your name in this circle</span><input value={me2} maxLength={30} onChange={(e) => setMe2(e.target.value)} required /></label>
        <button className="btn-gold sm" disabled={code.replace(/[^A-Z0-9]/g, "").length < 12 || !me2.trim()}>Join</button>
      </form>
    </div>
  );
}
