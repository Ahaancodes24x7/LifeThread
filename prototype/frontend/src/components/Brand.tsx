import { Link } from "../lib/router";

export function Logo({ size = 34 }: { size?: number }) {
  return (
    <svg width={size * 1.7} height={size} viewBox="0 0 68 40" aria-hidden="true">
      <defs>
        <linearGradient id="lt-logo" x1="0" x2="1" y1="0" y2="0">
          <stop offset="0" stopColor="#E8648F" />
          <stop offset="0.5" stopColor="#C9437E" />
          <stop offset="1" stopColor="#F08A6E" />
        </linearGradient>
      </defs>
      <path d="M34 20c-6-7.5-10.5-11-16-11a11 11 0 1 0 0 22c5.5 0 10-3.5 16-11zm0 0c6 7.5 10.5 11 16 11a11 11 0 1 0 0-22c-5.5 0-10 3.5-16 11z"
        fill="none" stroke="url(#lt-logo)" strokeWidth="6" strokeLinecap="round" />
    </svg>
  );
}

export function Brand({ to = "/" }: { to?: string }) {
  return (
    <Link to={to} className="brand" aria-label="LifeThread home">
      <Logo /> <span>LifeThread</span>
    </Link>
  );
}
