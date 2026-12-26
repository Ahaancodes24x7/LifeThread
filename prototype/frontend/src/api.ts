import { ApiError, get, post } from "./lib/http";
import type { Assumptions, BridgeOut, Capabilities, CircleView, Graph, LedgerView, MirrorResult, ProposedCard, StoriesOut } from "./types";

export const getSample = () => get<{ graph: Graph; story: string }>("/api/sample");

export const capabilities = () => get<Capabilities>("/api/capabilities");

export const extract = (story: string, useAi = false) =>
  post<{ extractor: string; cards: ProposedCard[]; fallback_reason?: string | null }>("/api/extract", { story, use_ai: useAi });

export const mirror = (graph: Graph, assumptions: Assumptions, jobSwitch: boolean) =>
  post<MirrorResult>("/api/mirror", { graph, assumptions, scenario: { job_switch: jobSwitch } });

export const stories = (graph: Graph, assumptions: Assumptions, narrateAi: boolean) =>
  post<StoriesOut>("/api/stories", { graph, assumptions, narrate_ai: narrateAi });

/** Sends a recording to be transcribed on our server, in memory. The audio is not stored. */
export async function transcribe(audio: Blob): Promise<{ text: string; seconds: number; engine: string }> {
  let res: Response;
  try {
    res = await fetch("/api/voice/transcribe?lang=hinglish", {
      method: "POST", credentials: "same-origin",
      headers: { "x-lifethread": "1", "content-type": audio.type.split(";")[0] || "audio/webm" },
      body: audio,
    });
  } catch {
    throw new ApiError(0, "Can't reach LifeThread. Is the API running on port 8000?");
  }
  const data = await res.json().catch(() => null);
  if (!res.ok) throw new ApiError(res.status, (data && typeof data.detail === "string") ? data.detail : "Couldn't transcribe that.");
  return data;
}

// ── Phase 3 ───────────────────────────────────────────────────────────────────

export const bridge = (graph: Graph, assumptions: Assumptions) =>
  post<BridgeOut>("/api/bridge/match", { graph, assumptions });

export const circles = () => get<CircleView>("/api/circle");
export const ledgerView = () => get<LedgerView>("/api/me/ledger");
export const recordSharePack = (items: string[], recipient: string) =>
  post<{ ok: boolean }>("/api/me/ledger/share-pack", { items, recipient });
