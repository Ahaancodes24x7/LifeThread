export type ThreadKind = "support" | "commitment" | "liability" | "final" | "dream";
export type AnchorKind = "group_cover" | "personal_cover" | "savings" | "credit_life";
export type Period = "month" | "year";

export interface Thread {
  id: string;
  kind: ThreadKind;
  label: string;
  who?: string | null;
  amount: number;
  period: Period;
  years: number;
  outstanding: number;
  co_borrower?: string | null;
  /** the user's own words this thread came from (Phase 2: shown when a story fact is tapped) */
  source?: string | null;
}

export interface Anchor {
  id: string;
  kind: AnchorKind;
  label: string;
  amount: number;
  linked_thread_id?: string | null;
  ends_on_job_change: boolean;
}

export interface Graph {
  owner: string;
  threads: Thread[];
  anchors: Anchor[];
}

export interface Assumptions {
  inflation_pct: number;
  return_pct: number;
}

export interface ThreadResult {
  id: string;
  label: string;
  kind: ThreadKind;
  need: number;
  held: number;
  gap: number;
  held_fraction: number;
  explain: string;
}

export interface MirrorResult {
  engine_version: string;
  status: "held" | "gap" | "empty";
  total_need: number;
  total_held: number;
  gap: number;
  gap_low: number;
  gap_high: number;
  anchors_counted: number;
  anchors_unused: number;
  threads: ThreadResult[];
  excluded: string[];
  notes: string[];
}

export type CardKind = ThreadKind | AnchorKind;

export interface ProposedCard {
  kind: CardKind;
  label: string;
  who?: string | null;
  amount?: number | null;
  period?: Period | null;
  years?: number | null;
  outstanding?: number | null;
  co_borrower?: string | null;
  source_span: string;
  confidence: number;
  missing: string[];
}

export const THREAD_KINDS: ThreadKind[] = ["support", "commitment", "liability", "final", "dream"];
export const ANCHOR_KINDS: AnchorKind[] = ["group_cover", "personal_cover", "savings", "credit_life"];

export const KIND_LABEL: Record<CardKind, string> = {
  support: "Support",
  commitment: "Commitment",
  liability: "Loan",
  final: "Final expenses",
  dream: "Dream",
  group_cover: "Employer cover",
  personal_cover: "My life cover",
  savings: "Savings",
  credit_life: "Loan cover",
};

export const isAnchorKind = (k: CardKind): k is AnchorKind => (ANCHOR_KINDS as string[]).includes(k);

// ---- Phase 2
export interface Capabilities { llm: boolean; llm_model: string | null; stt: boolean; stt_engine: string | null; stt_max_seconds: number }

export interface StoryFact {
  id: string; display: string; value: number;
  source: "said" | "entered" | "engine"; quote?: string | null; note: string;
}
export interface StoryScene {
  id: string; kind: "today" | "cut" | "replay" | "close"; title: string; text: string;
  rows: { label: string; fact: string }[]; steps: string[]; facts: string[];
}
export interface Story { thread_id: string; thread_label: string; who: string; held: boolean; scenes: StoryScene[]; facts: Record<string, StoryFact> }
export interface StoriesOut { engine_version: string; narrator: string; fallback_reason?: string | null; ai_sent: string[]; stories: Story[] }

// ── Phase 3 ───────────────────────────────────────────────────────────────────

export interface BridgeOption {
  id: string;
  name: string;
  plain: string;
  good_to_know: string[];
  ask: string[];
  relates: "relates" | "maybe" | "neutral";
  why: string;
}

export interface BridgeOut {
  engine_version: string;
  feed_version: string;
  feed_source: string;
  feed_note: string;
  status: "held" | "gap" | "empty";
  facts: {
    gap: number; gap_low: number; gap_high: number;
    term_years: number | null; longest_promise: string | null;
    gap_after_job_switch: number | null; loan_share: number;
  };
  look_for: string[];
  options: BridgeOption[];
  riders_note: string;
  handoff_url: string;
  handoff_note: string;
  disclaimer: string;
}

export interface CircleMember { id: string; name: string; role: "owner" | "member"; me: boolean; joined_at: number }
export interface CirclePact {
  id: string; kind: string; title: string; detail: string; ends_at: number; active: boolean;
  mine: { done: boolean; shared: boolean; at: number } | null;
  shared_by: string[];
}
export interface CircleNote { id: string; from: string; text: string; at: number; seen: boolean }
export interface Circle {
  id: string; name: string; role: "owner" | "member"; created_at: number; invite_active: boolean;
  members: CircleMember[]; pacts: CirclePact[]; inbox: CircleNote[];
}
export interface CircleView {
  circles: Circle[];
  nudges_off: boolean;
  pact_options: { kind: string; title: string; detail: string; days: number }[];
  nudge_options: { kind: string; text: string }[];
  limits: { members: number; circles: number };
}

export interface LedgerEntry {
  seq: number; action: "given" | "withdrawn" | "recorded"; purpose: string; title: string;
  data: string[]; recipient: string; notice_version: string; at: number;
}
export interface LedgerView {
  entries: LedgerEntry[];
  intact: boolean;
  active: Record<string, boolean>;
}
