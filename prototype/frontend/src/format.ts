/** Indian-style money: ₹19.1 lakh, ₹1.2 crore, ₹12,000. */
export function inr(n: number): string {
  const a = Math.abs(n);
  if (a >= 1e7) return `₹${trim(n / 1e7)} crore`;
  if (a >= 1e5) return `₹${trim(n / 1e5)} lakh`;
  return `₹${Math.round(n).toLocaleString("en-IN")}`;
}

function trim(x: number): string {
  return x.toFixed(1).replace(/\.0$/, "");
}

export const pct = (f: number) => `${Math.round(f * 100)}%`;

export const uid = (p: string) => `${p}-${Math.random().toString(36).slice(2, 8)}`;
