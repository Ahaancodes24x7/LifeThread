/** Demo mode: a sample persona anyone can explore without an account. It never touches a visitor's own data. */
export const DEMO_KEY = "lifethread.graph.v1:demo";

export const isDemo = () => new URLSearchParams(window.location.search).has("demo");

/** True when the page is shown inside the device walkthrough's frames. */
export const isEmbedded = () => {
  try { return window.self !== window.top; } catch { return true; }
};

/** Scrolls this window (never the parent page) to a section and briefly highlights it. */
export function spotlight(id: string | null) {
  if (!id) return;
  const el = document.getElementById(id);
  if (!el) return;
  window.scrollTo({ top: el.getBoundingClientRect().top + window.scrollY - 16, behavior: "smooth" });
  el.classList.remove("spotlight");
  void el.offsetWidth; // restart the animation
  el.classList.add("spotlight");
}
