import { inr } from "../format";
import { KIND_LABEL, type Anchor, type Graph, type Thread } from "../types";

interface Props {
  graph: Graph;
  id: string;
  onChange: (g: Graph) => void;
  onClose: () => void;
}

/** Edit or remove one thread or anchor. Every number on screen is something the user can change here. */
export function Editor({ graph, id, onChange, onClose }: Props) {
  const t = graph.threads.find((x) => x.id === id);
  const a = graph.anchors.find((x) => x.id === id);
  if (!t && !a) return null;
  const n = (v: string) => Math.max(0, Number(v) || 0);

  const patchT = (p: Partial<Thread>) =>
    onChange({ ...graph, threads: graph.threads.map((x) => (x.id === id ? { ...x, ...p } : x)) });
  const patchA = (p: Partial<Anchor>) =>
    onChange({ ...graph, anchors: graph.anchors.map((x) => (x.id === id ? { ...x, ...p } : x)) });
  const remove = () => {
    onChange({
      ...graph,
      threads: graph.threads.filter((x) => x.id !== id),
      anchors: graph.anchors
        .filter((x) => x.id !== id)
        .map((x) => (x.linked_thread_id === id ? { ...x, linked_thread_id: null } : x)),
    });
    onClose();
  };

  return (
    <section className="panel editor">
      <header className="row between">
        <h3>{KIND_LABEL[(t ?? a)!.kind]}</h3>
        <button className="ghost small" onClick={onClose} aria-label="Close editor">Close</button>
      </header>
      <div className="fields">
        <label>Label
          <input value={(t ?? a)!.label} onChange={(e) => (t ? patchT({ label: e.target.value }) : patchA({ label: e.target.value }))} />
        </label>
        {t && (t.kind === "support" || t.kind === "commitment") && (
          <>
            <label>Amount (₹) <input type="number" min={0} value={t.amount} onChange={(e) => patchT({ amount: n(e.target.value) })} /><small>{inr(t.amount)}</small></label>
            <label>Every
              <select value={t.period} onChange={(e) => patchT({ period: e.target.value as Thread["period"] })}>
                <option value="month">month</option><option value="year">year</option>
              </select>
            </label>
            <label>Years <input type="number" min={0} max={60} value={t.years} onChange={(e) => patchT({ years: Math.min(60, n(e.target.value)) })} /></label>
          </>
        )}
        {t && t.kind === "liability" && (
          <>
            <label>Still owed (₹) <input type="number" min={0} value={t.outstanding} onChange={(e) => patchT({ outstanding: n(e.target.value) })} /><small>{inr(t.outstanding)}</small></label>
            <label>Co-borrower <input value={t.co_borrower ?? ""} placeholder="none" onChange={(e) => patchT({ co_borrower: e.target.value || null })} /></label>
          </>
        )}
        {t && t.kind === "final" && (
          <label>Amount (₹) <input type="number" min={0} value={t.amount} onChange={(e) => patchT({ amount: n(e.target.value) })} /><small>{inr(t.amount)}</small></label>
        )}
        {t && t.kind === "dream" && <p className="muted small">Dreams stay on your graph but are never part of the cover calculation.</p>}
        {a && (
          <label>Amount (₹) <input type="number" min={0} value={a.amount} onChange={(e) => patchA({ amount: n(e.target.value) })} /><small>{inr(a.amount)}</small></label>
        )}
        {a && a.kind === "group_cover" && (
          <label className="check">
            <input type="checkbox" checked={a.ends_on_job_change} onChange={(e) => patchA({ ends_on_job_change: e.target.checked })} />
            Ends if I leave this job
          </label>
        )}
        {a && a.kind === "credit_life" && (
          <label>Repays which loan
            <select value={a.linked_thread_id ?? ""} onChange={(e) => patchA({ linked_thread_id: e.target.value || null })}>
              <option value="">not linked (not counted)</option>
              {graph.threads.filter((x) => x.kind === "liability").map((l) => <option key={l.id} value={l.id}>{l.label}</option>)}
            </select>
          </label>
        )}
      </div>
      <button className="danger small" onClick={remove}>Remove from my graph</button>
    </section>
  );
}
