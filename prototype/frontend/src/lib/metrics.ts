/** Anonymous usage counts for the pilot. Off unless the person turns them on (Privacy page).
 *  Sends only an event name. No account, device id or graph data; the server stores day, event and a count. */
import { put } from "./http";

const KEY = "lifethread.metrics";

export type MetricEvent =
  | "story_read" | "cards_confirmed" | "mirror_viewed" | "story_played" | "story_heavy"
  | "bridge_viewed" | "share_pack_made" | "handoff_opened" | "circle_created" | "pact_started";

export const metricsOn = () => localStorage.getItem(KEY) === "on";

export async function setMetrics(on: boolean, signedIn: boolean): Promise<void> {
  localStorage.setItem(KEY, on ? "on" : "off");
  if (signedIn) await put("/api/me/ledger", { purpose: "anonymous_metrics", granted: on });
}

const sent = new Set<string>();

/** once: count at most once per page load (e.g. "mirror_viewed" fires on every recalculation otherwise) */
export function track(event: MetricEvent, once = false): void {
  if (!metricsOn() || new URLSearchParams(window.location.search).has("demo")) return;
  if (once) { if (sent.has(event)) return; sent.add(event); }
  void fetch("/api/metrics/event", {
    method: "POST", credentials: "omit", keepalive: true,
    headers: { "x-lifethread": "1", "content-type": "application/json" },
    body: JSON.stringify({ event }),
  }).catch(() => { /* counts are best-effort */ });
}
