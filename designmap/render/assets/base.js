// Designmap shared behavior: persisted themes, tabs, finding filters,
// tooltips, sidebar navigation and defined terms.

const THEME_KEY = "designmap-theme";

function currentTheme() {
  const set = document.documentElement.dataset.theme;
  if (set) return set;
  return matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
}

function applyStoredTheme() {
  const t = localStorage.getItem(THEME_KEY);
  if (t) document.documentElement.dataset.theme = t;
}
applyStoredTheme();

// ---------------------------------------------------------------- tabs

function wireTabs() {
  document.querySelectorAll("[data-tabs]").forEach((group) => {
    const buttons = group.querySelectorAll(".tabs button");
    buttons.forEach((b) => {
      b.addEventListener("click", () => {
        buttons.forEach((x) => x.setAttribute("aria-selected", x === b ? "true" : "false"));
        group.querySelectorAll(".tab-body").forEach((body) => {
          body.hidden = body.id !== b.dataset.target;
        });
      });
    });
  });
}

// ---------------------------------------------------------------- finding filters

function wireFilters() {
  const bar = document.querySelector(".filters[data-for]");
  if (!bar) return;
  const list = document.getElementById(bar.dataset.for);
  bar.querySelectorAll("button").forEach((b) => {
    b.addEventListener("click", () => {
      bar.querySelectorAll("button").forEach((x) => x.setAttribute("aria-pressed", x === b ? "true" : "false"));
      const f = b.dataset.filter;
      list.querySelectorAll("details.finding").forEach((d) => {
        d.hidden = f !== "all" && !d.dataset.tags.split(" ").includes(f);
      });
    });
  });
  const exp = document.getElementById("expand-all");
  if (exp) exp.addEventListener("click", () => {
    const all = list.querySelectorAll("details.finding:not([hidden])");
    const open = [...all].some((d) => !d.open);
    all.forEach((d) => (d.open = open));
    exp.textContent = open ? "Collapse all" : "Expand all";
  });
  if (location.hash) {
    const target = document.querySelector(location.hash);
    if (target && target.tagName === "DETAILS") target.open = true;
  }
}

// ---------------------------------------------------------------- tooltip
// Shared, pointer-following tooltip. Charts call window.designmapTip.show(ev, html)
// on hover and window.designmapTip.hide() on leave. Attached to window (not an
// ES export) so inline chart scripts can use it without being modules.

const tip = document.createElement("div");
tip.className = "tip";
tip.setAttribute("role", "status");
document.addEventListener("DOMContentLoaded", () => document.body.append(tip));

function showTip(ev, html) {
  tip.innerHTML = html;
  tip.classList.add("on");
  const pad = 14;
  let x = ev.clientX + pad, y = ev.clientY + pad;
  const r = tip.getBoundingClientRect();
  if (x + r.width > innerWidth - 8) x = ev.clientX - r.width - pad;
  if (y + r.height > innerHeight - 8) y = ev.clientY - r.height - pad;
  tip.style.left = `${x}px`;
  tip.style.top = `${y}px`;
}
function hideTip() { tip.classList.remove("on"); }
window.designmapTip = { show: showTip, hide: hideTip };

// ---------------------------------------------------------------- sidebar
// For the sidebar shell: mark the link matching the current page as .here, so
// you author plain <a href> links and never hand-set the active state. If a
// link already has .here it is left alone (lets you override).

function markSidebarHere() {
  const nav = document.querySelector("nav.side");
  if (!nav || nav.querySelector("a.here")) return;
  const here = location.pathname.split("/").pop() || "index.html";
  nav.querySelectorAll("a[href]").forEach((a) => {
    const target = a.getAttribute("href").split("/").pop().split("#")[0];
    if (target === here) a.classList.add("here");
  });
}

// ---------------------------------------------------------------- defined term
// Dotted-underline inline terms with a hover/focus tooltip. Define terms once in
// an inline script or a loaded file: window.TERMS = { "key": {term, def, pv?} }.
// Mark a term in prose with <span class="term">key</span>, or override the lookup
// key with <span class="term" data-term="key">displayed text</span>. Matching is
// case-insensitive. If <body data-terms-page="glossary.html"> is set, a click
// jumps to that page's #term-<slug> anchor.

function wireTerms() {
  const T = window.TERMS;
  if (!T) return;
  const terms = document.querySelectorAll(".term");
  if (!terms.length) return;
  const tip = document.createElement("div");
  tip.id = "term-tip";
  document.body.append(tip);  // called from DOMContentLoaded, so body exists
  const slug = (k) => k.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
  const lookup = (el) => {
    const k = el.getAttribute("data-term") || el.textContent.trim();
    return [k, T[k] || T[k.toLowerCase()]];
  };
  const show = (el) => {
    const [k, e] = lookup(el);
    if (!e) return;
    tip.innerHTML = `<b>${e.term || k}</b> — ${e.def}` +
      (e.pv ? `<div class="more">Source: ${e.pv}</div>` : "");
    const r = el.getBoundingClientRect();
    tip.style.display = "block";
    const left = scrollX + r.left;
    const maxLeft = scrollX + document.documentElement.clientWidth - tip.offsetWidth - 12;
    tip.style.left = `${Math.max(8, Math.min(left, maxLeft))}px`;
    tip.style.top = `${scrollY + r.bottom + 6}px`;
  };
  const hide = () => { tip.style.display = "none"; };
  const termsPage = document.body?.dataset.termsPage;
  terms.forEach((el) => {
    el.setAttribute("tabindex", "0");
    el.addEventListener("mouseenter", () => show(el));
    el.addEventListener("mouseleave", hide);
    el.addEventListener("focus", () => show(el));
    el.addEventListener("blur", hide);
    if (termsPage) el.addEventListener("click", () => {
      const [k] = lookup(el);
      location.href = `${termsPage}#term-${slug(k)}`;
    });
  });
}

// ---------------------------------------------------------------- boot

function wireThemeButton() {
  const btn = document.getElementById("theme-btn");
  if (!btn) return;
  const label = () => (btn.textContent = currentTheme() === "dark" ? "Light mode" : "Dark mode");
  label();
  btn.addEventListener("click", () => {
    const next = currentTheme() === "dark" ? "light" : "dark";
    document.documentElement.dataset.theme = next;
    localStorage.setItem(THEME_KEY, next);
    label();
    document.dispatchEvent(new CustomEvent("themechange"));
  });
}

document.addEventListener("keydown", (ev) => {
  if (ev.key !== "Escape") return;
  document.querySelectorAll(".panel.floating .close").forEach((b) => b.click());
});

document.addEventListener("DOMContentLoaded", () => {
  wireThemeButton();
  markSidebarHere();
  wireTabs();
  wireFilters();
  wireTerms();
});
