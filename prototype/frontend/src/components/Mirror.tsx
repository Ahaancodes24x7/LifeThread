import { useState } from "react";
import { FaBalanceScale } from "react-icons/fa";
import { inr, pct } from "../format";
import type { Assumptions, MirrorResult } from "../types";

interface Props {
  result: MirrorResult | null;
  error: string | null;
  assumptions: Assumptions;
  jobSwitch: boolean;
  onAssumptions: (a: Assumptions) => void;
  onJobSwitch: (v: boolean) => void;
}

/** Continuity Mirror: what would carry on, and what would not, if you weren't here. Calm, exact, editable. */
export function Mirror({ result, error, assumptions, jobSwitch, onAssumptions, onJobSwitch }: Props) {
  const [open, setOpen] = useState<string | null>(null);

  return (
    <section className="panel mirror" id="mirror">
      <div className="row between">
        <h2 className="h-icon"><FaBalanceScale aria-hidden /> Continuity Mirror</h2>
        <div className="seg" role="group" aria-label="Scenario">
          <button className={!jobSwitch ? "on" : ""} aria-pressed={!jobSwitch} onClick={() => onJobSwitch(false)}>Today</button>
          <button className={jobSwitch ? "on" : ""} aria-pressed={jobSwitch} onClick={() => onJobSwitch(true)}>If I switch jobs</button>
        </div>
      </div>

      {error && <p className="error">Can't reach the engine: {error}. Is the backend running on port 8000?</p>}

      {(!result || result.status === "empty") && !error && (
        <div className="gauge-wrap">
          <Gauge value={null} />
          <p className="gauge-caption">{result ? "Add your promises to see your protection picture." : "Calculating…"}</p>
        </div>
      )}

      {result && result.status !== "empty" && (
        <>
          <div className="gauge-wrap">
            <Gauge value={result.total_need > 0 ? result.total_held / result.total_need : 1} />
            <p className="gauge-caption">
              <b>{pct(result.total_need > 0 ? result.total_held / result.total_need : 1)}</b> of what you mapped is already held
            </p>
          </div>
          <div className={`headline ${result.status}`}>
            {result.status === "held" ? (
              <>
                <div className="big">Your threads are held.</div>
                <p>Everything you mapped would carry on with the protection you already have.</p>
              </>
            ) : (
              <>
                <div className="label">{jobSwitch ? "Unheld if you switch jobs" : "Unheld today"}</div>
                <div className="big">{inr(result.gap)}</div>
                <p>
                  Range {inr(result.gap_low)} – {inr(result.gap_high)} if returns are 1 point higher or lower.{" "}
                  {pct(result.total_held / result.total_need)} of {inr(result.total_need)} in promises is already held.
                </p>
              </>
            )}
          </div>

          <ul className="bars">
            {result.threads.map((t) => (
              <li key={t.id}>
                <button className="bar-row" onClick={() => setOpen(open === t.id ? null : t.id)} aria-expanded={open === t.id}>
                  <span className="bar-label">{t.label}</span>
                  <span className="bar-track" aria-hidden>
                    <span className="bar-fill" style={{ width: `${Math.round(t.held_fraction * 100)}%` }} />
                  </span>
                  <span className="bar-num">{t.gap > 0.5 ? `${inr(t.gap)} open` : "held"}</span>
                </button>
                {open === t.id && (
                  <p className="explain">
                    {t.explain} Held: {inr(t.held)} of {inr(t.need)}.
                  </p>
                )}
              </li>
            ))}
          </ul>

          <details className="assumptions">
            <summary>Assumptions you can change</summary>
            <label>Inflation {assumptions.inflation_pct}%
              <input type="range" min={0} max={12} step={0.5} value={assumptions.inflation_pct}
                onChange={(e) => onAssumptions({ ...assumptions, inflation_pct: Number(e.target.value) })} />
            </label>
            <label>Return on money left behind {assumptions.return_pct}%
              <input type="range" min={0} max={12} step={0.5} value={assumptions.return_pct}
                onChange={(e) => onAssumptions({ ...assumptions, return_pct: Number(e.target.value) })} />
            </label>
            <p className="tiny muted">
              Order of use: loans first (so co-signers aren't left with them), then commitments, final expenses, then
              ongoing support. Credit-life cover only repays its own loan.
            </p>
          </details>

          <ul className="notes">
            {result.notes.map((n) => <li key={n}>{n}</li>)}
          </ul>
          <p className="tiny muted">Engine v{result.engine_version}. A fixed formula calculates this number, not AI.</p>
        </>
      )}
    </section>
  );
}

/** Semicircle dial: how much of the mapped promises is already held. null shows an idle dial. */
function Gauge({ value }: { value: number | null }) {
  const v = value == null ? 0.62 : Math.max(0, Math.min(1, value));
  const angle = -90 + 180 * v;
  return (
    <svg viewBox="0 0 220 128" className={`gauge ${value == null ? "idle" : ""}`} aria-hidden="true">
      <defs>
        <linearGradient id="gauge-g" x1="0" x2="1">
          <stop offset="0" stopColor="#F7C65E" />
          <stop offset="0.55" stopColor="#F08A6E" />
          <stop offset="1" stopColor="#D9488A" />
        </linearGradient>
      </defs>
      <path d="M20 110 A90 90 0 0 1 200 110" className="gauge-track" />
      <path d="M20 110 A90 90 0 0 1 200 110" className="gauge-arc" pathLength={1}
        style={{ strokeDasharray: `${value == null ? 1 : v} 1` }} />
      {[0.25, 0.5, 0.75].map((t) => {
        const a = Math.PI * (1 - t);
        return <line key={t} x1={110 + 76 * Math.cos(a)} y1={110 - 76 * Math.sin(a)} x2={110 + 100 * Math.cos(a)} y2={110 - 100 * Math.sin(a)} className="gauge-tick" />;
      })}
      <g className="gauge-needle" style={{ transform: `rotate(${angle}deg)` }}>
        <line x1="110" y1="110" x2="110" y2="34" />
      </g>
      <circle cx="110" cy="110" r="8" className="gauge-hub" />
    </svg>
  );
}
