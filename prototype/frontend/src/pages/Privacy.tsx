import { useCallback, useEffect, useState } from "react";
import { browserSupportsWebAuthn, startRegistration } from "@simplewebauthn/browser";
import { DevCode, Footer, Nav } from "../components/Nav";
import { ApiError, del, get, patch, post, put } from "../lib/http";
import { Link, navigate } from "../lib/router";
import { storeKey, useFlash, useSession } from "../lib/session";
import { deleteAllNotes, deleteNote, listNotes, type VoiceNote } from "../lib/voiceNotes";
import { ledgerView } from "../api";
import { metricsOn, setMetrics } from "../lib/metrics";
import type { LedgerView } from "../types";

interface Me {
  account: { id: string; name: string; created_at: number; updated_at: number; password_set: boolean };
  contacts: { id: string; kind: "email" | "phone"; value: string; verified_at: number; primary: boolean }[];
  consents: {
    current: Record<string, { version: string; granted: boolean; at: number }>;
    history: { purpose: string; version: string; granted: boolean; at: number }[];
  };
  sessions: { id: string; device: string; network: string; method: string; signed_in_at: number; last_active: number; current: boolean }[];
  sign_in_history: { at: number; method: string; device: string; network: string }[];
  passkeys: { id: string; full_id: string; label: string; created_at: number; last_used: number | null }[];
  not_held_by_us: string[];
  retention: Record<string, string | number>;
}

const when = (t: number) => new Date(t * 1000).toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "short" });
const maskValue = (kind: string, v: string) => {
  if (kind === "email") { const [l, d] = v.split("@"); return `${l.slice(0, 2)}${"•".repeat(Math.max(1, l.length - 2))}@${d}`; }
  return `${v.slice(0, 3)} ••••• ${v.slice(-3)}`;
};
const PURPOSE: Record<string, string> = { terms: "Terms of Use", privacy_notice: "Privacy Notice", marketing: "Product updates (optional)" };

export function Privacy() {
  const { session, refresh, showDevCode } = useSession();
  const [me, setMe] = useState<Me | null>(null);
  const [msg, setMsg] = useState<{ kind: "ok" | "error"; text: string } | null>(null);
  const [reauth, setReauth] = useState<null | { retry: () => Promise<void>; sentTo?: string }>(null);
  const [reCode, setReCode] = useState("");
  const [reveal, setReveal] = useState<Record<string, boolean>>({});
  const [name, setName] = useState("");
  const [newContact, setNewContact] = useState("");
  const [newCode, setNewCode] = useState("");
  const [codeSentTo, setCodeSentTo] = useState("");
  const [pw, setPw] = useState("");
  const [confirmText, setConfirmText] = useState("");
  const [receipt, setReceipt] = useState("");
  const flash = useFlash();
  const [notes, setNotes] = useState<VoiceNote[]>([]);
  const deviceKey = storeKey(session?.signed_in ? session.user_id : undefined);
  const loadNotes = useCallback(() => { void listNotes(deviceKey).then(setNotes); }, [deviceKey]);
  useEffect(loadNotes, [loadNotes]);

  const [ledger, setLedger] = useState<LedgerView | null>(null);
  const [metrics, setMetricsState] = useState(metricsOn());
  const load = useCallback(async () => {
    const data = await get<Me>("/api/me");
    setMe(data);
    setName(data.account.name);
    setLedger(await ledgerView().catch(() => null));
  }, []);

  useEffect(() => {
    if (session && !session.signed_in && !receipt) navigate("/auth?next=/privacy", true);
    if (session?.signed_in) load().catch((e: ApiError) => setMsg({ kind: "error", text: e.message }));
  }, [session, load, receipt]);

  /** Runs an action; if the server wants a fresh confirmation, asks for a code first and retries. */
  const act = async (fn: () => Promise<void>, ok?: string) => {
    setMsg(null);
    try {
      await fn();
      if (ok) setMsg({ kind: "ok", text: ok });
      await load().catch(() => undefined);
    } catch (e) {
      const err = e as ApiError;
      if (err.status === 403 && err.message === "reauth_required") {
        setReauth({ retry: async () => { await fn(); if (ok) setMsg({ kind: "ok", text: ok }); await load().catch(() => undefined); } });
      } else setMsg({ kind: "error", text: err.message });
    }
  };

  const sendReauth = async () => {
    try {
      const r = await post<{ to: string; dev_code?: string }>("/api/auth/reauth/request");
      showDevCode(r.dev_code ?? null);
      setReauth((s) => (s ? { ...s, sentTo: r.to } : s));
    } catch (e) { setMsg({ kind: "error", text: (e as ApiError).message }); }
  };

  const confirmReauth = async () => {
    try {
      await post("/api/auth/reauth/verify", { code: reCode });
      const retry = reauth!.retry;
      setReauth(null); setReCode(""); showDevCode(null);
      await retry();
    } catch (e) { setMsg({ kind: "error", text: (e as ApiError).message }); }
  };

  const exportAll = async () => {
    const server = await get<Record<string, unknown>>("/api/me/export");
    const local = localStorage.getItem(storeKey(session?.user_id));
    const bundle = {
      ...server,
      on_this_device: local ? JSON.parse(local) : null,
      voice_notes_on_this_device: notes.map(({ audio: _a, ...n }) => n), // audio stays on the device; play it on the Stories page
    };
    const blob = new Blob([JSON.stringify(bundle, null, 2)], { type: "application/json" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = `lifethread-my-data-${new Date().toISOString().slice(0, 10)}.json`;
    a.click();
    URL.revokeObjectURL(a.href);
  };

  const addPasskey = async () => {
    if (!browserSupportsWebAuthn()) throw new ApiError(0, "This browser doesn't support passkeys.");
    const { flow, options } = await post<{ flow: string; options: never }>("/api/auth/passkey/register/options");
    let credential;
    try { credential = await startRegistration({ optionsJSON: options }); } catch { throw new ApiError(0, "Passkey setup was cancelled."); }
    await post("/api/auth/passkey/register/verify", { flow, credential, label: navigator.platform ? `Passkey (${navigator.platform})` : "Passkey" });
  };

  if (receipt) {
    return (
      <div className="page inner">
        <Nav />
        <main className="narrow">
          <section className="card-cream">
            <h1>Your account has been deleted</h1>
            <p>Your name, contacts, consents, sessions, sign-in history and passkeys were erased, and this device’s Promise Graph was cleared.</p>
            <p>Deletion receipt: <code>{receipt}</code>. It contains no personal data. Keep it if you want to reference this request.</p>
            <Link to="/" className="btn-wine">Back to home</Link>
          </section>
        </main>
      </div>
    );
  }

  return (
    <div className="page inner">
      <Nav />
      <main className="privacy">
        <header className="page-head">
          <h1>Privacy &amp; security</h1>
          <p>Everything LifeThread holds about you, and every control over it.</p>
        </header>
        {flash && <p className="alert ok">{flash}</p>}
        {msg && <p className={`alert ${msg.kind}`} role={msg.kind === "error" ? "alert" : "status"}>{msg.text}</p>}

        {reauth && (
          <section className="card-cream reauth" aria-live="polite">
            <h2>Confirm it’s you</h2>
            <p>This change needs a fresh confirmation. We’ll send a code to your primary contact.</p>
            {!reauth.sentTo ? (
              <div className="row"><button className="btn-wine" onClick={() => void sendReauth()}>Send code</button><button className="btn-plain" onClick={() => setReauth(null)}>Cancel</button></div>
            ) : (
              <form className="row" onSubmit={(e) => { e.preventDefault(); void confirmReauth(); }}>
                <label className="field code small"><span className="sr-only">Code</span>
                  <input value={reCode} onChange={(e) => setReCode(e.target.value.replace(/\D/g, "").slice(0, 6))} inputMode="numeric" autoComplete="one-time-code" placeholder="6-digit code" autoFocus />
                </label>
                <button className="btn-wine" disabled={reCode.length !== 6}>Confirm</button>
                <span className="muted">Sent to {reauth.sentTo}</span> <DevCode />
              </form>
            )}
          </section>
        )}

        {!me ? <p className="muted on-dark">Loading…</p> : (
          <div className="pgrid">
            <section className="card-cream">
              <h2>Your profile</h2>
              <p className="muted">This is the only personal detail besides your contacts that we store.</p>
              <form className="row" onSubmit={(e) => { e.preventDefault(); void act(async () => { await patch("/api/me", { name }); await refresh(); }, "Name updated."); }}>
                <label className="field small grow"><span className="sr-only">Name</span><input value={name} onChange={(e) => setName(e.target.value)} maxLength={60} /></label>
                <button className="btn-wine" disabled={!name.trim() || name === me.account.name}>Save</button>
              </form>
              <p className="tiny muted">Account created {when(me.account.created_at)}. Last changed {when(me.account.updated_at)}</p>
            </section>

            <section className="card-cream">
              <h2>Contacts</h2>
              <p className="muted">Used only to sign you in and send security alerts. Encrypted in our database.</p>
              <ul className="list">
                {me.contacts.map((c) => (
                  <li key={c.id}>
                    <span className="mono">{reveal[c.id] ? c.value : maskValue(c.kind, c.value)}</span>
                    {c.primary && <span className="pill">Primary</span>}
                    <span className="actions">
                      <button className="link" onClick={() => setReveal((r) => ({ ...r, [c.id]: !r[c.id] }))}>{reveal[c.id] ? "Hide" : "Show"}</button>
                      {!c.primary && <button className="link" onClick={() => void act(() => post(`/api/me/contacts/${c.id}/primary`), "Primary contact changed.")}>Make primary</button>}
                      {me.contacts.length > 1 && <button className="link danger" onClick={() => void act(() => del(`/api/me/contacts/${c.id}`), "Contact removed.")}>Remove</button>}
                    </span>
                  </li>
                ))}
              </ul>
              {!codeSentTo ? (
                <form className="row" onSubmit={(e) => { e.preventDefault(); void act(async () => {
                  const r = await post<{ to: string; dev_code?: string }>("/api/me/contacts/request", { contact: newContact });
                  setCodeSentTo(r.to); showDevCode(r.dev_code ?? null);
                }); }}>
                  <label className="field small grow"><span className="sr-only">New email or mobile</span><input value={newContact} onChange={(e) => setNewContact(e.target.value)} placeholder="Add a backup email or mobile" /></label>
                  <button className="btn-plain" disabled={!newContact.trim()}>Verify</button>
                </form>
              ) : (
                <form className="row" onSubmit={(e) => { e.preventDefault(); void act(async () => {
                  await post("/api/me/contacts/verify", { contact: newContact, code: newCode });
                  setCodeSentTo(""); setNewContact(""); setNewCode(""); showDevCode(null);
                }, "Contact added."); }}>
                  <label className="field small"><span className="sr-only">Code</span><input value={newCode} onChange={(e) => setNewCode(e.target.value.replace(/\D/g, "").slice(0, 6))} inputMode="numeric" autoComplete="one-time-code" placeholder="Code" /></label>
                  <button className="btn-wine" disabled={newCode.length !== 6}>Add</button>
                  <span className="muted">Sent to {codeSentTo}</span> <DevCode />
                </form>
              )}
              <p className="tiny muted">A backup contact lets you recover your account if you lose access to the first one.</p>
            </section>

            <section className="card-cream">
              <h2>Sign-in methods</h2>
              <h3>One-time codes</h3>
              <p className="muted">Always on, sent to your contacts. Codes expire in 5 minutes and stop working after 5 wrong tries.</p>
              <h3>Passkeys</h3>
              <ul className="list">
                {me.passkeys.length === 0 && <li className="muted">No passkeys yet.</li>}
                {me.passkeys.map((p) => (
                  <li key={p.full_id}>
                    <span>{p.label}</span>
                    <span className="tiny muted">added {when(p.created_at)}{p.last_used ? `, used ${when(p.last_used)}` : ""}</span>
                    <span className="actions"><button className="link danger" onClick={() => void act(() => del(`/api/me/passkeys/${encodeURIComponent(p.full_id)}`), "Passkey removed.")}>Remove</button></span>
                  </li>
                ))}
              </ul>
              <button className="btn-plain" onClick={() => void act(addPasskey, "Passkey added. You can now sign in with your fingerprint, face or device PIN.")}>Add a passkey</button>
              <h3>Password <span className="tiny muted">(optional)</span></h3>
              <form className="row" onSubmit={(e) => { e.preventDefault(); void act(async () => { await put("/api/me/password", { password: pw }); setPw(""); }, "Password saved. Other sessions were signed out."); }}>
                <label className="field small grow"><span className="sr-only">New password</span><input type="password" value={pw} onChange={(e) => setPw(e.target.value)} placeholder={me.account.password_set ? "Set a new password" : "Set a password (10+ characters)"} autoComplete="new-password" maxLength={128} /></label>
                <button className="btn-plain" disabled={pw.length < 10}>Save</button>
                {me.account.password_set && <button type="button" className="link danger" onClick={() => void act(() => del("/api/me/password"), "Password removed.")}>Remove</button>}
              </form>
            </section>

            <section className="card-cream">
              <h2>Consents</h2>
              <ul className="list">
                {Object.entries(me.consents.current).map(([k, v]) => (
                  <li key={k}>
                    <span>{PURPOSE[k] ?? k}</span>
                    <span className="tiny muted">v{v.version}, {v.granted ? "given" : "not given"} {when(v.at)}</span>
                    {k === "marketing" && (
                      <span className="actions">
                        <label className="switch">
                          <input type="checkbox" checked={v.granted} onChange={(e) => void act(() => put("/api/me/consents/marketing", { granted: e.target.checked }), e.target.checked ? "Thanks, you'll get occasional updates." : "Done. No more updates.")} />
                          <span aria-hidden /> <span className="sr-only">Product updates</span>
                        </label>
                      </span>
                    )}
                  </li>
                ))}
              </ul>
              <details>
                <summary>Full consent history ({me.consents.history.length})</summary>
                <ul className="history">{me.consents.history.map((h, i) => <li key={i}>{when(h.at)}: {PURPOSE[h.purpose] ?? h.purpose} v{h.version}: {h.granted ? "given" : "withdrawn / not given"}</li>)}</ul>
              </details>
              <p className="tiny muted">The Terms and Privacy Notice are needed to run an account; to withdraw them, delete your account below.</p>
            </section>

            {ledger && (
              <section className="card-cream ledger" aria-labelledby="ledger-h">
                <h2 id="ledger-h">Consent ledger</h2>
                <p className="small">Every consent you've given us and every time your data went somewhere because you asked, in order.
                  Withdrawing is as easy as agreeing was.</p>
                <p className={`small ${ledger.intact ? "ok-text" : "error-text"}`}>
                  {ledger.intact ? "Checked: each entry is chained to the one before it, and none has been changed or removed."
                    : "Warning: this ledger doesn't match its checks. An entry was changed or removed. Please contact us."}
                </p>
                <label className="check">
                  <input type="checkbox" checked={metrics} onChange={(e) => {
                    const on = e.target.checked;
                    void act(async () => { await setMetrics(on, true); setMetricsState(on); },
                      on ? "Thank you. Anonymous counts are on for this browser." : "Anonymous counts are off.");
                  }} />
                  <span><b>Help the pilot with anonymous counts</b> (optional). This browser sends only the name of a step, like
                    "Bridge opened". The server keeps a daily count per step and nothing else: no account, device or IP address.</span>
                </label>
                <ol className="ledger-list">
                  {[...ledger.entries].reverse().map((e) => (
                    <li key={e.seq}>
                      <span className={`pill ${e.action === "withdrawn" ? "plain" : "held"}`}>{e.action === "recorded" ? "Used" : e.action === "given" ? "Given" : "Withdrawn"}</span>
                      <div>
                        <b>{e.title}</b>
                        <p className="tiny muted">{when(e.at)}. To: {e.recipient}. Notice {e.notice_version}.</p>
                        <p className="tiny">Data: {e.data.join("; ")}</p>
                      </div>
                    </li>
                  ))}
                </ol>
              </section>
            )}

            <section className="card-cream">
              <h2>Where you’re signed in</h2>
              <ul className="list">
                {me.sessions.map((s) => (
                  <li key={s.id}>
                    <span>{s.device}{s.current && <span className="pill">This device</span>}</span>
                    <span className="tiny muted">{s.method}, network {s.network}, active {when(s.last_active)}</span>
                    {!s.current && <span className="actions"><button className="link danger" onClick={() => void act(() => del(`/api/me/sessions/${s.id}`), "Signed out.")}>Sign out</button></span>}
                  </li>
                ))}
              </ul>
              {me.sessions.length > 1 && <button className="btn-plain" onClick={() => void act(() => post("/api/me/sessions/revoke-others"), "All other sessions signed out.")}>Sign out everywhere else</button>}
              <details>
                <summary>Recent sign-ins (kept {String(me.retention.sign_in_history_days)} days)</summary>
                <ul className="history">{me.sign_in_history.map((e, i) => <li key={i}>{when(e.at)}: {e.method}, {e.device}, network {e.network}</li>)}</ul>
              </details>
              <p className="tiny muted">We keep only the first part of an IP address and a browser/OS label: enough to spot an unfamiliar sign-in. You get an alert for every new sign-in.</p>
            </section>

            <section className="card-cream">
              <h2>Your data</h2>
              <ul className="plain">
                {me.not_held_by_us.map((t) => <li key={t}>✓ {t}</li>)}
              </ul>
              <div className="row wrap">
                <button className="btn-wine" onClick={() => void act(exportAll, "Download started.")}>Download my data (JSON)</button>
                <button className="btn-plain" onClick={() => { localStorage.removeItem(storeKey(session?.user_id)); setMsg({ kind: "ok", text: "This device's Promise Graph was cleared." }); }}>Clear this device</button>
              </div>
              <details>
                <summary>View everything we hold</summary>
                <pre className="json">{JSON.stringify({ ...me, passkeys: me.passkeys.map(({ full_id: _f, ...p }) => p) }, null, 2)}</pre>
              </details>
            </section>

            <section className="card-cream">
              <h2>Voice notes on this device</h2>
              <p className="small">Family voice notes are saved only in this browser. LifeThread's server never receives them.</p>
              {notes.length === 0 ? <p className="small muted">None saved.</p> : (
                <ul className="plain notes-admin">
                  {notes.map((n) => (
                    <li key={n.id} className="row between">
                      <span>{n.contributor} ({n.relationship}), {Math.round(n.seconds)}s, {new Date(n.created_at).toLocaleDateString("en-IN")}
                        <span className="tiny muted">. Consent recorded {new Date(n.consent.at).toLocaleString("en-IN")}</span></span>
                      <button className="btn-plain sm" onClick={async () => { await deleteNote(n.id); loadNotes(); }}>Delete</button>
                    </li>
                  ))}
                </ul>
              )}
              {notes.length > 0 && (
                <button className="btn-plain" onClick={async () => {
                  const n = await deleteAllNotes(deviceKey); loadNotes();
                  setMsg({ kind: "ok", text: `${n} voice note${n === 1 ? "" : "s"} deleted from this device.` });
                }}>Delete all voice notes</button>
              )}
            </section>

            <section className="card-cream danger-zone">
              <h2>Delete my account</h2>
              <p>This erases your name, contacts, consents, sessions, sign-in history and passkeys immediately, and clears this device’s graph and voice notes. It can’t be undone.</p>
              <form className="row" onSubmit={(e) => { e.preventDefault(); void act(async () => {
                const r = await post<{ receipt: string }>("/api/me/delete", { confirm: confirmText });
                localStorage.removeItem(storeKey(session?.user_id));
                await deleteAllNotes(deviceKey);
                setReceipt(r.receipt);
                await refresh();
              }); }}>
                <label className="field small"><span className="sr-only">Type DELETE to confirm</span><input value={confirmText} onChange={(e) => setConfirmText(e.target.value)} placeholder="Type DELETE" /></label>
                <button className="btn-danger" disabled={confirmText !== "DELETE"}>Delete account</button>
              </form>
            </section>
          </div>
        )}
      </main>
      <Footer />
    </div>
  );
}
