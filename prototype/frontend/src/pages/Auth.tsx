import { useEffect, useState, type FormEvent } from "react";
import { browserSupportsWebAuthn, startAuthentication } from "@simplewebauthn/browser";
import { FaFileSignature, FaKey, FaLock, FaRegEnvelope } from "react-icons/fa";
import { FiArrowRight, FiEye, FiEyeOff } from "react-icons/fi";
import { MdOutlineVerifiedUser } from "react-icons/md";
import { AuthArt } from "../components/Art";
import { Brand } from "../components/Brand";
import { DevCode } from "../components/Nav";
import { ApiError, post } from "../lib/http";
import { Link, navigate, useLocation } from "../lib/router";
import { setFlash, useSession } from "../lib/session";

type Tab = "login" | "signup";
type Step = "start" | "code" | "profile" | "password" | "recover";
interface Sent { sent: boolean; to: string; expires_in: number; resend_in: number; dev_code?: string }
interface Verified { status: "signed_in" | "needs_profile"; ticket?: string; contact?: string; recovered?: boolean }

const looksLikeContact = (v: string) =>
  /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(v.trim()) || /^(\+?91|0)?[6-9]\d{9}$/.test(v.replace(/[\s\-()]/g, ""));

export function Auth() {
  const { search } = useLocation();
  const { refresh, showDevCode } = useSession();
  const [tab, setTab] = useState<Tab>(search.get("tab") === "signup" ? "signup" : "login");
  const [step, setStep] = useState<Step>("start");
  const [purpose, setPurpose] = useState<"auth" | "recovery">("auth");
  const [contact, setContact] = useState("");
  const [name, setName] = useState("");
  const [terms, setTerms] = useState(false);
  const [privacy, setPrivacy] = useState(false);
  const [marketing, setMarketing] = useState(false);
  const [remember, setRemember] = useState(false);
  const [code, setCode] = useState("");
  const [password, setPassword] = useState("");
  const [showPw, setShowPw] = useState(false);
  const [ticket, setTicket] = useState("");
  const [sentTo, setSentTo] = useState("");
  const [resendIn, setResendIn] = useState(0);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [info, setInfo] = useState("");
  const next = search.get("next") || "/app";
  const https = window.location.protocol === "https:";

  useEffect(() => {
    if (resendIn <= 0) return;
    const t = setTimeout(() => setResendIn((s) => s - 1), 1000);
    return () => clearTimeout(t);
  }, [resendIn]);

  const run = async (fn: () => Promise<void>) => {
    setBusy(true); setError(""); setInfo("");
    try { await fn(); } catch (e) {
      const err = e as ApiError;
      setError(err.message);
      if (err.retryAfter) setResendIn(err.retryAfter);
    } finally { setBusy(false); }
  };

  const switchTab = (t: Tab) => { setTab(t); setStep("start"); setError(""); setInfo(""); setCode(""); };

  const sendCode = (p: "auth" | "recovery") => run(async () => {
    const r = await post<Sent>("/api/auth/otp/request", { contact, purpose: p });
    setPurpose(p); setSentTo(r.to); setResendIn(r.resend_in); setCode(""); setStep("code");
    showDevCode(r.dev_code ?? null);
  });

  const finish = async (msg?: string) => {
    showDevCode(null);
    await refresh();
    setFlash(msg ?? null);
    navigate(next, true);
  };

  const createAccount = async (t: string) => {
    const r = await post<{ created: boolean }>("/api/auth/signup", {
      ticket: t, name, accept_terms: terms, accept_privacy: privacy, marketing, remember,
    });
    await finish(r.created ? "Welcome to LifeThread. Your account holds only your name and verified contact." : "Welcome back. This contact already had an account.");
  };

  const verify = (e: FormEvent) => {
    e.preventDefault();
    void run(async () => {
      const r = await post<Verified>("/api/auth/otp/verify", { contact, code, purpose, remember });
      if (r.status === "signed_in") {
        await finish(r.recovered ? "Recovered. Every other session has been signed out." : undefined);
      } else if (tab === "signup" && name && terms && privacy) {
        await createAccount(r.ticket!);
      } else {
        setTicket(r.ticket!); setStep("profile");
        setInfo(`${r.contact} is verified. There's no account for it yet, so add your name to create one.`);
      }
    });
  };

  const passkey = () => run(async () => {
    if (!browserSupportsWebAuthn()) throw new ApiError(0, "This browser doesn't support passkeys.");
    const { flow, options } = await post<{ flow: string; options: never }>("/api/auth/passkey/login/options");
    let credential;
    try {
      credential = await startAuthentication({ optionsJSON: options });
    } catch {
      throw new ApiError(0, "Passkey sign-in was cancelled.");
    }
    await post("/api/auth/passkey/login/verify", { flow, credential, remember });
    await finish();
  });

  const consentBoxes = (
    <fieldset className="consents">
      <legend className="sr-only">Consent</legend>
      <label className="check">
        <input type="checkbox" checked={terms} onChange={(e) => setTerms(e.target.checked)} required />
        <span>I accept the <Link to="/legal/terms">Terms of Use</Link>. <em>(required)</em></span>
      </label>
      <label className="check">
        <input type="checkbox" checked={privacy} onChange={(e) => setPrivacy(e.target.checked)} required />
        <span>I have read the <Link to="/legal/privacy">Privacy Notice</Link> and agree to my name and contact being processed to run my account. <em>(required)</em></span>
      </label>
      <label className="check">
        <input type="checkbox" checked={marketing} onChange={(e) => setMarketing(e.target.checked)} />
        <span>Send me occasional product updates. <em>(optional, change any time)</em></span>
      </label>
    </fieldset>
  );

  const nameField = (
    <label className="field">
      <span className="sr-only">Your name</span>
      <span className="fi" aria-hidden><FaFileSignature /></span>
      <input value={name} onChange={(e) => setName(e.target.value)} placeholder="Your name" autoComplete="name" maxLength={60} required />
    </label>
  );

  const contactField = (
    <label className="field">
      <span className="sr-only">Email or mobile number</span>
      <span className="fi" aria-hidden><FaRegEnvelope /></span>
      <input value={contact} onChange={(e) => setContact(e.target.value)} placeholder="Email or mobile number"
        autoComplete="username" inputMode="email" maxLength={254} required />
    </label>
  );

  const rememberBox = (
    <label className="check inline">
      <input type="checkbox" checked={remember} onChange={(e) => setRemember(e.target.checked)} />
      <span>Keep me signed in on this device</span>
    </label>
  );

  return (
    <div className="page auth-page">
      <div className="auth-left">
        <Brand />
        <h1>A Safe Space for <em>Your Promises</em></h1>
        <p className="lead">Map your responsibilities, explore your protection, and keep your journey private and secure.</p>
        <AuthArt />
        <ul className="badges">
          <li><FaLock aria-hidden /><span>Your Data,<br />Your Control</span></li>
          <li><MdOutlineVerifiedUser aria-hidden /><span>Contact details<br />encrypted at rest</span></li>
          <li><FaFileSignature aria-hidden /><span>No Unauthorised<br />Sharing</span></li>
        </ul>
      </div>

      <main className="auth-card" aria-live="polite">
        <div className="tabs" role="tablist" aria-label="Log in or sign up">
          <button role="tab" aria-selected={tab === "login"} className={tab === "login" ? "on" : ""} onClick={() => switchTab("login")}>Log In</button>
          <button role="tab" aria-selected={tab === "signup"} className={tab === "signup" ? "on" : ""} onClick={() => switchTab("signup")}>Sign Up</button>
        </div>

        {step === "start" && tab === "login" && (
          <form onSubmit={(e) => { e.preventDefault(); void sendCode("auth"); }}>
            <h2>Welcome Back</h2>
            <p className="sub">Continue your LifeThread journey. We’ll send a one-time code, so no password is needed.</p>
            {contactField}
            <div className="row-between">{rememberBox}<button type="button" className="link" onClick={() => { setStep("recover"); setError(""); }}>Can’t sign in?</button></div>
            <button className="btn-wine" disabled={busy || !looksLikeContact(contact)}>{busy ? "Sending…" : <>Send code <FiArrowRight aria-hidden /></>}</button>
            <div className="or"><span>or continue with</span></div>
            <div className="alt-row">
              <button type="button" className="btn-alt" onClick={() => void passkey()} disabled={busy}><FaKey aria-hidden /> Passkey</button>
              <button type="button" className="btn-alt" onClick={() => { setStep("password"); setError(""); }} disabled={busy}><FaLock aria-hidden /> Password</button>
            </div>
          </form>
        )}

        {step === "start" && tab === "signup" && (
          <form onSubmit={(e) => { e.preventDefault(); void sendCode("auth"); }}>
            <h2>Create your account</h2>
            <p className="sub">Just your name and one contact we can verify. Nothing about money or health.</p>
            {nameField}
            {contactField}
            {consentBoxes}
            {rememberBox}
            <button className="btn-wine" disabled={busy || !name.trim() || !looksLikeContact(contact) || !terms || !privacy}>
              {busy ? "Sending…" : <>Verify &amp; continue <FiArrowRight aria-hidden /></>}
            </button>
          </form>
        )}

        {step === "code" && (
          <form onSubmit={verify}>
            <h2>Enter your code</h2>
            <p className="sub">We sent a 6-digit code to <b>{sentTo}</b>. It expires in 5 minutes. <DevCode /></p>
            <label className="field code">
              <span className="sr-only">6-digit code</span>
              <input value={code} onChange={(e) => setCode(e.target.value.replace(/\D/g, "").slice(0, 6))} inputMode="numeric"
                autoComplete="one-time-code" pattern="\d{6}" placeholder="••••••" autoFocus required />
            </label>
            <button className="btn-wine" disabled={busy || code.length !== 6}>{busy ? "Checking…" : <>Continue <FiArrowRight aria-hidden /></>}</button>
            <div className="row-between">
              <button type="button" className="link" onClick={() => setStep(purpose === "recovery" ? "recover" : "start")}>Change contact</button>
              <button type="button" className="link" disabled={resendIn > 0 || busy} onClick={() => void sendCode(purpose)}>
                {resendIn > 0 ? `Resend in ${resendIn}s` : "Resend code"}
              </button>
            </div>
            <p className="hint">LifeThread will never call or message you asking for this code.</p>
          </form>
        )}

        {step === "profile" && (
          <form onSubmit={(e) => { e.preventDefault(); void run(() => createAccount(ticket)); }}>
            <h2>One last step</h2>
            {nameField}
            {consentBoxes}
            <button className="btn-wine" disabled={busy || !name.trim() || !terms || !privacy}>{busy ? "Creating…" : "Create account"}</button>
          </form>
        )}

        {step === "password" && (
          <form onSubmit={(e) => { e.preventDefault(); void run(async () => { await post("/api/auth/password/login", { contact, password, remember }); await finish(); }); }}>
            <h2>Sign in with password</h2>
            <p className="sub">Only if you set one in Privacy &amp; security. A one-time code always works too.</p>
            {contactField}
            <label className="field">
              <span className="sr-only">Password</span>
              <span className="fi" aria-hidden><FaLock /></span>
              <input type={showPw ? "text" : "password"} value={password} onChange={(e) => setPassword(e.target.value)}
                placeholder="Password" autoComplete="current-password" maxLength={128} required />
              <button type="button" className="eye" onClick={() => setShowPw((v) => !v)} aria-label={showPw ? "Hide password" : "Show password"}>
                {showPw ? <FiEyeOff /> : <FiEye />}
              </button>
            </label>
            <div className="row-between">{rememberBox}<button type="button" className="link" onClick={() => setStep("start")}>Use a code instead</button></div>
            <button className="btn-wine" disabled={busy || !looksLikeContact(contact) || !password}>{busy ? "Signing in…" : <>Log In <FiArrowRight aria-hidden /></>}</button>
          </form>
        )}

        {step === "recover" && (
          <form onSubmit={(e) => { e.preventDefault(); void sendCode("recovery"); }}>
            <h2>Recover your account</h2>
            <p className="sub">Enter any email or mobile number verified on your account. After you confirm the code, every other device is signed out.</p>
            {contactField}
            <button className="btn-wine" disabled={busy || !looksLikeContact(contact)}>{busy ? "Sending…" : "Send recovery code"}</button>
            <button type="button" className="link" onClick={() => setStep("start")}>Back to log in</button>
          </form>
        )}

        {error && <p className="alert error" role="alert">{error}</p>}
        {info && <p className="alert info">{info}</p>}

        <div className="trust">
          <MdOutlineVerifiedUser aria-hidden />
          <p>
            We collect only your name and a verified contact. Contact details are encrypted in our database, and your Promise Graph stays on this device.
            <br />
            {https
              ? <span>This connection is encrypted (HTTPS).</span>
              : <span className="warn">Local prototype: this connection isn’t HTTPS, so don’t enter real details on a shared network.</span>}
          </p>
        </div>
      </main>
    </div>
  );
}
