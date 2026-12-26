import type { ReactNode } from "react";
import { FaBriefcase, FaHandHoldingHeart, FaHeart, FaPen, FaPiggyBank, FaShieldAlt, FaStar, FaUniversity, FaUser, FaUserFriends } from "react-icons/fa";
import { inr, pct } from "../format";
import type { AnchorKind, Graph, MirrorResult, ThreadKind } from "../types";

interface Props {
  graph: Graph;
  result: MirrorResult | null;
  selected: string | null;
  onSelect: (id: string | null) => void;
}

const THREAD_ICON: Record<ThreadKind, ReactNode> = {
  support: <FaUserFriends />,
  commitment: <FaHandHoldingHeart />,
  liability: <FaUniversity />,
  final: <FaHeart />,
  dream: <FaStar />,
};
const ANCHOR_ICON: Record<AnchorKind, ReactNode> = {
  group_cover: <FaBriefcase />,
  personal_cover: <FaShieldAlt />,
  savings: <FaPiggyBank />,
  credit_life: <FaShieldAlt />,
};

/** Position of node i of n on an ellipse around the centre, in % of the stage. Starts top-left and goes clockwise. */
function spot(i: number, n: number): { x: number; y: number } {
  const start = n === 1 ? -90 : n === 2 ? -150 : -145;
  const step = n === 2 ? 120 : 360 / n;
  const a = ((start + step * i) * Math.PI) / 180;
  return { x: 50 + 36 * Math.cos(a), y: 50 + 37 * Math.sin(a) };
}

/** You at the centre, each promise as a card around you. The gold part of each thread is the part already held. */
export function PromiseGraph({ graph, result, selected, onSelect }: Props) {
  const threads = graph.threads;
  const byId = new Map(result?.threads.map((t) => [t.id, t]) ?? []);
  const offOnSwitch = !!result?.notes.some((m) => m.includes("not counted because"));

  return (
    <div className="pg">
      <div className={`pg-stage n${Math.min(threads.length, 8)}`} role="group"
        aria-label={`Promise Graph for ${graph.owner}: ${threads.length} promises, ${graph.anchors.length} things that already hold`}
        onClick={() => onSelect(null)}>
        {/* the stage is 10:7, so the SVG uses a 100 x 70 box and y values are scaled by 0.7 */}
        <svg className="pg-lines" viewBox="0 0 100 70" aria-hidden="true">
          <ellipse cx="50" cy="35" rx="27" ry="19.6" className="pg-orbit" />
          {threads.map((t, i) => {
            const p = spot(i, threads.length);
            const px = p.x;
            const py = p.y * 0.7;
            const dream = t.kind === "dream";
            const f = dream ? 0 : byId.get(t.id)?.held_fraction ?? 0;
            // gentle curve: bend the control point sideways from the straight line
            const mx = (50 + px) / 2 + (py - 35) * 0.22;
            const my = (35 + py) / 2 - (px - 50) * 0.12;
            const d = `M50 35 Q ${mx} ${my} ${px} ${py}`;
            const delay = `${0.15 + i * 0.08}s`;
            return (
              <g key={t.id}>
                <path d={d} pathLength={1} className={dream ? "pg-path dream" : "pg-path base"} style={{ animationDelay: delay }} />
                {!dream && f > 0 && (
                  <>
                    <path d={d} pathLength={1} className="pg-path held" style={{ strokeDasharray: `${f} 2`, animationDelay: `${0.7 + i * 0.08}s` }} />
                    <path d={d} pathLength={1} className="pg-path flow" style={{ animationDelay: delay }} />
                  </>
                )}
              </g>
            );
          })}
        </svg>

        <div className="pg-you" aria-hidden="true">
          <span className="pg-you-ring" />
          <FaUser />
          <b>{graph.owner.length > 12 ? `${graph.owner.slice(0, 11)}…` : graph.owner}</b>
        </div>

        {threads.length === 0 && (
          <p className="pg-empty">Your promises will appear around you here. Read a story above, or use Add promise.</p>
        )}

        {threads.map((t, i) => {
          const p = spot(i, threads.length);
          const r = byId.get(t.id);
          const dream = t.kind === "dream";
          const f = dream ? 0 : r?.held_fraction ?? 0;
          const sub = dream ? "A dream, not counted"
            : t.kind === "liability" ? `${inr(t.outstanding)}${t.co_borrower ? ` (co-borrowed)` : ""}`
            : t.kind === "support" || t.kind === "commitment" ? `${inr(t.amount)} / ${t.period === "month" ? "mo" : "yr"}${t.years ? `, ${t.years}y` : ""}`
            : inr(t.amount);
          return (
            <button key={t.id} type="button"
              className={`pg-node ${selected === t.id ? "sel" : ""} ${dream ? "dream" : f >= 0.999 ? "full" : ""}`}
              style={{ left: `${p.x}%`, top: `${p.y}%`, animationDelay: `${0.1 + i * 0.08}s` }}
              aria-label={`${t.label}, ${sub}${dream ? "" : r ? `, ${pct(f)} held` : ""}. Edit`}
              onClick={(e) => { e.stopPropagation(); onSelect(t.id); }}>
              <span className="pg-icon" aria-hidden>{THREAD_ICON[t.kind]}</span>
              <span className="pg-text">
                <b>{t.label}</b>
                <small>{sub}</small>
              </span>
              {!dream && r && <span className="pg-pct" aria-hidden>{pct(f)}</span>}
            </button>
          );
        })}
      </div>

      <div className="pg-holds">
        <h3><FaShieldAlt aria-hidden /> What already holds</h3>
        {graph.anchors.length === 0 && <p className="tiny muted">Nothing yet. Add employer cover or savings.</p>}
        <div className="pg-hold-grid">
          {graph.anchors.map((x) => {
            const off = offOnSwitch && x.kind === "group_cover" && x.ends_on_job_change;
            return (
              <button key={x.id} type="button" className={`pg-hold ${selected === x.id ? "sel" : ""} ${off ? "off" : ""}`}
                aria-label={`${x.label} ${inr(x.amount)}${off ? ", not counted in this scenario" : ""}. Edit`}
                onClick={() => onSelect(x.id)}>
                <span className="pg-icon sm" aria-hidden>{ANCHOR_ICON[x.kind]}</span>
                <span className="pg-text">
                  <b>{x.label}</b>
                  <small>{inr(x.amount)}{off ? ", ends on switch" : x.kind === "group_cover" && x.ends_on_job_change ? ", till job switch" : ""}</small>
                </span>
                <FaPen className="pg-edit" aria-hidden />
              </button>
            );
          })}
        </div>
      </div>
    </div>
  );
}
