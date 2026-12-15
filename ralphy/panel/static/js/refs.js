/* Ralphy panel: References, a page under Content. Every pulled reference to watch one by one (arrows, swipe or a
   two-finger swipe), pick or skip, file under a rubric and comment on. The review lands in
   <account>/refs/review.json, where the agent reads it. Delete takes a reference off the page at once and erases
   its folder when the Undo toast is gone. */
(function () {
  "use strict";
  const RP = window.RP, { esc, icon } = RP, state = RP.state, data = RP.data, UI = RP.ui, V = RP.views, A = RP.actions;
  const tip = UI.tip;
  const kept = (key, fallback) => { try { const v = localStorage.getItem(`ralphy-panel:${key}`); return v == null ? fallback : JSON.parse(v); } catch { return fallback; } };
  const r = (state.refs = { filter: kept("refs-filter", "all"), tag: "all", sort: kept("refs-sort", "liked"), muted: kept("refs-muted", false) });
  state.refView = null;
  data.refs = null;

  const RUBRICS = ["Specimen", "Type Machine", "Sigil", "Manifesto", "Other"];
  const TAGS = { ascii: "ASCII and dither", gothic: "Gothic", game: "Game devlogs", motion: "Motion", ui: "UI and AI tools", "3d": "3D", life: "Lifestyle", own: "Own", other: "Other" };
  const FILTERS = [["all", "All"], ["todo", "To review"], ["pick", "Picked"], ["skip", "Skipped"]];
  const SORTS = [["liked", "Liked order"], ["likes", "Most liked"], ["newest", "Newest"]];
  const byId = (id) => (data.refs || []).find((x) => x.id === id) || null;
  const handle = (ref) => (ref.handle ? `@${ref.handle}` : ref.author || ref.slug);

  /* ---------- the list ---------- */
  const scoped = () => (data.refs || []).filter((x) => state.scope === "all" || x.account === state.scope)
    .filter((x) => { const q = state.query.trim().toLowerCase(); return !q || `${x.handle} ${x.author} ${x.caption} ${x.slug}`.toLowerCase().includes(q); });
  const passes = (x, f) => f === "all" || (f === "todo" ? !x.review.status : x.review.status === f);
  const SORT = {
    liked: (a, b) => (a.liked_rank ?? Infinity) - (b.liked_rank ?? Infinity) || String(b.pulled_at || "").localeCompare(String(a.pulled_at || "")),
    likes: (a, b) => (b.likes ?? -1) - (a.likes ?? -1),
    newest: (a, b) => String(b.published_at || "").localeCompare(String(a.published_at || "")),
  };
  RP.visibleRefs = () => scoped().filter((x) => passes(x, r.filter) && (r.tag === "all" || x.review.tags.includes(r.tag))).sort(SORT[r.sort] ?? SORT.liked);

  const glyph = (x) => x.review.status === "pick" ? UI.glyph("ok", "check", "p-state", "Picked") : x.review.status === "skip" ? UI.glyph("soft", "x", "p-state", "Skipped") : "";
  const card = (x) => `<article class="card rf-card ${x.review.status === "skip" ? "is-skip" : ""}" tabindex="0" role="button" data-act="ref-open" data-id="${esc(x.id)}" draggable="true" data-drag-path="${esc(x.path)}" data-drag-label="${esc(handle(x))}" aria-label="${esc([handle(x), x.review.status === "pick" ? "picked" : x.review.status === "skip" ? "skipped" : "", x.review.rubric || ""].filter(Boolean).join(", "))}">
      <div class="poster ${x.poster ? "" : "is-empty"}">${x.poster ? `<img src="${esc(x.poster)}" alt="" loading="lazy" decoding="async" onerror="this.remove()">` : `<div class="p-empty">${icon("link", "ic-l")}<span>No video</span></div>`}
        ${glyph(x)}
        <button class="rf-del" data-act="ref-delete" data-id="${esc(x.id)}" aria-label="Delete ${esc(handle(x))}" ${tip("Delete  ⌫")}>${icon("trash")}</button>
        <div class="p-meta">${x.review.comments.length ? `<span class="p-cap" ${tip(RP.plural(x.review.comments.length, "comment"))}>${icon("comment")}${x.review.comments.length}</span>` : ""}${x.likes != null ? `<span class="p-cap">${icon("heart")}${RP.compact(x.likes)}</span>` : ""}${x.duration ? `<span class="p-cap p-dur">${RP.dur(x.duration)}</span>` : ""}</div>
      </div>
      <div class="card-t">${esc(handle(x))}</div>
      ${x.review.rubric ? `<div class="rf-rub ell">${esc(x.review.rubric)}</div>` : ""}
    </article>`;

  V.refs = () => {
    if (data.errors.refs) return UI.empty({ iconName: "exclaim", title: "Can't read the references", text: data.errors.refs.message });
    if (!data.refs) return '<div class="skeleton grid">' + '<div class="card"><div class="poster"></div></div>'.repeat(10) + "</div>";
    const base = scoped(), tagged = base.filter((x) => r.tag === "all" || x.review.tags.includes(r.tag));
    const n = Object.fromEntries(FILTERS.map(([f]) => [f, tagged.filter((x) => passes(x, f)).length]));
    const tags = [...new Set(base.flatMap((x) => x.review.tags))].sort((a, b) => Object.keys(TAGS).indexOf(a) - Object.keys(TAGS).indexOf(b));
    const list = RP.visibleRefs(), picked = base.filter((x) => x.review.status === "pick").length;
    const owners = [...new Set((data.refs || []).map((x) => x.account))];
    const ctl = `<div class="ctl" id="ctl">${UI.seg({ key: "rfilter", label: "Show", act: "refs-filter", value: r.filter, options: FILTERS.map(([v, l]) => [v, l, n[v]]) })}
      <div class="ctl-actions rf-actions">
        ${owners.length > 1 ? UI.select({ value: owners.includes(state.scope) ? state.scope : "all", act: "refs-scope", label: "Account", align: "right", options: [["all", "All accounts"], ...owners.map((a) => [a, RP.face(a).name, String((data.refs || []).filter((x) => x.account === a).length)])] }) : ""}
        ${tags.length ? UI.select({ value: r.tag, act: "refs-tag", label: "Type", align: "right", options: [["all", "All types"], ...tags.map((t) => [t, TAGS[t] || t, String(base.filter((x) => x.review.tags.includes(t)).length)])] }) : ""}
        ${UI.select({ value: r.sort, act: "refs-sort", label: "Order", align: "right", options: SORTS })}
        <button class="btn btn-sm btn-tint" data-act="refs-review" ${list.length ? "" : "disabled"} ${tip("Watch them one by one")}>${icon("play", "ic-s")}Review</button>
      </div></div>`;
    if (!data.refs.length) return ctl + UI.empty({ iconName: "bookmark", title: "No references yet", text: "Pulled references land in <account>/refs", actions: `<button class="btn btn-tint" data-act="ask" data-text="Find trending references for my account and pull them into refs/ with ralphy tool pull.">${icon("send", "ic-s")}Copy for the agent</button>` });
    if (!list.length) return ctl + UI.empty({ iconName: "search", title: "Nothing here", actions: `<button class="btn" data-act="refs-reset">Show all</button>` });
    const foot = picked ? `<div class="rf-foot"><span class="t-foot">${RP.plural(picked, "pick")} saved in refs/review.json</span><button class="btn btn-sm" data-act="ask" data-text="${esc(planAsk())}" ${tip("Copies the request for the agent")}>${icon("send", "ic-s")}Plan from picks</button></div>` : "";
    return ctl + `<div class="grid rf-grid" id="grid">${list.map(card).join("")}</div>${foot}`;
  };
  const planAsk = () => {
    const accounts = [...new Set(scoped().filter((x) => x.review.status === "pick").map((x) => x.account))];
    return `Read my reference review (${accounts.map((a) => `${data.home}/${a}/refs/review.json`).join(", ")}): the picked references, their rubrics and my comments. Draft the content plan from the picks.`;
  };

  /* ---------- the review stage ---------- */
  const root = () => document.querySelector("#refview-root");
  const current = () => (state.refView ? byId(state.refView.ids[state.refView.i]) : null);
  const viewerHtml = (ref, dir) => {
    const v = state.refView, n = v.ids.length;
    return `<div class="rv ${dir ? `rv-from-${dir}` : ""}" role="dialog" aria-modal="true" aria-label="Reference ${v.i + 1} of ${n}">
      <div class="rv-stage" id="rv-stage">
        ${ref.poster ? `<img class="v-ambient" src="${esc(ref.poster)}" alt="" onerror="this.remove()">` : ""}
        <div class="rv-top"><button class="ibtn" data-act="ref-close" aria-label="Close" ${tip("Close  Esc")}>${icon("x")}</button><span class="v-pos t-num grow">${v.i + 1} / ${n}</span>
          <button class="ibtn" data-act="ref-mute" aria-pressed="${r.muted}" aria-label="${r.muted ? "Sound on" : "Mute"}" ${tip(r.muted ? "Sound on  M" : "Mute  M")}>${icon(r.muted ? "mute" : "volume")}</button></div>
        <div class="rv-player">
          <button class="v-nav" data-act="ref-step" data-d="-1" ${v.i === 0 ? "disabled" : ""} aria-label="Previous" ${tip("Previous  ←")}>${icon("left")}</button>
          <div class="rv-frame"><div class="v-screens rv-screen">
            ${ref.video ? `<video id="rv-video" src="${esc(ref.video)}" ${ref.poster ? `poster="${esc(ref.poster)}"` : ""} playsinline loop autoplay ${r.muted ? "muted" : ""}></video><button class="bigplay" data-act="ref-play" aria-label="Play or pause"><i>${icon("play")}</i></button>`
              : `<a class="rv-novideo" href="${esc(ref.url || "#")}" target="_blank" rel="noopener">${icon("ext", "ic-l")}<span>Only a link: open the source</span></a>`}
          </div></div>
          <button class="v-nav" data-act="ref-step" data-d="1" ${v.i >= n - 1 ? "disabled" : ""} aria-label="Next" ${tip("Next  →")}>${icon("right")}</button>
        </div>
        <div class="rv-progress" aria-hidden="true"><i id="rv-bar"></i></div>
      </div>
      <aside class="rv-side" id="rv-side">${sideHtml(ref)}</aside>
    </div>`;
  };
  const sideHtml = (ref) => {
    const rv = ref.review, draft = state.refView?.drafts?.[ref.id] || "";
    const meta = [ref.published_at ? RP.date(ref.published_at) : "", ref.duration ? RP.dur(ref.duration) : "", ref.liked_rank ? `liked #${ref.liked_rank}` : ""].filter(Boolean).join(" · ");
    return `<div class="rv-head"><div class="grow"><div class="rv-author">${ref.platform ? UI.plat(ref.platform) : ""}<a class="ell" href="${esc(ref.author_url || ref.url || "#")}" target="_blank" rel="noopener">${esc(handle(ref))}</a></div>
        ${meta ? `<div class="t-foot">${esc(meta)}</div>` : ""}</div>
        ${ref.url ? `<a class="ibtn" href="${esc(ref.url)}" target="_blank" rel="noopener" aria-label="Open the original" ${tip("Open the original")}>${icon("ext")}</a>` : ""}</div>
      ${UI.metrics({ views: ref.views, likes: ref.likes, comments: ref.comments })}
      ${ref.caption ? `<div class="rv-cap" data-act="ref-cap" ${tip("Show all")}>${esc(ref.caption)}</div>` : ""}
      <div class="rv-decide">
        <button class="btn rv-pick ${rv.status === "pick" ? "is-on" : ""}" data-act="ref-status" data-v="pick" aria-pressed="${rv.status === "pick"}" ${tip("Pick  P")}>${icon("check", "ic-s")}${rv.status === "pick" ? "Picked" : "Pick"}</button>
        <button class="btn rv-skip ${rv.status === "skip" ? "is-on" : ""}" data-act="ref-status" data-v="skip" aria-pressed="${rv.status === "skip"}" ${tip("Skip  X")}>${icon("x", "ic-s")}${rv.status === "skip" ? "Skipped" : "Skip"}</button>
        <button class="btn rv-del" data-act="ref-delete" data-id="${esc(ref.id)}" aria-label="Delete" ${tip("Delete  ⌫")}>${icon("trash")}</button>
      </div>
      <div class="rv-rubrics" role="radiogroup" aria-label="Rubric">${RUBRICS.map((name, i) => `<button class="rv-chip" role="radio" aria-checked="${rv.rubric === name}" data-act="ref-rubric" data-v="${esc(name)}" ${tip(`${name}  ${i + 1}`)}>${esc(name)}</button>`).join("")}</div>
      ${rv.tags.length ? `<div class="rv-tags">${rv.tags.map((t) => `<span>${esc(TAGS[t] || t)}</span>`).join("")}</div>` : ""}
      <div class="rv-notes">
        ${rv.comments.map((c, i) => `<div class="rv-note"><div class="rv-note-t">${esc(c.text)}</div><div class="rv-note-m t-foot"><span>${c.at ? esc(RP.ago(c.at)) : ""}</span><button class="ibtn ibtn-xs" data-act="ref-uncomment" data-i="${i}" aria-label="Delete the comment" ${tip("Delete")}>${icon("x", "ic-s")}</button></div></div>`).join("")}
        <div class="rv-compose"><textarea id="rv-input" rows="2" placeholder="What to take from it, how to remake it" aria-label="Comment">${esc(draft)}</textarea>
          <button class="rv-send" data-act="ref-comment" aria-label="Save the comment" ${tip("Save  Enter")} ${draft.trim() ? "" : "disabled"}>${icon("up")}</button></div>
        <div class="rv-hint t-foot">Saved on Enter or when you move on · Shift+Enter for a new line</div>
      </div>
      <div class="rv-foot"><span class="rv-keys t-foot">← → move · P pick · X skip · ⌫ delete · 1–5 rubric · C comment</span>
        <button class="btn btn-sm" data-act="ask" data-text="${esc(refAsk(ref))}" ${tip("Copies the request for the agent")}>${icon("send", "ic-s")}Copy for the agent</button></div>`;
  };
  const refAsk = (ref) => {
    const notes = ref.review.comments.map((c) => c.text).join(" / ");
    return `Reverse the reference ${ref.path} into a new ${ref.account} video${ref.review.rubric ? ` for the ${ref.review.rubric} rubric` : ""}.${notes ? ` My notes: ${notes}` : ""}`;
  };

  /* A video still loading keeps its file open, and Windows will not move a folder with an open file in it. */
  const releaseVideo = () => { const v = document.querySelector("#rv-video"); if (v) { v.pause(); v.removeAttribute("src"); v.load(); } };
  const show = (dir = "") => {
    const ref = current(), el = root(); if (!ref || !el) return;
    releaseVideo();
    el.innerHTML = viewerHtml(ref, dir);
    document.getElementById("workspace").inert = true;
    bind();
    el.querySelector("#rv-stage")?.focus?.({ preventScroll: true });
  };
  const sideRefresh = () => {
    const ref = current(), side = document.querySelector("#rv-side"); if (!ref || !side) return;
    const typing = document.activeElement?.id === "rv-input" ? document.activeElement : null, sel = typing && [typing.selectionStart, typing.selectionEnd];
    side.innerHTML = sideHtml(ref); bindInput();
    if (typing) { const ta = document.querySelector("#rv-input"); ta?.focus(); ta?.setSelectionRange(...sel); }  // keep the caret where it was
  };
  /* replaceState moves the hash without a hashchange; state.route follows, or a later refsRoute would jump back */
  const markRef = (id) => { history.replaceState(null, "", RP.href({ tab: "refs", ref: id })); state.route = RP.parse(location.hash); };
  RP.closeRefView = () => {
    if (!state.refView) return;
    releaseVideo();
    state.refView = null; const el = root(); if (el) el.innerHTML = "";
    document.getElementById("workspace").inert = false;
  };
  const openAt = (id) => {
    const ids = RP.visibleRefs().map((x) => x.id);
    const list = ids.includes(id) ? ids : (data.refs || []).map((x) => x.id);
    state.refView = { ids: list, i: Math.max(0, list.indexOf(id)), drafts: state.refView?.drafts || {} };
    show();
  };
  /* the hash names the open reference: #/refs/<account>/<slug> */
  RP.refsRoute = (route) => {
    if (route.tab !== "refs" || !route.ref) { RP.closeRefView(); return; }
    if (!data.refs) return;
    if (state.refView && state.refView.ids[state.refView.i] === route.ref) return;
    if (state.refView && state.refView.ids.includes(route.ref)) { state.refView.i = state.refView.ids.indexOf(route.ref); show(); return; }
    if (byId(route.ref)) openAt(route.ref); else RP.go({ tab: "refs" }, true);
  };
  const step = (d) => {
    const v = state.refView; if (!v) return;
    const i = v.i + d; if (i < 0 || i >= v.ids.length) return;
    commitDraft(); v.i = i;
    markRef(v.ids[i]);
    show(d > 0 ? "right" : "left");
  };
  /* The box's text is the next comment: Enter, the send button, moving on, closing or leaving the page saves it. */
  const commitDraft = () => {
    const ta = document.querySelector("#rv-input"), ref = current(), text = ta?.value.trim();
    if (ref && text) comment(ref, text);
  };

  /* ---------- gestures: drag or swipe the stage, or swipe sideways on a trackpad ---------- */
  function bind() {
    const stage = document.querySelector("#rv-stage"), video = document.querySelector("#rv-video"), bar = document.querySelector("#rv-bar");
    if (video) {
      video.muted = r.muted;
      video.addEventListener("timeupdate", () => { if (video.duration) bar.style.width = `${(video.currentTime / video.duration) * 100}%`; });
      video.addEventListener("play", () => video.parentElement.classList.remove("is-paused"));
      video.addEventListener("pause", () => video.parentElement.classList.add("is-paused"));
      video.play?.().catch(() => video.parentElement.classList.add("is-paused"));
    }
    if (stage) {
      stage.tabIndex = -1;
      let start = null;
      stage.addEventListener("pointerdown", (e) => { if (e.target.closest("button:not(.bigplay), a")) return; start = { x: e.clientX, y: e.clientY }; });
      stage.addEventListener("pointerup", (e) => {
        if (!start) return;
        const dx = e.clientX - start.x, dy = e.clientY - start.y; start = null;
        if (Math.abs(dx) > 48 && Math.abs(dx) > Math.abs(dy) * 1.3) { RP.refSwiped = Date.now(); step(dx < 0 ? 1 : -1); }
      });
      let acc = 0, lastWheel = 0;
      stage.addEventListener("wheel", (e) => {
        if (Math.abs(e.deltaX) <= Math.abs(e.deltaY)) return;
        e.preventDefault(); acc += e.deltaX;
        const now = Date.now();
        if (Math.abs(acc) > 60 && now - lastWheel > 450) { lastWheel = now; const d = acc > 0 ? 1 : -1; acc = 0; step(d); }
      }, { passive: false });
    }
    bindInput();
  }
  function bindInput() {
    const ta = document.querySelector("#rv-input"), send = document.querySelector(".rv-send"); if (!ta) return;
    ta.addEventListener("input", () => {
      const ref = current(); if (ref && state.refView) state.refView.drafts[ref.id] = ta.value;
      if (send) send.disabled = !ta.value.trim();
    });
    ta.addEventListener("keydown", (e) => {
      if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); commitDraft(); }
    });
  }

  /* ---------- writes: optimistic, then the server's copy; a refused write rolls back and says why ---------- */
  const failed = (e, what) => RP.toast(`${what}: ${e.message || "no answer"}${e.hint ? `. ${e.hint}` : ""}`, "exclaim", "is-bad");
  const reviewUrl = (ref) => `/api/refs/${encodeURIComponent(ref.account)}/${encodeURIComponent(ref.slug)}/review`;
  const save = async (ref, changes, local, undo) => {
    const before = JSON.parse(JSON.stringify(ref.review));
    local(ref.review); sideRefresh(); RP.repaintRefs();
    try {
      const body = await RP.post(reviewUrl(ref), changes);
      Object.assign(ref, body.ref);
    } catch (e) {
      ref.review = before; undo?.(); failed(e, "Not saved");
    }
    sideRefresh(); RP.repaintRefs();
  };
  RP.repaintRefs = () => { if (state.route.tab === "refs") { const main = document.querySelector("#main"), top = main.scrollTop; main.innerHTML = V.refs(); main.scrollTop = top; } };
  const setStatus = (value) => { const ref = current(); if (!ref) return; const next = ref.review.status === value ? null : value; save(ref, { status: next }, (rv) => { rv.status = next; }); };
  const setRubric = (name) => { const ref = current(); if (!ref) return; const next = ref.review.rubric === name ? null : name; save(ref, { rubric: next }, (rv) => { rv.rubric = next; }); };
  const comment = (ref, text) => {
    if (state.refView) delete state.refView.drafts[ref.id];
    save(ref, { comment: text }, (rv) => { rv.comments = [...rv.comments, { at: new Date().toISOString(), text }]; }, () => {
      const v = state.refView; if (!v) return;  // a comment that was not saved goes back into the box, never lost
      v.drafts[ref.id] = v.drafts[ref.id] ? `${text}\n${v.drafts[ref.id]}` : text;
    });
  };
  /* ---------- delete: the card goes at once; the folder is erased when the Undo toast is gone ---------- */
  const UNDO_MS = 6000;
  const pending = new Map();  // ref id -> { ref, at, vi, timer }: gone from the page, not yet from the disk
  const putBack = (ref, at, vi) => {
    const list = data.refs || (data.refs = []);
    if (!list.some((x) => x.id === ref.id)) list.splice(Math.min(Math.max(at, 0), list.length), 0, ref);
    const v = state.refView;
    if (v && vi >= 0) {
      if (!v.ids.includes(ref.id)) v.ids.splice(Math.min(vi, v.ids.length), 0, ref.id);
      v.i = v.ids.indexOf(ref.id);
      markRef(ref.id);
      show("left");
    }
    RP.repaintRefs();
  };
  const erase = async (id, keepalive = false) => {
    const job = pending.get(id); if (!job) return;
    clearTimeout(job.timer); pending.delete(id);
    try { await RP.post(`/api/refs/${encodeURIComponent(job.ref.account)}/${encodeURIComponent(job.ref.slug)}/delete`, {}, { keepalive }); }
    catch (e) { putBack(job.ref, job.at, job.vi); failed(e, "Not deleted"); }
  };
  window.addEventListener("pagehide", () => {  // closing or reloading the tab still lands waiting deletes and the typed comment
    for (const id of [...pending.keys()]) erase(id, true);
    const ta = document.querySelector("#rv-input"), ref = current(), text = ta?.value.trim();
    if (ref && text) RP.post(reviewUrl(ref), { comment: text }, { keepalive: true }).catch(() => {});
  });
  const removeRef = (ref, { refocus = false } = {}) => {
    if (!ref || pending.has(ref.id)) return;
    const list = data.refs || [], at = list.indexOf(ref), v = state.refView, vi = v ? v.ids.indexOf(ref.id) : -1;
    const shown = RP.visibleRefs(), si = shown.indexOf(ref), nextCard = (shown[si + 1] || shown[si - 1])?.id;
    if (vi >= 0 && vi === v.i) releaseVideo();
    if (at >= 0) list.splice(at, 1);
    if (vi >= 0) {
      v.ids.splice(vi, 1); delete v.drafts[ref.id];
      if (vi < v.i) v.i -= 1;
      if (!v.ids.length) RP.go({ tab: "refs" });
      else { v.i = Math.min(v.i, v.ids.length - 1); markRef(v.ids[v.i]); show("right"); }
    }
    RP.repaintRefs();
    if (refocus && nextCard) document.querySelector(`#grid [data-id="${CSS.escape(nextCard)}"]`)?.focus();
    pending.set(ref.id, { ref, at, vi, timer: setTimeout(() => erase(ref.id), UNDO_MS) });
    RP.toast(`Deleted ${handle(ref)}`, "trash", "", { label: "Undo", act: "ref-undo", data: { id: ref.id }, ms: UNDO_MS });
  };
  const undoDelete = (id) => {
    const job = pending.get(id); if (!job) return;
    clearTimeout(job.timer); pending.delete(id); RP.hideToast();
    putBack(job.ref, job.at, job.vi);
  };

  const togglePlay = () => { const v = document.querySelector("#rv-video"); if (!v) return; if (v.paused) v.play().catch(() => {}); else v.pause(); };
  const toggleMute = () => { r.muted = !r.muted; RP.remember("refs-muted", r.muted); const v = document.querySelector("#rv-video"); if (v) v.muted = r.muted; const b = document.querySelector('[data-act="ref-mute"]'); if (b) { b.setAttribute("aria-pressed", String(r.muted)); b.innerHTML = icon(r.muted ? "mute" : "volume"); } };

  /* ---------- keys on this page; main.js asks first. The letter keys are the Latin ones (P X M K C); any other
     letter typed on the stage starts a comment, so typing Russian never picks or skips anything. ---------- */
  RP.refsKey = (e) => {
    if (state.route.tab !== "refs" || document.querySelector("#menus .menu")) return false;
    const t = e.target, k = e.key, code = e.code, del = k === "Delete" || k === "Backspace";
    const field = t?.closest?.("input, textarea, [contenteditable]");
    if ((e.metaKey || e.ctrlKey) && !e.shiftKey && !e.altKey && code === "KeyZ" && !field) {  // the latest delete still waiting
      const last = [...pending.keys()].pop();
      if (last) { undoDelete(last); e.preventDefault(); return true; }
      return false;
    }
    if (!state.refView) {  // the grid: Delete on a focused card
      const cardEl = del && !field && !e.metaKey && !e.ctrlKey && !e.altKey ? t?.closest?.(".rf-card") : null;
      if (!cardEl) return false;
      removeRef(byId(cardEl.dataset.id), { refocus: true }); e.preventDefault(); return true;
    }
    if (t?.id === "rv-input") { if (k === "Escape") { t.blur(); e.preventDefault(); return true; } return false; }
    if (field || e.metaKey || e.ctrlKey || e.altKey) return false;
    if (k === "Escape") { A["ref-close"](); return true; }
    if (k === "ArrowLeft" || k === "ArrowRight") { step(k === "ArrowLeft" ? -1 : 1); e.preventDefault(); return true; }
    if (del) { removeRef(current()); e.preventDefault(); return true; }
    const letter = k.length === 1 ? k.toLowerCase() : "";
    if (k === " " || letter === "k") { if (k === " " && t?.closest?.("button:not(.bigplay)")) return false; togglePlay(); e.preventDefault(); return true; }
    if (letter === "m") { toggleMute(); return true; }
    if (letter === "p") { setStatus("pick"); return true; }
    if (letter === "x") { setStatus("skip"); return true; }
    if (/^[1-5]$/.test(k)) { setRubric(RUBRICS[Number(k) - 1]); return true; }
    if (letter === "c" || k === "Enter") { if (k === "Enter" && t?.closest?.("button, a")) return false; document.querySelector("#rv-input")?.focus(); e.preventDefault(); return true; }
    if (/^\p{L}$/u.test(k)) { document.querySelector("#rv-input")?.focus(); return true; }  // no preventDefault: the letter lands in the box
    return k === "/" || /^[0-9]$/.test(k);  // nothing behind the stage (search, sections) reacts while it is open
  };

  /* ---------- actions ---------- */
  A["refs-filter"] = (el) => { r.filter = el.dataset.v; RP.remember("refs-filter", r.filter); RP.render({ keepScroll: true }); };
  A["refs-tag"] = ({ value }) => { r.tag = value; RP.render({ keepScroll: true }); };
  A["refs-scope"] = ({ value }) => { state.scope = value; RP.remember("scope", value); RP.render(); };
  A["refs-sort"] = ({ value }) => { r.sort = value; RP.remember("refs-sort", value); RP.render({ keepScroll: true }); };
  A["refs-reset"] = () => { r.filter = "all"; r.tag = "all"; state.query = ""; RP.render(); };
  A["refs-review"] = () => { const list = RP.visibleRefs(); const first = list.find((x) => !x.review.status) || list[0]; if (first) RP.go({ tab: "refs", ref: first.id }); };
  A["ref-open"] = (el) => { if (RP.dragging) return; RP.go({ tab: "refs", ref: el.dataset.id }); };
  A["ref-close"] = () => { commitDraft(); RP.go({ tab: "refs" }); };
  A["ref-comment"] = () => { commitDraft(); document.querySelector("#rv-input")?.focus(); };
  A["ref-step"] = (el) => step(Number(el.dataset.d));
  A["ref-play"] = () => { if (Date.now() - (RP.refSwiped || 0) < 400) return; togglePlay(); };
  A["ref-mute"] = () => toggleMute();
  A["ref-status"] = (el) => setStatus(el.dataset.v);
  A["ref-rubric"] = (el) => setRubric(el.dataset.v);
  A["ref-uncomment"] = (el) => { const ref = current(), i = Number(el.dataset.i); if (!ref) return; save(ref, { delete_comment: i }, (rv) => { rv.comments = rv.comments.filter((_, j) => j !== i); }); };
  A["ref-cap"] = (el) => el.classList.toggle("is-open");
  A["ref-delete"] = (el) => removeRef(byId(el.dataset.id));
  A["ref-undo"] = (el) => undoDelete(el.dataset.id);

  RP.loadRefs = async () => { try { data.refs = (await RP.get("/api/refs")).refs.filter((x) => !pending.has(x.id)); delete data.errors.refs; } catch (e) { data.errors.refs = e; } };
  RP.ensureRefs = async () => { if (!data.refs && !data.errors.refs) { await RP.loadRefs(); if (state.route.tab === "refs") RP.render({ keepScroll: true }); } };
})();
