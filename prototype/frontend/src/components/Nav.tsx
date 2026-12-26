import { useState } from "react";
import { FiArrowUpRight, FiMenu, FiX } from "react-icons/fi";
import { Link, navigate, useLocation } from "../lib/router";
import { useSession } from "../lib/session";
import { Brand } from "./Brand";
import { isDemo, isEmbedded } from "../lib/demo";
import { useLang, useT } from "../lib/i18n";

export function Nav({ landing = false }: { landing?: boolean }) {
  const { session, logout } = useSession();
  const { path } = useLocation();
  const [open, setOpen] = useState(false);
  const t = useT();
  const { lang, setLang } = useLang();
  const links = landing
    ? [["#home", t("nav.home")], ["#how", t("nav.how")], ["/demo", t("nav.demo")], ["/bridge", t("nav.bridge")], ["/circle", t("nav.circle")], ["#about", t("nav.about")]]
    : [["/", t("nav.home")], ["/app", t("nav.prototype")], ["/stories", t("nav.stories")], ["/bridge", t("nav.bridge")],
       ["/circle", t("nav.circle")], ["/demo", t("nav.demo")],
       ...(session?.signed_in ? [["/privacy", t("nav.privacy")]] : [])];
  return (
    <header className={`nav ${open ? "open" : ""}`}>
      <Brand />
      <button className="nav-toggle" aria-expanded={open} aria-controls="main-nav" onClick={() => setOpen((o) => !o)}>
        {open ? <FiX aria-hidden /> : <FiMenu aria-hidden />} <span>{t("nav.menu")}</span>
      </button>
      <nav aria-label="Main" id="main-nav" onClick={() => setOpen(false)}>
        {links.map(([to, label]) => (
          <Link key={to + label} to={to} className={path === to || (landing && to === "#home") ? "active" : ""}>{label}</Link>
        ))}
      </nav>
      <div className="nav-right">
        <button className="lang-btn" lang={lang === "en" ? "hi" : "en"} aria-label={t("nav.lang_label")}
          onClick={() => setLang(lang === "en" ? "hi" : "en")}>{t("nav.lang")}</button>
        {session?.signed_in ? (
          <>
            <Link to="/privacy" className="who" aria-label="Privacy and security settings">
              <span className="avatar" aria-hidden>{(session.name ?? "?").slice(0, 1).toUpperCase()}</span>
              <span className="who-name">{session.name}</span>
            </Link>
            <button className="btn-ghost sm" onClick={async () => { await logout(); navigate("/"); }}>{t("nav.signout")}</button>
          </>
        ) : (
          path !== "/auth" && <Link to="/auth" className="btn-ghost sm">{t("nav.login")}</Link>
        )}
        {path !== "/app" && (
          <Link to="/app" className="btn-gold sm">{t("nav.try")} <FiArrowUpRight aria-hidden /></Link>
        )}
      </div>
    </header>
  );
}

/** Local test servers only: shows the code inline next to the field it belongs to. */
export function DevCode() {
  const { session, devCode } = useSession();
  if (!session?.dev || !devCode) return null;
  return <span className="dev-code" role="status">Test code: <code>{devCode}</code></span>;
}

export function Footer() {
  const t = useT();
  return (
    <footer className="footer" id="about">
      <div>
        <Brand />
        <p>{t("footer.text")}</p>
      </div>
      <nav aria-label="Legal">
        <Link to="/legal/privacy">{t("footer.privacy")}</Link>
        <Link to="/legal/terms">{t("footer.terms")}</Link>
        <Link to="/privacy">{t("footer.controls")}</Link>
      </nav>
    </footer>
  );
}

/** Shown on app pages opened in demo mode, so nobody mistakes the sample for their own data. */
export function DemoBanner() {
  if (!isDemo() || isEmbedded()) return null;
  return (
    <div className="demo-banner" role="status">
      <span><b>Demo mode.</b> You are looking at Ritika, an illustrative sample. Nothing you change here is saved to an account.</span>
      <span className="demo-banner-links">
        <Link to="/demo">Device walkthrough</Link>
        <Link to="/app">Start my own</Link>
      </span>
    </div>
  );
}

/** First focusable element on every page: jumps keyboard and screen-reader users past the navigation. */
export function SkipLink() {
  const t = useT();
  return (
    <a className="skip-link" href="#main" onClick={(e) => {
      e.preventDefault();
      const main = document.querySelector("main");
      if (!main) return;
      main.setAttribute("tabindex", "-1");
      main.focus();
      main.scrollIntoView();
    }}>{t("skip")}</a>
  );
}
