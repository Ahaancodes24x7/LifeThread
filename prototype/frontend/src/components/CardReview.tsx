import { useState } from "react";
import { inr } from "../format";
import { KIND_LABEL, isAnchorKind, type ProposedCard, type Thread } from "../types";

interface Props {
  cards: ProposedCard[];
  loans: Thread[];
  onConfirm: (index: number, card: ProposedCard, linkTo: string | null) => void;
  onSkip: (index: number) => void;
}

export function CardReview({ cards, loans, onConfirm, onSkip }: Props) {
  if (!cards.length) return null;
  return (
    <section className="panel review" id="cards" aria-live="polite">
      <h2>Is this right? <span className="muted small">{cards.length} to check</span></h2>
      <p className="muted">I only use numbers you said. Fix anything, then confirm. Skipped cards are forgotten.</p>
      <div className="cards">
        {cards.map((c, i) => (
          <CardItem key={`${i}-${c.source_span}`} card={c} loans={loans}
            onConfirm={(card, link) => onConfirm(i, card, link)} onSkip={() => onSkip(i)} />
        ))}
      </div>
    </section>
  );
}

function CardItem({ card, loans, onConfirm, onSkip }: {
  card: ProposedCard; loans: Thread[];
  onConfirm: (c: ProposedCard, link: string | null) => void; onSkip: () => void;
}) {
  const [c, setC] = useState<ProposedCard>(card);
  const [link, setLink] = useState<string | null>(loans[0]?.id ?? null);
  const set = (patch: Partial<ProposedCard>) => setC((x) => ({ ...x, ...patch }));
  const num = (v: string) => (v === "" ? null : Math.max(0, Number(v)));
  const recurring = c.kind === "support" || c.kind === "commitment";
  const isLoan = c.kind === "liability";
  const valueField = isLoan ? "outstanding" : "amount";
  const value = isLoan ? c.outstanding : c.amount;
  const missingNow = [
    ...(c.kind !== "dream" && (value == null || value <= 0) ? [valueField] : []),
    ...(recurring && !c.years ? ["years"] : []),
  ];

  return (
    <article className={`card kind-${c.kind}`}>
      <header>
        <span className={`tag ${isAnchorKind(c.kind) ? "anchor" : "thread"}`}>{KIND_LABEL[c.kind]}</span>
        <input className="label-input" value={c.label} onChange={(e) => set({ label: e.target.value })} aria-label="Label" />
      </header>
      <blockquote title="The words this card came from">“{c.source_span.trim()}”</blockquote>
      <div className="fields">
        {c.kind !== "dream" && (
          <label className={missingNow.includes(valueField) ? "missing" : ""}>
            {isLoan ? "Still owed (₹)" : "Amount (₹)"}
            <input type="number" min={0} value={value ?? ""} placeholder="you tell me"
              onChange={(e) => set(isLoan ? { outstanding: num(e.target.value) } : { amount: num(e.target.value) })} />
            {value ? <small>{inr(value)}</small> : null}
          </label>
        )}
        {recurring && (
          <>
            <label>
              Every
              <select value={c.period ?? "month"} onChange={(e) => set({ period: e.target.value as "month" | "year" })}>
                <option value="month">month</option>
                <option value="year">year</option>
              </select>
            </label>
            <label className={missingNow.includes("years") ? "missing" : ""}>
              For how many years
              <input type="number" min={0} max={60} value={c.years ?? ""} placeholder="you tell me"
                onChange={(e) => set({ years: num(e.target.value) })} />
            </label>
          </>
        )}
        {isLoan && (
          <label>
            Co-borrower
            <input value={c.co_borrower ?? ""} placeholder="none" onChange={(e) => set({ co_borrower: e.target.value || null })} />
          </label>
        )}
        {c.kind === "credit_life" && (
          <label>
            Repays which loan
            <select value={link ?? ""} onChange={(e) => setLink(e.target.value || null)}>
              {!loans.length && <option value="">confirm the loan first</option>}
              {loans.map((l) => <option key={l.id} value={l.id}>{l.label}</option>)}
            </select>
          </label>
        )}
      </div>
      <footer>
        <button className="primary small" disabled={missingNow.length > 0 || (c.kind === "credit_life" && !link)}
          onClick={() => onConfirm({ ...c, missing: [] }, link)}>
          Confirm
        </button>
        <button className="ghost small" onClick={onSkip}>Skip</button>
        {missingNow.length > 0 && <span className="small warn">Needs: {missingNow.join(", ")}</span>}
      </footer>
    </article>
  );
}
