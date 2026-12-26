import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { FaChevronLeft, FaChevronRight, FaDesktop, FaExternalLinkAlt, FaMobileAlt, FaPause, FaPlay, FaTabletAlt } from "react-icons/fa";
import { MdDevices } from "react-icons/md";
import { Footer, Nav } from "../components/Nav";
import { Link } from "../lib/router";

/** A guided walkthrough of the live prototype, shown inside phone, tablet and laptop frames. No account needed. */

const STEPS = [
  { title: "Start with a story", url: "/app?demo&cards&focus=story",
    text: "Type or speak who relies on you, in English, Hindi or Hinglish. Ritika's story is already typed in for this demo." },
  { title: "Confirm every card", url: "/app?demo&cards&focus=cards",
    text: "Each card shows the exact words it came from. Missing amounts are left for you to fill in. Nothing is saved until you confirm it." },
  { title: "See the Promise Graph", url: "/app?demo&focus=graph",
    text: "Ritika at the centre, the people and promises around her. The bright part of each line is what is already held." },
  { title: "Read the Continuity Mirror", url: "/app?demo&focus=mirror",
    text: "How much of what people rely on her for would carry on. A fixed, published formula calculates it, not AI." },
  { title: "Try a job switch", url: "/app?demo&switch&focus=mirror",
    text: "Employer cover usually ends when you change jobs. Here is what that does to the same promises." },
  { title: "Open Promise Stories", url: "/stories?demo",
    text: "One short story per promise, made from the graph. Each one says whether that promise is held." },
  { title: "Play a story", url: "/stories?demo&play=0",
    text: "Tap any number to see where it came from. The numbers are optional, and you can pause or stop at any point." },
  { title: "Cross the Protection Bridge", url: "/bridge?demo",
    text: "What her own map suggests looking for, kinds of term cover in plain words, and a Share pack she fills herself. No quotes, no \"best plan\"." },
  { title: "Talk with a Care Circle", url: "/circle?demo",
    text: "Friends keep each other company with small pacts and kind notes. A circle never sees amounts, maps or purchases." },
  { title: "Sign up with very little", url: "/auth?tab=signup",
    text: "Only a name and a verified email or mobile number. No salary, loan or health questions, and no pre-ticked boxes." },
];

type DeviceId = "phone" | "tablet" | "laptop";
const DEVICES: Record<DeviceId, { label: string; w: number; h: number; icon: JSX.Element }> = {
  phone: { label: "Phone", w: 390, h: 844, icon: <FaMobileAlt aria-hidden /> },
  tablet: { label: "Tablet", w: 820, h: 1180, icon: <FaTabletAlt aria-hidden /> },
  laptop: { label: "Laptop", w: 1440, h: 900, icon: <FaDesktop aria-hidden /> },
};
type View = DeviceId | "all";
const AUTO_MS = 9000;

export function Demo() {
  const [step, setStep] = useState(0);
  const [view, setView] = useState<View>(() => (window.matchMedia("(max-width: 700px)").matches ? "phone" : "all"));
  const [playing, setPlaying] = useState(false);
  const stage = useRef<HTMLDivElement>(null);
  const [box, setBox] = useState({ w: 900, h: 600 });

  useLayoutEffect(() => {
    const el = stage.current;
    if (!el) return;
    const measure = () => setBox({ w: el.clientWidth - 24, h: Math.max(380, Math.min(window.innerHeight - 190, 820)) });
    measure();
    const ro = new ResizeObserver(measure);
    ro.observe(el);
    window.addEventListener("resize", measure);
    return () => { ro.disconnect(); window.removeEventListener("resize", measure); };
  }, []);

  useEffect(() => {
    if (!playing) return;
    const id = window.setTimeout(() => {
      if (step < STEPS.length - 1) setStep(step + 1); else setPlaying(false);
    }, AUTO_MS);
    return () => window.clearTimeout(id);
  }, [playing, step]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.target as HTMLElement).closest("input, textarea, select")) return;
      if (e.key === "ArrowRight") setStep((s) => Math.min(s + 1, STEPS.length - 1));
      if (e.key === "ArrowLeft") setStep((s) => Math.max(s - 1, 0));
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const s = STEPS[step];
  const ids: DeviceId[] = view === "all" ? ["laptop", "tablet", "phone"] : [view];
  // fit every visible device into the stage at one shared height, then shrink together if too wide
  const gap = 28;
  const labelH = 30;
  let scale = Math.min(...ids.map((d) => (box.h - labelH) / DEVICES[d].h));
  const totalW = ids.reduce((a, d) => a + DEVICES[d].w * scale, 0) + gap * (ids.length - 1);
  if (totalW > box.w) scale *= box.w / totalW;
  scale = Math.min(scale, 1);

  return (
    <div className="page inner demo-page">
      <Nav />
      <div className="toolbar">
        <div>
          <h1>See LifeThread on every device</h1>
          <p>A guided walkthrough of the working prototype with Ritika, an illustrative sample. No account needed.</p>
        </div>
        <Link to="/app?demo" className="btn-gold sm">Explore the demo yourself</Link>
      </div>

      <main className="demo-main">
        <aside className="demo-steps" aria-label="Walkthrough steps">
          <ol>
            {STEPS.map((x, i) => (
              <li key={x.title}>
                <button className={i === step ? "on" : ""} aria-current={i === step ? "step" : undefined}
                  onClick={() => { setStep(i); setPlaying(false); }}>
                  <span className="num">{i + 1}</span>
                  <span className="t">{x.title}</span>
                </button>
              </li>
            ))}
          </ol>
        </aside>

        <section className="demo-stage-wrap" aria-live="polite">
          <div className="demo-controls">
            <div className="seg" role="tablist" aria-label="Device">
              {(["phone", "tablet", "laptop"] as DeviceId[]).map((d) => (
                <button key={d} role="tab" aria-selected={view === d} className={view === d ? "on" : ""} onClick={() => setView(d)}>
                  {DEVICES[d].icon} {DEVICES[d].label}
                </button>
              ))}
              <button role="tab" aria-selected={view === "all"} className={view === "all" ? "on" : ""} onClick={() => setView("all")}>
                <MdDevices aria-hidden /> All
              </button>
            </div>
            <div className="row">
              <button className="icon-btn light" onClick={() => setStep(Math.max(step - 1, 0))} disabled={step === 0} aria-label="Previous step"><FaChevronLeft /></button>
              <button className="btn-outline sm" onClick={() => setPlaying((p) => !p)}>
                {playing ? <><FaPause aria-hidden /> Pause</> : <><FaPlay aria-hidden /> Play walkthrough</>}
              </button>
              <button className="icon-btn light" onClick={() => setStep(Math.min(step + 1, STEPS.length - 1))} disabled={step === STEPS.length - 1} aria-label="Next step"><FaChevronRight /></button>
            </div>
          </div>

          <div className="demo-caption">
            <span className="kicker">Step {step + 1} of {STEPS.length}</span>
            <h2>{s.title}</h2>
            <p>{s.text}</p>
            <a href={s.url} className="open-full">Open this step full size <FaExternalLinkAlt aria-hidden /></a>
            {playing && <span className="auto-bar" key={step} style={{ animationDuration: `${AUTO_MS}ms` }} aria-hidden />}
          </div>

          <div className="demo-stage" ref={stage} style={{ height: Math.max(...ids.map((d) => DEVICES[d].h * scale)) + labelH + 8 }}>
            {ids.map((d) => (
              <DeviceFrame key={d} device={d} src={s.url} scale={scale} />
            ))}
          </div>
          <p className="tiny demo-note">These are the real pages, running live. You can scroll and tap inside each device.</p>
        </section>
      </main>
      <Footer />
    </div>
  );
}

function DeviceFrame({ device, src, scale }: { device: DeviceId; src: string; scale: number }) {
  const d = DEVICES[device];
  return (
    <figure className={`device ${device}`}>
      <div className="device-shell" style={{ width: d.w * scale, height: d.h * scale }}>
        <iframe
          key={src}
          src={src}
          title={`${d.label} view: ${src}`}
          loading="lazy"
          style={{ width: d.w, height: d.h, transform: `scale(${scale})` }}
        />
      </div>
      <figcaption>{d.icon} {d.label} ({d.w} × {d.h})</figcaption>
    </figure>
  );
}
