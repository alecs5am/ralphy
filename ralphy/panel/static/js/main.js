/* Ralphy panel: the shell, rendering, routing, events, keyboard, bootstrap. */
(function () {
  "use strict";
  const RP = window.RP, { esc, icon } = RP, state = RP.state, data = RP.data, UI = RP.ui, V = RP.views, A = RP.actions;
  const $ = (s) => document.querySelector(s);
  const tip = UI.tip;
  const sections = [["content", "Content"], ["series", "Series"], ["accounts", "Accounts"], ["schedule", "Calendar"]];
  const discover = [["refs", "References", "bookmark"], ["trends", "Trends", "trend"]];
  const section = () => discover.some(([key]) => key === state.route.tab) ? "content" : state.route.tab;

  /* ---------- title bar ---------- */
  V.header = () => {
    const tab = state.route.tab, sub = discover.find(([key]) => key === tab);
    const search = `<div class="search" role="search">${icon("search")}<input id="q" type="text" inputmode="search" placeholder="Search" value="${esc(state.query)}" aria-label="Search" data-on="query" autocomplete="off" spellcheck="false">
      <button class="ibtn ibtn-xs" data-act="search-clear" aria-label="Clear">${icon("x", "ic-s")}</button></div>
      <button class="btn btn-plain search-done" data-act="search-close">Done</button>`;
    const nav = sub
      ? `<button class="ibtn hd-back" data-act="tab" data-tab="content" aria-label="Back to Content" ${tip("Content")}>${icon("left")}</button><h1 class="bar-title">${sub[1]}</h1>`
      : `<nav class="tabs" role="tablist" aria-label="Sections">${sections.map(([key, name]) =>
        `<button role="tab" aria-selected="${tab === key}" data-act="tab" data-tab="${key}">${name}</button>`).join("")}</nav>`;
    const scope = tab === "content" && data.accounts ? `<div class="hd-scope">
      ${UI.accountChoice()}${UI.platformChoice()}${UI.platformMenu()}
    </div>` : "";
    const shortcuts = tab === "content" ? discover.map(([key, name, glyph]) =>
      `<button class="ibtn hd-shortcut" data-act="tab" data-tab="${key}" aria-label="${name}" ${tip(name)}>${icon(glyph)}</button>`).join("") : "";
    return `${nav}${scope}<div class="hd-actions">
      ${state.searchOpen ? search : `${tab === "content" ? UI.syncButton() : ""}${shortcuts}
        ${tab !== "schedule" ? `<button class="ibtn search-open" data-act="search-open" aria-label="Search" ${state.query ? 'aria-pressed="true"' : ""} ${tip("Search  /")}>${icon("search")}</button>` : ""}
        <button class="ibtn" data-act="more-menu" aria-label="More" aria-haspopup="menu">${icon("more")}</button>`}
    </div>`;
  };
  V.main = () => ({ content: V.content, series: V.series, accounts: V.accounts, schedule: V.schedule, trends: V.trends, refs: V.refs }[state.route.tab] ?? V.content)();

  /* ---------- render ---------- */
  let lastTab = null, clockTimer, refreshTimer;
  /* A file change isn't guaranteed at delivery time. Recalculate the visible queue
     at its next deadline or at local midnight, without a network request. */
  const updateClock = () => {
    clearTimeout(clockTimer);
    if (!data.accounts || !["content", "accounts", "schedule"].includes(state.route.tab) || state.route.view) return;
    const now = new Date(), midnight = new Date(now);
    midnight.setHours(24, 0, 0, 0);
    let due = +midnight;
    for (const post of RP.allPosts()) {
      if (!RP.UPCOMING.includes(post.status)) continue;
      const time = Date.parse(post.scheduled_at);
      if (time > now && time < due) due = time;
    }
    const refresh = () => {
      if (RP.menuAnchor || RP.dragging) { clockTimer = setTimeout(refresh, 1000); return; }
      if (!state.schedule.day && state.schedule.anchor === RP.dayKey(now)) state.schedule.anchor = RP.dayKey(new Date());
      RP.repaint();
    };
    clockTimer = setTimeout(refresh, due - now + 50);
  };
  RP.render = ({ keepScroll = false } = {}) => {
    clearTimeout(refreshTimer);
    RP.hideTip();
    const main = $("#main"), sameTab = lastTab === state.route.tab, top = main.scrollTop;
    const header = $("#hd");
    if (main.contains(RP.menuAnchor) || header.contains(RP.menuAnchor)) RP.closeMenu();
    if (!state.searchOpen || document.activeElement !== $("#q") || !sameTab) header.innerHTML = V.header();
    main.innerHTML = V.main();
    main.scrollTop = keepScroll || sameTab ? top : 0;
    lastTab = state.route.tab;
    stuck();
    RP.renderOverlay();
    RP.mountLive?.();
    updateClock();
  };
  RP.repaint = () => { RP.render({ keepScroll: true }); };
  /* File updates and the initial Zernio response can arrive while a menu is open.
     Keep its anchor alive until the user finishes choosing. */
  RP.refreshWhenIdle = () => {
    clearTimeout(refreshTimer);
    if (RP.menuAnchor || RP.dragging) refreshTimer = setTimeout(RP.refreshWhenIdle, 400);
    else RP.repaint();
  };
  const stuck = () => $("#ctl")?.classList.toggle("is-stuck", $("#main").scrollTop > 2);

  /* ---------- sheets ---------- */
  RP.renderOverlay = () => {
    const root = $("#overlay"), o = state.overlay;
    const html = !o ? "" : o.type === "account" ? V.accountSheet(o.slug) : o.type === "trend" ? V.trendSheet(o.index) : "";
    const had = root.querySelector(".sheet"), scroll = had?.querySelector(".sheet-b")?.scrollTop ?? 0;
    root.innerHTML = html;
    const sheet = root.querySelector(".sheet");
    if (sheet && had) { root.querySelector(".ov")?.classList.add("is-steady"); sheet.querySelector(".sheet-b").scrollTop = scroll; }
    else if (sheet) { RP.overlayReturn = document.activeElement; sheet.focus({ preventScroll: true }); }
  };
  RP.closeOverlay = () => {
    const o = state.overlay; state.overlay = null;
    if (o?.type === "account") { RP.go({ tab: "accounts" }); }
    else RP.renderOverlay();
    RP.overlayReturn?.focus?.({ preventScroll: true });
  };

  /* ---------- routing ---------- */
  RP.onRoute = () => {
    const route = RP.parse(location.hash);
    state.route = route;
    RP.seriesRoute?.(route);
    if (route.tab === "schedule") {
      state.searchOpen = false;
      if (data.accounts) state.scope = RP.account(route.account) ? route.account : "all";
    }
    if (route.view) { state.overlay = null; RP.closeMenu(); RP.render({ keepScroll: true }); RP.showViewer(route.view); return; }
    if (state.viewer) { state.viewer = null; $("#viewer-root").innerHTML = ""; document.getElementById("workspace").inert = false; }
    if (route.tab === "accounts" && route.account) state.overlay = { type: "account", slug: route.account };
    else if (state.overlay?.type === "account") state.overlay = null;
    if (route.tab !== "trends" && state.overlay?.type === "trend") state.overlay = null;
    RP.closeMenu();
    RP.render();
    if (route.tab === "trends") RP.ensureTrends();
    if (route.tab === "refs") RP.ensureRefs?.().then(() => RP.refsRoute?.(state.route));
    else RP.refsRoute?.(route);
  };
  window.addEventListener("hashchange", RP.onRoute);

  /* ---------- shared actions ---------- */
  A["tab"] = (el) => {
    RP.closeMenu(); state.searchOpen = false;
    const tab = el.dataset.tab;
    if (tab === "series") {
      state.query = "";
      const current = RP.account(state.scope);
      return RP.go({ tab, account: (current && !current.archived) || (state.scope === "inbox" && data.inbox?.videos) ? state.scope : null });
    }
    RP.go({ tab, account: tab === "schedule" ? state.scope : null });
  };
  A["copy"] = (el) => RP.copy(el.dataset.text, el.dataset.toast || "Copied");
  A["ask"] = (el, e) => { e?.stopPropagation(); RP.closeMenu(); RP.ask(el.dataset.text); };
  A["close"] = () => RP.closeOverlay();
  A["search-open"] = () => { state.searchOpen = true; $("#hd").innerHTML = V.header(); const q = $("#q"); q?.focus(); q?.select(); };
  A["search-close"] = () => { state.searchOpen = false; RP.render(); };
  A["search-clear"] = () => { state.query = ""; state.searchOpen = false; RP.render(); };
  RP.inputs["query"] = (el) => { state.query = el.value; $("#main").innerHTML = V.main(); RP.mountLive?.(); };
  A["more-menu"] = (el) => {
    RP.openMenu(el, `${section() === "content" && state.route.tab !== "refs" ? `<button class="mi" data-act="tab" data-tab="refs">${icon("bookmark", "ic-s")}<span class="mi-l">References</span></button>` : ""}${section() === "content" && state.route.tab !== "trends" ? `<button class="mi" data-act="tab" data-tab="trends">${icon("trend", "ic-s")}<span class="mi-l">Trends</span></button>` : ""}
      ${state.route.tab === "content" || state.route.tab === "series" ? `<button class="mi" data-act="library-video">${icon("film", "ic-s")}<span class="mi-l">New video</span></button><button class="mi" data-act="account-new">${icon("plus", "ic-s")}<span class="mi-l">New account</span></button>` : ""}
      <button class="mi" data-act="copy" data-text="${esc(data.home)}" data-toast="Folder path copied">${icon("folder", "ic-s")}<span class="mi-l">Copy folder path</span></button>
      <button class="mi" data-act="reload">${icon("refresh", "ic-s")}<span class="mi-l">Reload</span></button>`, { align: "right" });
  };
  A["reload"] = async () => {
    RP.closeMenu(); data.details = {}; data.niches = {}; data.trends = null; delete data.errors.trends;
    await Promise.all([RP.loadContent(), RP.loadAccounts(), RP.loadZernio?.(true), state.route.tab === "refs" && RP.loadRefs?.()]);
    RP.seriesChanged?.();
    RP.render({ keepScroll: true });
    if (state.route.tab === "trends") RP.ensureTrends();
    const error = data.errors.accounts || data.errors.content || data.errors.zernio;
    if (error) RP.toast(error.message, "exclaim", "is-bad");
    else RP.toast("Up to date");
  };
  /* the custom select: the menu calls the handler with the picked value */
  A["select-open"] = (el) => {
    const options = JSON.parse(el.dataset.options), value = el.dataset.value;
    RP.selectAnchor = el;
    RP.openMenu(el, options.map(([v, text, hint]) => `<button class="mi" role="menuitemradio" aria-checked="${String(v) === value}" data-act="select-pick" data-v="${esc(v)}"><span>${String(v) === value ? icon("check", "ic-s") : ""}</span><span class="mi-l">${esc(text)}${hint ? `<small>${esc(hint)}</small>` : ""}</span></button>`).join(""), { align: el.dataset.align, cls: "menu-select" });
  };
  A["select-pick"] = (el) => { const anchor = RP.selectAnchor; RP.selectAnchor = null; RP.closeMenu(); if (anchor) A[anchor.dataset.then]?.({ value: el.dataset.v }); };

  /* ---------- events ---------- */
  document.addEventListener("click", (e) => {
    const menu = $("#menus .menu");
    if (menu && !menu.contains(e.target) && !RP.menuAnchor?.contains?.(e.target)) RP.closeMenu();
    const el = e.target.closest("[data-act]");
    if (!el || el.disabled) return;
    if (e.target.closest("a[href]") && !e.target.closest("a[href]").dataset.act) return;
    const act = A[el.dataset.act]; if (!act) return;
    if (el.tagName === "A") e.preventDefault();
    act(el, e);
  });
  document.addEventListener("input", (e) => { const el = e.target.closest("[data-on]"); if (el) RP.inputs[el.dataset.on]?.(el); });
  document.addEventListener("scroll", (e) => { if (e.target === $("#main")) stuck(); }, true);

  const typing = (e) => e.target.closest?.("input, textarea, [contenteditable]") && e.target.type !== "range";
  document.addEventListener("keydown", (e) => {
    if (document.querySelector("dialog[open]")) return;
    if (RP.refsKey?.(e)) return;  // the References stage, when open, takes its keys first
    const menu = $("#menus .menu");
    if (e.key === "Escape") {
      if (menu) {
        const anchor = RP.menuAnchor;
        RP.closeMenu();
        anchor?.focus({ preventScroll: true });
        return;
      }
      if (state.overlay) { RP.closeOverlay(); return; }
      if (state.viewer) { RP.closeViewer(); return; }
      if (state.searchOpen) { A["search-close"](); return; }
      return;
    }
    if (menu && ["ArrowDown", "ArrowUp", "Home", "End"].includes(e.key)) {
      const items = [...menu.querySelectorAll("button.mi, a.mi")], i = items.indexOf(document.activeElement);
      const next = e.key === "Home" ? 0 : e.key === "End" ? items.length - 1 : (i + (e.key === "ArrowDown" ? 1 : -1) + items.length) % items.length;
      items[next]?.focus(); e.preventDefault(); return;
    }
    if (typing(e)) { if (e.key === "Enter" && e.target.id === "q") e.target.blur(); return; }
    if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "c" && !String(window.getSelection())) {
      const holder = state.viewer ? null : document.activeElement?.closest?.("[data-drag-path]");
      if (state.viewer) { RP.viewerCopyPath(); e.preventDefault(); return; }
      if (holder) { RP.copy(holder.dataset.dragPath, "Path copied"); e.preventDefault(); return; }
    }
    if (e.metaKey || e.ctrlKey || e.altKey) return;
    if ((e.key === "Enter" || e.key === " ") && document.activeElement?.matches?.('[role="button"][data-act]')) { e.preventDefault(); document.activeElement.click(); return; }
    if (state.viewer) {
      const k = e.key.toLowerCase();
      if (k === "h" || e.code === "KeyH") {
        if (!e.repeat) $("#v-top .like-btn")?.click();
        e.preventDefault();
        return;
      }
      const map = { " ": "viewer-play", k: "viewer-play", m: "viewer-mute", r: "viewer-loop", f: "viewer-full", c: "viewer-compare" };
      if (map[k] && !(k === " " && e.target.closest("button"))) { A[map[k]](); e.preventDefault(); return; }
      if (k === "arrowleft" || k === "arrowright") { if (e.target.type === "range") return; A["viewer-step"]({ dataset: { d: k === "arrowleft" ? "-1" : "1" } }); e.preventDefault(); return; }
      if (k === "j" || k === "l") { RP.viewerSeekBy(k === "j" ? -2 : 2); return; }
      if (k === "," || k === ".") { RP.viewerSeekBy(k === "," ? -1 / 30 : 1 / 30); return; }
      return;
    }
    if (state.overlay) return;
    if (e.key === "/" && state.route.tab !== "schedule") { A["search-open"](); e.preventDefault(); return; }
    if (e.key === "1") { RP.go({ tab: "content" }); return; }
    if (e.key === "2") { RP.go({ tab: "accounts" }); return; }
    if (e.key === "3") { RP.go({ tab: "schedule", account: state.scope }); return; }
    if (e.key === "4") { A.tab({ dataset: { tab: "series" } }); return; }
    if (state.route.tab === "content" && ["ArrowRight", "ArrowLeft", "ArrowDown", "ArrowUp"].includes(e.key)) moveFocus(e);
  });
  /* arrows move between cards by their place on screen */
  function moveFocus(e) {
    const cards = [...document.querySelectorAll("#main [data-act='open-item']")]; if (!cards.length) return;
    const cur = document.activeElement, i = cards.indexOf(cur);
    if (i < 0) { cards[0].focus(); e.preventDefault(); return; }
    const r = cur.getBoundingClientRect();
    let best = null, bestScore = Infinity;
    for (const c of cards) {
      if (c === cur) continue;
      const q = c.getBoundingClientRect(), dx = q.left - r.left, dy = q.top - r.top;
      const ok = e.key === "ArrowRight" ? dx > 4 && Math.abs(dy) < r.height / 2 : e.key === "ArrowLeft" ? dx < -4 && Math.abs(dy) < r.height / 2 : e.key === "ArrowDown" ? dy > 4 : dy < -4;
      if (!ok) continue;
      const score = e.key.includes("Right") || e.key.includes("Left") ? Math.abs(dx) : Math.abs(dy) * 4 + Math.abs(dx);
      if (score < bestScore) { bestScore = score; best = c; }
    }
    if (best) { best.focus(); best.scrollIntoView({ block: "nearest" }); e.preventDefault(); }
  }

  /* ---------- bootstrap ---------- */
  (async () => {
    state.route = RP.parse(location.hash);
    RP.render();
    await Promise.all([RP.loadContent(), RP.loadAccounts()]);
    RP.onRoute();
    RP.listen();
    RP.loadZernio?.().then(RP.refreshWhenIdle);  // a network call: the panel does not wait for it
  })();
})();
