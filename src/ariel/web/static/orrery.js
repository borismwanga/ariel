// OrreryOS look for Ariel's pages: the palette (A strict mono · B blue · C mono + signal, each dark or light as
// the system is) and the host code in the headers. The defaults come from the server (/api/ui: ARIEL_PALETTE,
// ARIEL_HOST_CODE); a palette picked with the PAL button is kept in this browser only, and picking the server's
// palette again drops it. Loaded in <head>, so the page is drawn in the right palette from the start.
(() => {
  const KEY = "ariel.palette", ORDER = ["a", "b", "c"], root = document.documentElement;
  const saved = () => { try { return localStorage.getItem(KEY); } catch { return null; } };
  const store = (p) => { try { p ? localStorage.setItem(KEY, p) : localStorage.removeItem(KEY); } catch {} };
  let server = "a";

  function label() {
    for (const b of document.querySelectorAll("[data-palette-button]")) b.textContent = "PAL." + root.dataset.palette.toUpperCase();
  }
  function apply(p) {
    root.dataset.palette = ORDER.includes(p) ? p : "a";
    const bg = getComputedStyle(root).getPropertyValue("--o-bg").trim();
    if (bg) document.querySelector('meta[name="theme-color"]')?.setAttribute("content", bg);
    label();
  }

  apply(saved() || "a");
  // light mode follows the system (orrery.css): the theme colour is read again when it changes
  matchMedia("(prefers-color-scheme: light)").addEventListener("change", () => apply(root.dataset.palette));
  document.addEventListener("DOMContentLoaded", () => { apply(root.dataset.palette); label(); });
  fetch("/api/ui").then((r) => (r.ok ? r.json() : null)).then((ui) => {
    if (!ui) return;
    server = ui.palette;
    if (!saved()) apply(server);
    for (const el of document.querySelectorAll("[data-host]")) el.textContent = ui.host;
  }).catch(() => {});
  function choose(p) {
    store(p === server ? null : p);
    apply(p);
  }
  document.addEventListener("click", (e) => {
    if (!e.target.closest("[data-palette-button]")) return;
    choose(ORDER[(ORDER.indexOf(root.dataset.palette) + 1) % ORDER.length]);
  });
  // For the /palette command (commands.js).
  window.orrery = {
    palette: () => root.dataset.palette,
    setPalette: (p) => ORDER.includes(p) && (choose(p), true),
    reset: () => choose(server),
  };
})();
