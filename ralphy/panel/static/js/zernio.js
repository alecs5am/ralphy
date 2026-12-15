/* Ralphy panel: Zernio (zernio.com). Official platform APIs behind one key: numbers, scheduled posting and the
   PROMPT comment -> DM funnel. Everything here hides itself when no key is set. */
(function () {
  "use strict";
  const RP = window.RP, { esc, icon } = RP, state = RP.state, data = RP.data, UI = RP.ui, V = RP.views, A = RP.actions;
  const tip = UI.tip;
  const MARK = "zernio:";

  RP.loadZernio = async (refresh = false) => {
    try { data.zernio = await RP.get(`/api/zernio${refresh ? "?refresh=1" : ""}`); delete data.errors.zernio; }
    catch (e) { data.errors.zernio = e; }
  };
  const z = () => (data.zernio?.configured ? data.zernio : null);
  const handleKey = (h) => String(h || "").replace(/^@/, "").toLowerCase();
  /* the Zernio account behind a Ralphy post (same platform and handle), if connected */
  RP.zernioFor = (post) => z()?.accounts?.find((a) => a.platform === post.platform && handleKey(a.handle) === handleKey(post.handle)) || null;
  RP.zernioCovers = (post) => !!RP.zernioFor(post);
  RP.isZernioPost = (post) => post.status === "uploading" && String(post.error || "").startsWith(MARK)
    && !!post.error.slice(MARK.length).trim();
  /* The local receipt keeps a video out of Drafts until sync resolves it. Only future
     deliveries extend the calendar, even if a past receipt is still waiting for sync. */
  RP.zernioQueue = (posts, now = Date.now()) => posts
    .filter((p) => RP.isZernioPost(p) && Date.parse(p.scheduled_at) > now)
    .sort((a, b) => Date.parse(a.scheduled_at) - Date.parse(b.scheduled_at));
  RP.zernioLabel = (post) => Date.parse(post.scheduled_at) > Date.now() ? "Scheduled on Zernio" : "Awaiting Zernio sync";
  UI.syncButton = () => {
    if (data.errors.zernio) return `<button class="btn btn-sm content-sync" data-act="zernio-refresh" aria-label="Retry Zernio" ${tip("Could not reach Zernio. Retry")}>${icon("refresh", "ic-s")}<span>Retry Zernio</span></button>`;
    if (!z()) return "";
    const syncing = state.busy["zernio:sync"];
    return `<button class="btn btn-sm content-sync" data-act="zernio-sync" aria-label="Sync Zernio" ${tip("Sync post results and numbers from Zernio")} ${syncing ? "disabled" : ""}>${syncing ? '<i class="spin"></i>' : icon("refresh", "ic-s")}<span>Sync Zernio</span></button>`;
  };

  /* a post Zernio will publish reads "Scheduled on Zernio", not a spinning upload */
  const baseGlyph = UI.postGlyph;
  UI.postGlyphFor = (post, cls = "") => (RP.isZernioPost(post) ? UI.glyph("accent", "calendar", cls, RP.zernioLabel(post)) : baseGlyph(post.status, cls));

  /* ---------- the account sheet block ---------- */
  V.zernioBlock = (slug) => {
    if (data.errors.zernio) return `<div class="sect">Zernio</div><div class="group"><div class="cell">${UI.glyph("warn", "exclaim")}<span class="grow ell">${esc(data.errors.zernio.message)}</span><button class="btn btn-sm" data-act="zernio-refresh">${icon("refresh", "ic-s")}Retry</button></div></div>`;
    if (!data.zernio) return "";
    if (!data.zernio.configured) {
      return `<div class="sect">Zernio</div><div class="group"><button class="cell" data-act="ask" data-text="${esc(`Set up Zernio for Ralphy: add ZERNIO_API_KEY to ${data.zernio.key_file} and connect the accounts at ${data.zernio.dashboard}`)}">${icon("link")}<span class="grow">Connect Zernio<span class="t-foot"> · official APIs for posting, numbers and comment DMs</span></span>${icon("send", "ic-s")}</button></div>`;
    }
    const mine = (data.zernio.accounts || []).filter((a) => a.account === slug);
    const f = data.zernio.funnel || {}, t = f.totals || {};
    const rows = mine.map((a) => `<div class="cell">${UI.plat(a.platform)}<span class="grow"><span class="ell">${esc(a.handle || a.username || UI.platName(a.platform))}</span><span class="t-foot">Connected through Zernio${a.rate_limited_until ? ` · rate limited until ${esc(RP.time(a.rate_limited_until))}` : ""}</span></span>${UI.glyph(a.status === "active" ? "ok" : "warn", a.status === "active" ? "check" : "exclaim", "", a.status)}</div>`);
    if (!mine.length) rows.push(`<a class="cell" href="${esc(data.zernio.dashboard)}" target="_blank" rel="noopener">${icon("plus")}<span class="grow">Connect a platform on Zernio</span>${icon("ext", "ic-s")}</a>`);
    if (mine.some((a) => a.platform === "instagram") && f.automations) {
      const busy = state.busy["zernio:audit"];
      const sub = [`${f.active}/${f.automations} reels`, `${RP.compact(t.triggered || 0)} asked`, `${RP.compact(t.dmsSent || 0)} DMs sent`, t.dmsFailed ? `${t.dmsFailed} failed` : "", t.read ? `${RP.compact(t.read)} read` : ""].filter(Boolean).join(" · ");
      rows.push(`<div class="cell">${icon("comment")}<span class="grow"><span class="ell">PROMPT → DM</span><span class="t-foot">${esc(sub)}${f.unbound?.length ? ` · ${f.unbound.length} unbound!` : ""}</span></span>
        <button class="btn btn-sm" data-act="zernio-audit" ${busy ? "disabled" : ""} ${tip("Find PROMPT comments without a DM or a reply and answer them")}>${busy ? '<i class="spin"></i>' : icon("check", "ic-s")}Check comments</button></div>`);
    }
    const syncing = state.busy["zernio:sync"];
    return `<div class="sect">Zernio<span class="n">${data.zernio.at ? esc(RP.ago(data.zernio.at)) : ""}</span>
        <button class="ibtn sect-x" data-act="zernio-sync" ${syncing ? "disabled" : ""} aria-label="Update the numbers from Zernio" ${tip("Update the numbers and post outcomes from Zernio")}>${syncing ? '<i class="spin"></i>' : icon("refresh")}</button>
        <a class="ibtn sect-x" href="${esc(data.zernio.dashboard)}" target="_blank" rel="noopener" aria-label="Open Zernio" ${tip("Open the Zernio dashboard")}>${icon("ext")}</a></div>
      <div class="group">${rows.join("")}</div>`;
  };

  /* ---------- post menu items ---------- */
  RP.zernioPostItems = (group) => {
    if (group.length !== 1) return "";
    const post = group[0];
    if (!RP.zernioCovers(post) || !["planned", "approved", "failed", "needs_login"].includes(post.status)) return "";
    const future = post.scheduled_at && new Date(post.scheduled_at) > new Date(Date.now() + 2 * 60e3);
    return `${future ? `<button class="mi" data-act="zernio-schedule" data-post="${esc(post.id)}">${icon("calendar", "ic-s")}<span class="mi-l">Schedule on Zernio<small>${esc(RP.stamp(post.scheduled_at))} · publishes from Zernio's servers</small></span></button>` : ""}
      <button class="mi" data-act="zernio-now" data-post="${esc(post.id)}">${icon("publish", "ic-s")}<span class="mi-l">Publish now via Zernio</span></button><hr class="sep">`;
  };

  /* ---------- actions ---------- */
  const run = async (key, fn) => {
    state.busy[key] = true; RP.repaint();
    try { return await fn(); }
    catch (e) { RP.toast(e.message, "exclaim", "is-bad"); return null; }
    finally { delete state.busy[key]; RP.repaint(); }
  };
  A["zernio-refresh"] = async () => { delete data.errors.zernio; await RP.loadZernio(true); RP.repaint(); };
  A["zernio-sync"] = () => run("zernio:sync", async () => {
    const r = await RP.post("/api/zernio/sync");
    const written = (r.stats?.accounts || []).reduce((n, a) => n + (a.written || 0), 0), posts = (r.posts || []).length;
    await Promise.all([RP.loadAccounts(), RP.loadContent(), RP.loadZernio(true)]);
    const open = state.viewer?.id; if (open) { await RP.loadDetail(open); RP.viewerRefresh?.(); }
    RP.toast(written || posts ? `${RP.plural(written, "post")} updated${posts ? ` · ${RP.plural(posts, "outcome")}` : ""}` : "Numbers are up to date");
  });
  A["zernio-audit"] = () => run("zernio:audit", async () => {
    const r = await RP.post("/api/zernio/audit");
    const head = (r.lines || []).find((l) => /PROMPT comments/.test(l)) || "Checked";
    const sent = (r.lines || []).filter((l) => /DM sent|public reply posted/.test(l)).length;
    await RP.loadZernio(true);
    RP.toast(sent ? `${head.replace(/;.*/, "")} · ${sent} answered now` : head);
  });
  const schedule = (id, now) => run(`post:${id}`, async () => {
    RP.closeMenu();
    const r = await RP.post(`/api/zernio/posts/${encodeURIComponent(id)}/schedule`, { now });
    await Promise.all([RP.loadAccounts(), RP.loadContent()]);
    RP.toast(r.status === "published" ? "Published" : now ? "Sent to Zernio" : "Scheduled on Zernio");
  });
  A["zernio-schedule"] = (el, e) => { e?.stopPropagation(); schedule(el.dataset.post, false); };
  A["zernio-now"] = (el, e) => {
    e?.stopPropagation();
    if (!window.confirm("Publish this video now through Zernio?")) { RP.closeMenu(); return; }
    schedule(el.dataset.post, true);
  };
})();
