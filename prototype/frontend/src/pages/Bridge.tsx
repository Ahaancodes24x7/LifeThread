import { useEffect, useMemo, useState } from "react";
import { FaCopy, FaDownload, FaExternalLinkAlt, FaShareAlt } from "react-icons/fa";
import * as api from "../api";
import { DemoBanner, Footer, Nav } from "../components/Nav";
import { inr } from "../format";
import { DEMO_KEY, isDemo } from "../lib/demo";
import { useT } from "../lib/i18n";
import { track } from "../lib/metrics";
import { Link } from "../lib/router";
import { storeKey, useSession } from "../lib/session";
import type { Assumptions, BridgeOut, Graph } from "../types";
import { load } from "./Tool";

export function Bridge() {
  const { session } = useSession();
  const t = useT();
  const demo = useMemo(() => isDemo(), []);
  const key = demo ? DEMO_KEY : storeKey(session?.signed_in ? session.user_id : undefined);
  const saved = useMemo(() => load(key), [key]);
  const [graph, setGraph] = useState<Graph | null>(null);
  const [data, setData] = useState<BridgeOut | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let live = true;
    const source = demo ? api.getSample().then((s) => ({ graph: s.graph, assumptions: saved.assumptions })) : Promise.resolve(saved);
    source.then(async (g) => {
      const r = await api.bridge(g.graph, g.assumptions);
      if (!live) return;
      setGraph(g.graph); setData(r);
      track("bridge_viewed", true);
    }).catch((e: Error) => { if (live) setError(e.message); });
    return () => { live = false; };
  }, [saved, demo]);

  const graphLink = demo ? "/app?demo" : "/app";

  return (
    <div className="page inner bridge-page">
      <Nav />
      <div className="toolbar">
        <div>
          <h1>{t("bridge.title")} <span className="phase">{t("phase3")}</span></h1>
          <p>{t("bridge.sub")}</p>
        </div>
        <Link to={graphLink} className="btn-ghost sm">{t("back_graph")}</Link>
      </div>
      <DemoBanner />

      <main className="bridge-main" id="main">
        {error && <p className="alert error">{error}</p>}
        {!data && !error && <p className="muted" aria-busy="true">{t("loading")}</p>}

        {data && data.status === "empty" && (
          <section className="panel">
            <h2>{t("bridge.look")}</h2>
            <p>{t("bridge.empty")}</p>
            <Link to={graphLink} className="btn-gold">Open my graph</Link>
          </section>
        )}

        {data && graph && data.status !== "empty" && (
          <>
            <section className="panel look-for" aria-labelledby="look-h">
              <h2 id="look-h">{t("bridge.look")}</h2>
              <ul className="checklist">
                {data.look_for.map((l) => <li key={l}>{l}</li>)}
              </ul>
              <p className="small muted">{data.disclaimer}</p>
            </section>

            <section aria-labelledby="kinds-h">
              <h2 id="kinds-h" className="section-h">{t("bridge.kinds")}</h2>
              <div className="option-grid">
                {data.options.map((o) => (
                  <article key={o.id} className={`option-card ${o.relates}`}>
                    <span className={`pill ${o.relates === "relates" ? "held" : o.relates === "maybe" ? "maybe" : "plain"}`}>
                      {t(o.relates === "relates" ? "bridge.relates" : o.relates === "maybe" ? "bridge.maybe" : o.id === "premium_back" ? "bridge.cost" : "bridge.neutral")}
                    </span>
                    <h3>{o.name}</h3>
                    <p>{o.plain}</p>
                    <p className="why"><b>For your map:</b> {o.why}</p>
                    <details>
                      <summary>{t("bridge.more")}</summary>
                      <ul className="small">{o.good_to_know.map((g) => <li key={g}>{g}</li>)}</ul>
                      <p className="small"><b>{t("bridge.ask")}</b></p>
                      <ul className="small">{o.ask.map((a) => <li key={a}>{a}</li>)}</ul>
                    </details>
                  </article>
                ))}
              </div>
              <p className="small muted">{data.riders_note}</p>
              <p className="tiny muted">Feed {data.feed_version}: {data.feed_note}</p>
            </section>

            <SharePack graph={graph} assumptions={saved.assumptions} data={data} record={!!session?.signed_in && !demo} />

            <section className="panel handoff" aria-labelledby="handoff-h">
              <h2 id="handoff-h">{t("bridge.handoff_t")}</h2>
              <p>{data.handoff_note}</p>
              <p className="small muted">SBI Life decides what is suitable for you, the premium and your eligibility. Take your Share pack along if you'd like.</p>
              <a className="btn-gold" href={data.handoff_url} target="_blank" rel="noopener noreferrer"
                onClick={() => track("handoff_opened")}>
                {t("bridge.handoff")} <FaExternalLinkAlt aria-hidden /><span className="sr-only"> (opens in a new tab)</span>
              </a>
            </section>
          </>
        )}
      </main>
      <Footer />
    </div>
  );
}

type Item = { id: string; group: "Promises" | "Existing protection" | "From the Mirror" | "Questions"; text: string };
const RECIPIENTS = [
  ["myself", "Just me"], ["family", "Someone in my family"], ["sbi_life_advisor", "An SBI Life advisor"], ["someone_else", "Someone else"],
] as const;

function describe(graph: Graph): Item[] {
  const out: Item[] = [];
  for (const th of graph.threads) {
    if (th.kind === "dream") continue;
    const who = th.who && !th.label.toLowerCase().includes(th.who.toLowerCase()) ? ` for ${th.who}` : "";
    let what = "";
    if (th.kind === "support" || th.kind === "commitment") {
      what = th.amount ? `${inr(th.amount)} a ${th.period}${th.years ? ` for ${th.years} years` : ""}` : "amount not entered";
    } else if (th.kind === "liability") {
      what = `${inr(th.outstanding)} still owed${th.co_borrower ? `, ${th.co_borrower} is co-applicant` : ""}`;
    } else {
      what = inr(th.amount);
    }
    out.push({ id: `t:${th.id}`, group: "Promises", text: `${th.label}${who}: ${what}` });
  }
  for (const a of graph.anchors) {
    out.push({ id: `a:${a.id}`, group: "Existing protection",
      text: `${a.label}: ${inr(a.amount)}${a.kind === "group_cover" && a.ends_on_job_change ? " (ends if I change jobs)" : ""}` });
  }
  return out;
}

function SharePack({ graph, assumptions, data, record }: { graph: Graph; assumptions: Assumptions; data: BridgeOut; record: boolean }) {
  const t = useT();
  const items = useMemo<Item[]>(() => {
    const list = describe(graph);
    if (data.facts.gap > 0.5) {
      list.push({ id: "gap", group: "From the Mirror",
        text: `Not held today: about ${inr(data.facts.gap_low)} to ${inr(data.facts.gap_high)} (Continuity Mirror engine ${data.engine_version}, inflation ${assumptions.inflation_pct}%, return ${assumptions.return_pct}%)` });
    }
    if (data.facts.gap_after_job_switch !== null && data.facts.gap_after_job_switch > data.facts.gap + 0.5) {
      list.push({ id: "switch", group: "From the Mirror", text: `If I changed jobs, not held: ${inr(data.facts.gap_after_job_switch)}` });
    }
    if (data.facts.term_years) {
      list.push({ id: "term", group: "From the Mirror", text: `Longest open promise: ${data.facts.longest_promise}, ${data.facts.term_years} years` });
    }
    const qs = Array.from(new Set(data.options.filter((o) => o.relates !== "neutral").flatMap((o) => o.ask)));
    qs.forEach((q, i) => list.push({ id: `q${i}`, group: "Questions", text: q }));
    return list;
  }, [graph, data, assumptions]);

  const [picked, setPicked] = useState<Set<string>>(new Set()); // nothing is included until you pick it
  const [to, setTo] = useState<(typeof RECIPIENTS)[number][0]>("myself");
  const [done, setDone] = useState<string | null>(null);
  const chosen = items.filter((i) => picked.has(i.id));
  const groups = ["Promises", "Existing protection", "From the Mirror", "Questions"] as const;

  const text = useMemo(() => {
    if (!chosen.length) return "";
    const lines = [`LifeThread Share pack for ${graph.owner}`, `Made on ${new Date().toLocaleDateString("en-IN")}. Not a quote or advice.`, ""];
    for (const g of groups) {
      const rows = chosen.filter((c) => c.group === g);
      if (!rows.length) continue;
      lines.push(g, ...rows.map((r) => `- ${r.text}`), "");
    }
    lines.push("Made by the person named above, who chose what to include. LifeThread did not send this to anyone.");
    return lines.join("\n");
  }, [chosen, graph.owner]);

  const after = async (how: string) => {
    track("share_pack_made");
    if (record) {
      const cats = groups.map((g) => [g, chosen.filter((c) => c.group === g).length] as const).filter(([, n]) => n > 0)
        .map(([g, n]) => `${g} (${n})`);
      try { await api.recordSharePack(cats, to); } catch { /* the pack was still made; the record is best-effort */ }
    }
    setDone(how);
  };

  const toggle = (id: string) => setPicked((p) => { const n = new Set(p); if (n.has(id)) n.delete(id); else n.add(id); return n; });

  return (
    <section className="panel share-pack" aria-labelledby="share-h">
      <h2 id="share-h">{t("bridge.share")}</h2>
      <p>{t("bridge.share_sub")}</p>
      <div className="share-grid">
        <div>
          {groups.map((g) => {
            const rows = items.filter((i) => i.group === g);
            if (!rows.length) return null;
            return (
              <fieldset key={g} className="share-group">
                <legend>{g}</legend>
                {rows.map((r) => (
                  <label key={r.id} className="check">
                    <input type="checkbox" checked={picked.has(r.id)} onChange={() => toggle(r.id)} />
                    <span>{r.text}</span>
                  </label>
                ))}
              </fieldset>
            );
          })}
          <div className="row share-actions">
            <button className="btn-plain sm" onClick={() => setPicked(new Set(items.map((i) => i.id)))}>Pick all</button>
            <button className="btn-plain sm" onClick={() => setPicked(new Set())}>Clear</button>
          </div>
        </div>
        <div>
          <label className="ff">
            <span>Who is this for?</span>
            <select value={to} onChange={(e) => setTo(e.target.value as typeof to)}>
              {RECIPIENTS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
            </select>
          </label>
          <pre className="share-preview" aria-live="polite" tabIndex={0}>{text || "Pick what to include. The preview appears here."}</pre>
          <div className="row">
            <button className="btn-wine sm" disabled={!text} onClick={async () => {
              try { await navigator.clipboard.writeText(text); await after("Copied. Paste it wherever you like."); }
              catch { setDone("Your browser blocked copying. Select the preview and copy it instead."); }
            }}><FaCopy aria-hidden /> Copy</button>
            <button className="btn-ghost-dark sm" disabled={!text} onClick={() => {
              const url = URL.createObjectURL(new Blob([text], { type: "text/plain;charset=utf-8" }));
              const a = document.createElement("a");
              a.href = url; a.download = "lifethread-share-pack.txt"; a.click();
              setTimeout(() => URL.revokeObjectURL(url), 1000);
              void after("Downloaded to this device.");
            }}><FaDownload aria-hidden /> Download</button>
            {"share" in navigator && (
              <button className="btn-ghost-dark sm" disabled={!text} onClick={async () => {
                try { await navigator.share({ title: "LifeThread Share pack", text }); await after("Shared from your device."); }
                catch { /* cancelled */ }
              }}><FaShareAlt aria-hidden /> Share</button>
            )}
          </div>
          {done && <p className="small ok-text" role="status">{done}</p>}
          <p className="tiny muted">
            {record ? "Your consent ledger notes that you made a pack, which kinds of item were in it and who it was for. Not the pack itself."
              : "Nothing about this pack is recorded anywhere."}
          </p>
        </div>
      </div>
    </section>
  );
}
