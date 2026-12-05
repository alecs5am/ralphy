/* Ralphy panel: Map, a page under Content. Our videos as a treemap of posters grouped by what they are made of
   (tile area = views, ring = how a video did against the usual), and a matrix of any two slices whose empty
   cells are the gaps to fill next. Data: GET /api/map (tags from `ralphy map tag`, numbers from stats.csv). */
(function () {
  "use strict";
  const RP = window.RP, { esc, icon } = RP, state = RP.state, data = RP.data, UI = RP.ui, V = RP.views, A = RP.actions;
  const $ = (s) => document.querySelector(s);
  const tip = UI.tip;
  const store = (key, fallback) => { try { const v = localStorage.getItem(`ralphy-panel:${key}`); return v == null ? fallback : JSON.parse(v); } catch { return fallback; } };
  const m = (state.map = {
    mode: store("map-mode", "map"), group: store("map-group", "format"), size: store("map-size", "views"),
    color: store("map-color", "perf"), rows: store("map-rows", "format"), cols: store("map-cols", "hook"), path: [],
  });

  /* ---------- colours: one meaning per mode, the legend says which ---------- */
  const OK = "var(--ok-fill)", OK2 = "color-mix(in srgb, var(--ok-fill) 50%, var(--ink-3))", MID = "var(--ink-3)", LOW = "var(--warn-fill)";
  const SCALES = {
    perf: { label: "Against usual", dim: "perf", colors: { "3× and more": OK, "1.5–3×": OK2, Usual: MID, "Below usual": LOW } },
    hold: { label: "Held at 3 s", dim: "hold", colors: { "80% and more": OK, "60–80%": OK2, "40–60%": MID, "Under 40%": LOW } },
    status: { label: "Posts", dim: "status", colors: { Published: OK, Scheduled: "var(--accent)" } },
    account: { label: "Account", dim: "account" },
  };
  const QUIET = new Set(["No data", "Not tagged", "Not posted"]);
  const colorOf = (it) => {
    const s = SCALES[m.color] ?? SCALES.perf;
    if (m.color === "account") return `var(--${RP.face(it.account).color})`;
    return s.colors[it.t?.[s.dim]] ?? null;
  };

  /* ---------- data ---------- */
  RP.loadMap = async () => { try { data.map = await RP.get("/api/map"); delete data.errors.map; } catch (e) { data.errors.map = e; } };
  RP.ensureMap = async () => { if (!data.map && !data.errors.map) { await RP.loadMap(); if (state.route.tab === "map") RP.render(); } };
  RP.mapVisibleIds = () => { const ids = visible().map((it) => it.id); return ids.length ? ids : null; };
  RP.mapItem = (id) => (data.map?.items || []).find((it) => it.id === id) || null;
  const dim = (id) => (data.map?.dims || []).find((d) => d.id === id) || null;
  const label = (d, v) => (d?.id === "account" ? RP.face(v).name : v);
  const valuesOf = (it, id) => [].concat(it.t?.[id] ?? []);
  const inScope = (it) => state.scope === "all" || it.account === state.scope || (RP.item(it.id)?.post_accounts || []).includes(state.scope);
  const matches = (it) => { const q = state.query.trim().toLowerCase(); return !q || `${it.title} ${it.id} ${it.summary || ""}`.toLowerCase().includes(q); };
  const scoped = () => (data.map?.items || []).filter((it) => inScope(it) && matches(it));
  const visible = () => scoped().filter((it) => m.path.every((p) => valuesOf(it, p.dim).includes(p.value)));
  const median = (xs) => { const s = xs.filter((x) => x != null).sort((a, b) => a - b); if (!s.length) return null; const k = s.length >> 1; return s.length % 2 ? s[k] : (s[k - 1] + s[k]) / 2; };
  const sum = (xs) => { const s = xs.filter((x) => x != null); return s.length ? s.reduce((a, b) => a + b, 0) : null; };
  const dimOptions = (filter = () => true) => (data.map?.dims || []).filter(filter).map((d) => [d.id, d.label, d.group]);

  /* ---------- the page ---------- */
  V.map = () => {
    if (data.errors.map) return UI.empty({ iconName: "exclaim", title: "Can't build the map", text: data.errors.map.message, actions: `<button class="btn" data-act="map-retry">${icon("refresh", "ic-s")}Retry</button>` });
    if (!data.map) return '<div class="mp-skel skeleton"><div></div><div></div><div></div><div></div></div>';
    if (!dim(m.group)) m.group = "format";
    if (!dim(m.rows)) m.rows = "format";
    if (!dim(m.cols)) m.cols = "hook";
    const all = scoped(), list = visible();
    const ctl = `<div class="ctl" id="ctl">${UI.seg({ key: "map-mode", label: "View", act: "map-mode", value: m.mode, options: [["map", "Map"], ["matrix", "Matrix"]] })}
      <div class="ctl-actions">${m.mode === "map" ? UI.select({ value: m.group, act: "map-group", label: "Group by", align: "right", options: dimOptions() }) : ""}
        <button class="ibtn" data-act="map-options" aria-haspopup="menu" aria-label="Map options" ${state.scope !== "all" ? 'aria-pressed="true"' : ""} ${tip("Size, colour and account")}>${icon("sliders")}</button></div></div>`;
    if (!all.length) return ctl + UI.empty({ iconName: "map", title: "Nothing on the map", text: state.query ? "" : "No videos with a render yet" });
    const top = summary(list) + crumbs();
    if (m.mode === "matrix") return ctl + top + matrix(list);
    return ctl + top + `<div class="mp-stage" id="mp-stage" style="height:${stageHeight()}px"></div>` + legend(list);
  };

  /* one quiet line: how many, how much, how fresh; untagged videos get the agent hand-off */
  function summary(items) {
    const posted = items.filter((it) => it.posts?.published).length, views = sum(items.map((it) => it.views));
    const untagged = items.filter((it) => it.tag_state !== "tagged").length;
    const asOf = data.map.as_of;
    const ask = "Tag our videos for the Ralphy content map: run `ralphy map prepare`, then follow the ralphy-map skill (tag every chunk, then `ralphy map tag`).";
    return `<div class="mp-sum"><span><b class="t-num">${items.length}</b> videos</span><span><b class="t-num">${posted}</b> posted</span>${views != null ? `<span><b class="t-num">${RP.compact(views)}</b> views</span>` : ""}
      ${asOf ? `<span class="mp-fresh" ${tip(`Numbers from ${RP.stamp(asOf)}`)}>${icon("clock", "ic-s")}${esc(RP.ago(asOf))}</span>` : ""}
      ${untagged ? `<button class="mp-untag" data-act="ask" data-text="${esc(ask)}" ${tip("Copies the tagging task for the agent")}>${icon("flag", "ic-s")}${untagged} to tag</button>` : ""}</div>`;
  }
  function crumbs() {
    if (!m.path.length) return "";
    return `<div class="chips">${m.path.map((p, i) => `<span class="chip">${esc(dim(p.dim)?.label || p.dim)}: ${esc(label(dim(p.dim), p.value))}<button data-act="map-up" data-i="${i}" aria-label="Remove this filter">${icon("x", "ic-s")}</button></span>`).join("")}</div>`;
  }
  function legend(items) {
    const s = SCALES[m.color] ?? SCALES.perf;
    const entries = m.color === "account"
      ? [...new Set(items.map((it) => it.account))].map((a) => [RP.face(a).name, `var(--${RP.face(a).color})`, items.filter((it) => it.account === a).length])
      : Object.entries(s.colors).map(([v, c]) => [v, c, items.filter((it) => it.t?.[s.dim] === v).length]).filter((e) => e[2]);
    const none = m.color === "account" ? 0 : items.filter((it) => !colorOf(it)).length;
    const size = m.size === "views" ? "Area is views" : "Area is one video each";
    return `<div class="mp-legend" aria-label="${esc(s.label)}"><span class="mp-lt">${esc(s.label)}</span>${entries.map(([v, c, n]) => `<span><i style="--c:${c}"></i>${esc(v)} <b class="t-num">${n}</b></span>`).join("")}${none ? `<span><i class="is-none"></i>${m.color === "status" ? "Not posted" : "No data"} <b class="t-num">${none}</b></span>` : ""}<span class="mp-size">${size}</span></div>`;
  }
  const stageWidth = () => { const main = $("#main"); if (!main) return 360; const cs = getComputedStyle(main); return Math.max(240, main.clientWidth - parseFloat(cs.paddingLeft) - parseFloat(cs.paddingRight)); };
  /* a portrait panel gets a portrait map; a wide window a landscape one */
  const stageHeight = () => { const w = stageWidth(), n = visible().length; return Math.round(Math.min(1400, Math.max(360, w < 640 ? w * 1.15 : w * 0.6, Math.sqrt(n) * 92))); };

  /* ---------- treemap: squarified rows (Bruls, Huizing, van Wijk) ---------- */
  function squarify(nodes, x, y, w, h) {
    const total = nodes.reduce((s, n) => s + n.weight, 0), out = [];
    if (!total || w <= 0 || h <= 0) return out;
    const scale = (w * h) / total, todo = nodes.map((n) => ({ n, a: n.weight * scale }));
    let rect = { x, y, w, h }, row = [];
    const worst = (r, side) => { const s = r.reduce((a, q) => a + q.a, 0); let max = 0, min = Infinity; for (const q of r) { max = Math.max(max, q.a); min = Math.min(min, q.a); } return Math.max((side * side * max) / (s * s), (s * s) / (side * side * min)); };
    const place = (r) => {
      const s = r.reduce((a, q) => a + q.a, 0);
      if (rect.w >= rect.h) { const rw = s / rect.h; let yy = rect.y; for (const q of r) { const hh = q.a / rw; out.push({ n: q.n, x: rect.x, y: yy, w: rw, h: hh }); yy += hh; } rect = { x: rect.x + rw, y: rect.y, w: rect.w - rw, h: rect.h }; }
      else { const rh = s / rect.w; let xx = rect.x; for (const q of r) { const ww = q.a / rh; out.push({ n: q.n, x: xx, y: rect.y, w: ww, h: rh }); xx += ww; } rect = { x: rect.x, y: rect.y + rh, w: rect.w, h: rect.h - rh }; }
    };
    for (let i = 0; i < todo.length;) {
      const side = Math.min(rect.w, rect.h);
      if (!row.length || worst([...row, todo[i]], side) <= worst(row, side)) { row.push(todo[i]); i++; } else { place(row); row = []; }
    }
    if (row.length) place(row);
    return out;
  }
  /* posters are 9:16: lay the tiles out in a space stretched by 16/9, so a square there is a poster here */
  const POSTER = 16 / 9;
  const tilesIn = (nodes, x, y, w, h) => squarify(nodes, 0, 0, w * POSTER, h).map((r) => ({ ...r, x: x + r.x / POSTER, y: y + r.y, w: r.w / POSTER }));
  const snap = (r, gap) => { const x0 = Math.round(r.x + gap / 2), y0 = Math.round(r.y + gap / 2), x1 = Math.round(r.x + r.w - gap / 2), y1 = Math.round(r.y + r.h - gap / 2); return { x: x0, y: y0, w: Math.max(0, x1 - x0), h: Math.max(0, y1 - y0) }; };

  function groups(items) {
    const d = dim(m.group), by = new Map();
    for (const it of items) for (const v of valuesOf(it, m.group)) { if (!by.has(v)) by.set(v, []); by.get(v).push(it); }
    const order = d?.values || [];
    const floor = Math.max(1, (median(items.map((it) => it.views).filter((v) => v > 0)) || 1) * 0.35);
    const weight = (it) => (m.size === "views" ? Math.max(it.views || 0, floor) : 1);
    return [...by.entries()].map(([value, list]) => ({
      value, list: list.map((it) => ({ it, weight: weight(it) })).sort((a, b) => b.weight - a.weight),
      weight: list.reduce((s, it) => s + weight(it), 0), quiet: QUIET.has(value) || value === d?.fallback,
      perf: median(list.map((it) => it.perf)), rank: order.indexOf(value),
    })).sort((a, b) => a.quiet - b.quiet || b.weight - a.weight || a.rank - b.rank);
  }
  const tileLabel = (it) => [UI.shortTitle(it.title), it.views != null ? `${Number(it.views).toLocaleString("en")} views` : "no numbers yet", it.perf != null ? `${RP.mult(it.perf)} the usual` : ""].filter(Boolean).join(", ");
  function tile(it, r) {
    const c = colorOf(it), big = r.w >= 58 && r.h >= 44, cap = it.views != null ? RP.compact(it.views) : "";
    const mult = m.color === "perf" && it.perf != null && r.w >= 92 ? `<span class="mp-x">${RP.mult(it.perf)}</span>` : "";
    return `<button class="mp-t ${c ? "" : "is-quiet"}" style="left:${r.x}px;top:${r.y}px;width:${r.w}px;height:${r.h}px;${c ? `--c:${c}` : ""}" data-act="open-item" data-id="${esc(it.id)}" aria-label="${esc(tileLabel(it))}" ${tip(UI.shortTitle(it.title))}>
      ${it.poster ? `<img src="${esc(it.poster)}" alt="" loading="lazy" decoding="async">` : `<span class="mp-ph">${icon("film")}</span>`}
      ${big && (cap || mult) ? `<span class="mp-cap">${cap ? `${icon("play")}<span class="t-num">${cap}</span>` : ""}${mult}</span>` : ""}</button>`;
  }
  RP.paintMap = () => {
    const stage = $("#mp-stage"); if (!stage || m.mode !== "map") return;
    const W = stageWidth(), H = stageHeight(), gs = groups(visible()), HEAD = 26, GAP = 6;
    stage.style.height = `${H}px`;
    /* every group keeps room for its header and a few tiles, however few views it has */
    const total = gs.reduce((a, g) => a + g.weight, 0), least = gs.length > 1 ? total * 0.06 : 0;
    const blocks = squarify(gs.map((g) => ({ ...g, weight: Math.max(g.weight, least) })), 0, 0, W, H);
    stage.innerHTML = blocks.map((b) => {
      const g = b.n, r = snap(b, GAP), head = r.h >= HEAD + 24 && r.w >= 56;
      const inner = { x: 3, y: head ? HEAD : 3, w: r.w - 6, h: r.h - (head ? HEAD + 3 : 6) };
      const tiles = tilesIn(g.list, inner.x, inner.y, inner.w, inner.h).map((t) => tile(t.n.it, snap(t, 3))).join("");
      const d = dim(m.group);
      const drill = head ? `<button class="mp-gh" data-act="map-drill" data-v="${esc(g.value)}" ${tip(`Open ${label(d, g.value)}`)}><span class="ell">${esc(label(d, g.value))}</span><span class="n t-num">${g.list.length}</span>${g.perf != null ? `<span class="mp-gp t-num">${RP.mult(g.perf)}</span>` : ""}</button>` : "";
      return `<div class="mp-g ${g.quiet ? "is-quiet" : ""}" style="left:${r.x}px;top:${r.y}px;width:${r.w}px;height:${r.h}px" aria-label="${esc(label(d, g.value))}, ${g.list.length} videos" ${head ? "" : tip(`${label(d, g.value)} · ${g.list.length}`)}>${drill}${tiles}</div>`;
    }).join("");
  };
  let lastW = 0;
  new ResizeObserver(() => { const w = stageWidth(); if (state.route.tab === "map" && Math.abs(w - lastW) > 2) { lastW = w; RP.paintMap(); } }).observe(document.querySelector("#main") || document.body);

  /* ---------- matrix: any two slices; an empty cell is a gap ---------- */
  function matrix(items) {
    const R = dim(m.rows), C = dim(m.cols);
    const keep = (d, values) => values.filter((v) => !(QUIET.has(v) || v === d.fallback) || items.some((it) => valuesOf(it, d.id).includes(v)));
    const rows = keep(R, R.values), cols = keep(C, C.values);
    const cell = (r, c) => items.filter((it) => valuesOf(it, R.id).includes(r) && valuesOf(it, C.id).includes(c));
    const grid = rows.map((r) => cols.map((c) => cell(r, c)));
    const most = Math.max(1, ...grid.flat().map((l) => l.length));
    const gaps = grid.flat().filter((l) => !l.length).length;
    const head = `<div class="mx-axes"><span class="mx-ax">Rows</span>${UI.select({ value: m.rows, act: "map-rows", label: "Rows", options: dimOptions((d) => d.id !== m.cols) })}
      <button class="ibtn ibtn-xs" data-act="map-swap" aria-label="Swap rows and columns" ${tip("Swap")}>${icon("updown", "ic-s")}</button>
      <span class="mx-ax">Columns</span>${UI.select({ value: m.cols, act: "map-cols", label: "Columns", align: "right", options: dimOptions((d) => d.id !== m.rows) })}</div>`;
    const th = cols.map((c) => `<th scope="col"><span ${tip(C.hints?.[c] || label(C, c))}>${esc(label(C, c))}</span></th>`).join("");
    const body = rows.map((r, i) => `<tr><th scope="row"><span class="ell" ${tip(R.hints?.[r] || label(R, r))}>${esc(label(R, r))}</span></th>${cols.map((c, j) => {
      const list = grid[i][j], n = list.length, p = median(list.map((it) => it.perf));
      const dot = p != null ? `<i class="mx-dot" style="--c:${p >= 1.5 ? OK : p >= 0.67 ? MID : LOW}" ${tip(`${RP.mult(p)} the usual`)}></i>` : "";
      const name = `${label(R, r)} × ${label(C, c)}`;
      return `<td><button class="mx-c ${n ? "" : "is-gap"}" style="${n ? `--k:${Math.round(18 + (n / most) * 62)}%` : ""}" data-act="map-cell" data-r="${esc(r)}" data-c="${esc(c)}" aria-label="${esc(`${name}: ${n ? RP.plural(n, "video") : "gap"}`)}">${n ? `<span class="t-num">${n}</span>${dot}` : icon("plus", "ic-s")}</button></td>`;
    }).join("")}</tr>`).join("");
    return `${head}<div class="mx-wrap"><table class="mx"><thead><tr><th class="mx-corner"></th>${th}</tr></thead><tbody>${body}</tbody></table></div>
      <div class="mp-legend"><span><i class="mx-key"></i>More videos, deeper fill</span><span><i style="--c:${OK}"></i>Above usual</span><span><i style="--c:${LOW}"></i>Below</span><span>${icon("plus", "ic-s")}${gaps} gaps</span></div>`;
  }

  /* a cell's videos, and the next step as a task for the agent */
  V.mapCellSheet = ({ r, c }) => {
    const R = dim(m.rows), C = dim(m.cols); if (!R || !C) return "";
    const list = visible().filter((it) => valuesOf(it, R.id).includes(r) && valuesOf(it, C.id).includes(c)).sort((a, b) => (b.views ?? -1) - (a.views ?? -1));
    const cellName = `${R.label} "${label(R, r)}" × ${C.label} "${label(C, c)}"`;
    const account = state.scope !== "all" && state.scope !== "inbox" ? RP.face(state.scope) : null;
    const forWho = account ? ` for the ${account.name} account (${account.slug})` : "";
    const filters = m.path.map((p) => `${p.dim}=${p.value}`).join(", ");
    const best = list.filter((it) => it.views != null)[0];
    const measured = list.filter((it) => it.perf != null), cellPerf = median(measured.map((it) => it.perf));
    const weak = measured.length >= 2 && cellPerf < 0.67;
    const ask = weak
      ? `The content-map cell ${cellName}${forWho ? ` (${forWho.trim()})` : ""} did below usual: ${measured.length} posted videos, median ${cellPerf.toFixed(2)}× the usual. Compare them with the proven cells (\`ralphy map show --rows ${R.id} --cols ${C.id}\`) and their retention (\`ralphy stats show <id>\`), then propose one fix to try or say to stop making this kind.`
      : list.length
      ? `Make the next video${forWho} in the content-map cell ${cellName}${filters ? ` (also ${filters})` : ""}. ${best ? `Its strongest video is ${best.id} (${best.views} views${best.perf != null ? `, ${best.perf}× the usual` : ""}).` : `It has ${RP.plural(list.length, "video")} and no numbers yet.`} Read \`ralphy map show --rows ${R.id} --cols ${C.id}\`, then find a fresh reference for this cell and follow the reverse and remake skills.`
      : `Fill a gap in the content map${forWho}: no video yet in ${cellName}${filters ? ` (also ${filters})` : ""}. Read \`ralphy map show --rows ${R.id} --cols ${C.id}\` for the neighbouring cells that work, find a fresh reference for this cell with the trendwatch skill, then reverse and remake it.`;
    const hint = (d, v) => (d.hints?.[v] ? `<div class="mx-hint"><b>${esc(label(d, v))}</b> ${esc(d.hints[v])}</div>` : "");
    const rows = list.map((it) => `<div class="lrow" role="button" tabindex="0" data-act="open-item" data-id="${esc(it.id)}">
        ${UI.thumb(it.poster)}<div class="lrow-b"><div class="lrow-t ell">${esc(UI.shortTitle(it.title))}</div>
        <div class="lrow-m">${UI.dot(it.account)}<span class="ell">${esc(RP.face(it.account).name)}</span></div></div>
        <div class="trow-x">${it.perf != null ? `<b class="t-num">${RP.mult(it.perf)}</b>` : ""}<span class="t-foot t-num">${it.views != null ? `${RP.compact(it.views)} views` : "not posted"}</span></div></div>`).join("");
    const body = `${hint(R, r)}${hint(C, c)}${list.length ? `<div class="list">${rows}</div>` : UI.empty({ iconName: "plus", title: "A gap", text: "No video of ours sits here yet" })}`;
    const foot = `<button class="btn btn-primary" data-act="ask" data-text="${esc(ask)}" ${tip("Copies the task for the agent")}>${icon("send", "ic-s")}${weak ? "Ask why it lags" : list.length ? "Make another" : "Fill the gap"}</button>`;
    return UI.sheet({ title: `${esc(label(R, r))} <span class="muted">×</span> ${esc(label(C, c))}`, label: `${label(R, r)} × ${label(C, c)}`, body, foot });
  };

  /* the video's tags in the viewer's Info tab */
  RP.mapTags = (id) => {
    const it = RP.mapItem(id); if (!it || it.tag_state === "untagged") return "";
    const cells = (data.map.dims || []).filter((d) => d.kind === "tag" && it.t?.[d.id] && it.t[d.id] !== d.fallback).map((d) => {
      const ev = it.ev?.[d.id];
      return `<div class="cell" ${ev ? tip(`“${ev[0]}” · ${ev[1]}`) : ""}><span class="muted">${esc(d.label)}</span><span class="cell-v">${esc(it.t[d.id])}</span></div>`;
    }).join("");
    return `<div class="sect">On the map${it.tag_state === "stale" ? ' <span class="muted">· tags older than the render</span>' : ""}</div>${it.summary ? `<p class="mx-sumline">${esc(it.summary)}</p>` : ""}<div class="group">${cells}</div>`;
  };

  /* ---------- the options menu: size, colour, account ---------- */
  const back = (title) => `<button class="mi mi-back" data-act="map-page" data-page="root">${icon("left", "ic-s")}<span class="mi-l">${esc(title)}</span></button><hr class="sep">`;
  const radio = (act, v, text, on) => `<button class="mi" role="menuitemradio" aria-checked="${on}" data-act="${act}" data-v="${esc(v)}"><span>${on ? icon("check", "ic-s") : ""}</span><span class="mi-l">${esc(text)}</span></button>`;
  const SIZES = [["views", "Views"], ["videos", "One per video"]];
  const COLORS = Object.entries(SCALES).map(([k, s]) => [k, s.label]);
  const scopes = () => [["all", "All accounts"], ...(data.accounts || []).map((a) => [a.slug, a.name])];
  const page = {
    root: () => `
      <button class="mi" data-act="map-page" data-page="size">${icon("grid", "ic-s")}<span class="mi-l">Area</span><span class="mi-r">${esc(SIZES.find((s) => s[0] === m.size)?.[1])}${icon("right", "ic-s")}</span></button>
      <button class="mi" data-act="map-page" data-page="color">${icon("pulse", "ic-s")}<span class="mi-l">Colour</span><span class="mi-r">${esc(SCALES[m.color]?.label)}${icon("right", "ic-s")}</span></button>
      <button class="mi" data-act="map-page" data-page="account"><span>${state.scope === "all" ? icon("user", "ic-s") : UI.dot(state.scope, false)}</span><span class="mi-l">Account</span><span class="mi-r"><span class="ell">${esc(state.scope === "all" ? "All" : RP.face(state.scope).name)}</span>${icon("right", "ic-s")}</span></button>
      <hr class="sep"><button class="mi" data-act="ask" data-text="ralphy map prepare --all">${icon("refresh", "ic-s")}<span class="mi-l">Retag every video</span></button>`,
    size: () => back("Area") + SIZES.map(([v, t]) => radio("map-size", v, t, m.size === v)).join(""),
    color: () => back("Colour") + COLORS.map(([v, t]) => radio("map-color", v, t, m.color === v)).join(""),
    account: () => back("Account") + scopes().map(([v, t]) => `<button class="mi" role="menuitemradio" aria-checked="${state.scope === v}" data-act="map-scope" data-v="${esc(v)}"><span>${v === "all" ? "" : UI.dot(v, false)}</span><span class="mi-l">${esc(t)}</span><span class="mi-r">${state.scope === v ? icon("check", "ic-s") : ""}</span></button>`).join(""),
  };

  /* ---------- actions ---------- */
  const set = (key, value) => { m[key] = value; RP.remember(`map-${key}`, value); };
  const rerender = () => { RP.closeMenu(); RP.render({ keepScroll: true }); };
  /* after opening a group, group by the slice that splits it best (most distinct values, tags first) */
  const nextDim = (items, used) => {
    const pick = (data.map.dims || []).filter((d) => !used.includes(d.id) && d.id !== "account")
      .map((d) => ({ d, n: new Set(items.flatMap((it) => valuesOf(it, d.id))).size, tag: d.kind === "tag" }))
      .filter((x) => x.n > 1).sort((a, b) => b.tag - a.tag || b.n - a.n)[0];
    return pick?.d.id || m.group;
  };
  A["map-mode"] = (el) => { set("mode", el.dataset.v); rerender(); };
  A["map-group"] = ({ value }) => { set("group", value); rerender(); };
  A["map-rows"] = ({ value }) => { set("rows", value); rerender(); };
  A["map-cols"] = ({ value }) => { set("cols", value); rerender(); };
  A["map-swap"] = () => { const r = m.rows; set("rows", m.cols); set("cols", r); rerender(); };
  A["map-drill"] = (el) => {
    m.path.push({ dim: m.group, value: el.dataset.v, back: m.group });
    m.group = nextDim(visible(), m.path.map((p) => p.dim));
    rerender(); $("#main").scrollTop = 0;
  };
  A["map-up"] = (el) => { const i = Number(el.dataset.i), cut = m.path.splice(i); if (cut[0]) m.group = cut[0].back; rerender(); };
  A["map-cell"] = (el) => { state.overlay = { type: "mapcell", r: el.dataset.r, c: el.dataset.c }; RP.renderOverlay(); };
  A["map-options"] = (el) => RP.openMenu(el, page.root(), { align: "right", cls: "menu-filter" });
  A["map-page"] = (el) => RP.refreshMenu(page[el.dataset.page]());
  A["map-size"] = (el) => { set("size", el.dataset.v); rerender(); };
  A["map-color"] = (el) => { set("color", el.dataset.v); rerender(); };
  A["map-scope"] = (el) => { state.scope = el.dataset.v; RP.remember("scope", state.scope); m.path = []; rerender(); };
  A["map-retry"] = async () => { delete data.errors.map; data.map = null; RP.render(); await RP.ensureMap(); };
})();
