import { FaBriefcase, FaFileAlt, FaGraduationCap, FaHome, FaLock, FaUserFriends } from "react-icons/fa";
import { MdHealthAndSafety } from "react-icons/md";

/** Glowing shield with an orbit ring, drawn in SVG, no external images. */
export function Shield({ lock = false }: { lock?: boolean }) {
  return (
    <svg viewBox="0 0 300 340" className="shield-svg" aria-hidden="true">
      <defs>
        <linearGradient id="sh-fill" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#B86AA8" stopOpacity="0.55" />
          <stop offset="1" stopColor="#5B1A4C" stopOpacity="0.35" />
        </linearGradient>
        <linearGradient id="sh-edge" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#F6C27A" />
          <stop offset="0.5" stopColor="#F08A6E" />
          <stop offset="1" stopColor="#E8648F" />
        </linearGradient>
        <filter id="glow" x="-50%" y="-50%" width="200%" height="200%">
          <feGaussianBlur stdDeviation="7" result="b" />
          <feMerge><feMergeNode in="b" /><feMergeNode in="SourceGraphic" /></feMerge>
        </filter>
        <linearGradient id="lock-g" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#FFD9A8" />
          <stop offset="1" stopColor="#E59A57" />
        </linearGradient>
      </defs>
      <ellipse cx="150" cy="200" rx="142" ry="44" fill="none" stroke="url(#sh-edge)" strokeWidth="4" opacity="0.55"
        transform="rotate(-12 150 200)" strokeDasharray="420 900" filter="url(#glow)" />
      <path d="M150 18 L262 62 C262 170 226 262 150 316 C74 262 38 170 38 62 Z" fill="url(#sh-fill)"
        stroke="url(#sh-edge)" strokeWidth="5" filter="url(#glow)" />
      <path d="M150 44 L238 78 C238 166 210 240 150 286 C90 240 62 166 62 78 Z" fill="none" stroke="#F6C27A" strokeOpacity="0.35" strokeWidth="2" />
      {lock && (
        <g>
          <path d="M126 168 v-18 a24 24 0 0 1 48 0 v18" fill="none" stroke="url(#lock-g)" strokeWidth="11" strokeLinecap="round" />
          <rect x="112" y="166" width="76" height="62" rx="12" fill="url(#lock-g)" />
          <circle cx="150" cy="191" r="8" fill="#7A3B2A" />
          <rect x="146" y="194" width="8" height="18" rx="3" fill="#7A3B2A" />
        </g>
      )}
      <ellipse cx="150" cy="200" rx="142" ry="44" fill="none" stroke="url(#sh-edge)" strokeWidth="4"
        transform="rotate(-12 150 200)" strokeDasharray="0 420 480 900" filter="url(#glow)" />
    </svg>
  );
}

export function HeroArt() {
  const cards = [
    { cls: "c1", icon: <FaUserFriends />, title: "Parents", sub: "₹12,000/mo" },
    { cls: "c2", icon: <FaGraduationCap />, title: "Aarav’s Fees", sub: "₹1.2 L/yr" },
    { cls: "c3", icon: <FaFileAlt />, title: "Education Loan", sub: "₹6 L (Co-borrowed)" },
    { cls: "c4", icon: <FaBriefcase />, title: "Employer Cover", sub: "(Till job switch)" },
  ];
  return (
    <div className="hero-art" role="img" aria-label="Illustration: a glowing shield surrounded by the promises it holds: parents, a sibling's fees, a co-borrowed loan and employer cover.">
      <div className="halo" />
      <Shield />
      <svg className="threads" viewBox="0 0 600 460" aria-hidden="true">
        <path d="M120 120 C 200 160, 240 200, 300 230 M480 110 C 400 160, 360 200, 300 230 M110 330 C 200 300, 240 260, 300 230 M490 330 C 400 300, 360 260, 300 230"
          fill="none" stroke="#F2B544" strokeOpacity="0.55" strokeWidth="2.5" />
      </svg>
      {cards.map((c) => (
        <div key={c.cls} className={`glass ${c.cls}`}>
          <span className="gi">{c.icon}</span>
          <b>{c.title}</b>
          <small>{c.sub}</small>
        </div>
      ))}
      <p className="art-note">Illustrative persona</p>
    </div>
  );
}

export function AuthArt() {
  return (
    <div className="auth-art" aria-hidden="true">
      <div className="halo" />
      <Shield lock />
      <span className="tile t1"><FaUserFriends /></span>
      <span className="tile t2"><FaGraduationCap /></span>
      <span className="tile t3"><FaHome /></span>
      <span className="tile t4"><MdHealthAndSafety /></span>
      <span className="sr-only"><FaLock /></span>
    </div>
  );
}

/** Small glowing shield for page headers, with the two people it protects. */
export function HeaderShield() {
  return (
    <div className="head-art" aria-hidden="true">
      <div className="halo" />
      <Shield />
      <span className="head-people"><FaUserFriends /></span>
    </div>
  );
}

/** Slow drifting light ribbons fixed behind every page. Purely decorative. */
export function Ribbons() {
  return (
    <svg className="ribbons" viewBox="0 0 1440 320" preserveAspectRatio="none" aria-hidden="true">
      <defs>
        <linearGradient id="rb" x1="0" x2="1">
          <stop offset="0" stopColor="#E8648F" stopOpacity="0" />
          <stop offset="0.35" stopColor="#E8648F" stopOpacity="0.5" />
          <stop offset="0.7" stopColor="#F08A6E" stopOpacity="0.35" />
          <stop offset="1" stopColor="#F2B544" stopOpacity="0" />
        </linearGradient>
      </defs>
      <g className="rb1"><path d="M0 220 C 300 120, 520 300, 820 210 S 1240 140, 1440 230" fill="none" stroke="url(#rb)" strokeWidth="2" /></g>
      <g className="rb2"><path d="M0 250 C 260 170, 560 320, 860 240 S 1260 180, 1440 260" fill="none" stroke="url(#rb)" strokeWidth="1.4" opacity="0.7" /></g>
      <g className="rb3"><path d="M0 280 C 340 210, 600 330, 900 270 S 1280 220, 1440 290 L1440 320 L0 320 Z" fill="#B83A7A" fillOpacity="0.08" /></g>
    </svg>
  );
}

export function Wave() {
  return (
    <svg className="wave" viewBox="0 0 1440 160" preserveAspectRatio="none" aria-hidden="true">
      <defs>
        <linearGradient id="wv" x1="0" x2="1">
          <stop offset="0" stopColor="#E8648F" stopOpacity="0.0" />
          <stop offset="0.3" stopColor="#E8648F" stopOpacity="0.55" />
          <stop offset="0.7" stopColor="#B83A7A" stopOpacity="0.5" />
          <stop offset="1" stopColor="#F08A6E" stopOpacity="0.15" />
        </linearGradient>
      </defs>
      <path d="M0 90 C 240 20, 420 150, 720 80 S 1200 30, 1440 100" fill="none" stroke="url(#wv)" strokeWidth="2.5" />
      <path d="M0 110 C 260 50, 460 160, 760 100 S 1220 60, 1440 120 L1440 160 L0 160 Z" fill="#B83A7A" fillOpacity="0.10" />
    </svg>
  );
}
