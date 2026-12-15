/* Ralphy panel: Content. Every video as a poster and a title; the account is a filter, never a label. */
(function () {
  "use strict";
  const RP = window.RP, { esc, icon } = RP, state = RP.state, data = RP.data, UI = RP.ui, V = RP.views, A = RP.actions;
  const c = state.content;

  const RENDERS = [["all", "All renders"], ["ready", "Ready", "ready"], ["work", "In work", "note"]];
  const POSTS = [["any", "All"], ["drafts", "Drafts"], ["zernio", "Zernio"], ["published", "Posted"],
    ["none", "Not posted", "circle", "muted"], ["planned", "Planned", "calendar", "accent"]];
  const HINTS = {
    drafts: "Unpublished videos outside the Zernio queue",
    zernio: "Sent to Zernio, including posts awaiting sync",
    none: "All unpublished videos, including scheduled posts",
    planned: "Local plans, approved posts and uploads, including Zernio",
  };
  const PLATFORMS = [["all", "All"], ["instagram", "Instagram"], ["youtube", "YouTube"], ["tiktok", "TikTok"], ["x", "X"]];
  const SORTS = [["work-order", "Work order"], ["newest", "Newest"], ["title", "Title"], ["number", "Number"]];
  const REVIEWS = [["last", "Last"], ["in-place", "In place"], ["only", "Only disliked"]];
  const APPROVALS = [["all", "All reviews"], ["liked", "Liked", "heart"], ["unreviewed", "Unreviewed", "unreviewed"]];
  const LAYOUTS = [["grid", "Grid", "grid"], ["list", "List", "list"]];
  const COMPACT_MENU = "content-filter-menu";
  const ACCOUNT_MENU = "content-account-menu";

  /* an account's videos: the ones in its folder and every video posted or planned to it */
  const inScope = (item) => !item.archived && !RP.account(item.account)?.archived &&
    (state.scope === "all" || item.account === state.scope || (item.post_accounts || []).includes(state.scope));
  const renderMatch = (item, view = c.view) => view === "all" || item.state === view;
  const postMatch = (item, posts = c.posts) => {
    switch (posts) {
      case "drafts": return !item.posts.published && !item.zernio;
      case "zernio": return !!item.zernio;
      case "planned": return item.posts.planned > 0;
      case "published": return item.posts.published > 0;
      case "none": return !item.posts.published;
      default: return true;
    }
  };
  const queryMatch = (item) => { const q = state.query.trim().toLowerCase(); return !q || `${item.title} ${item.id}`.toLowerCase().includes(q); };
  const byNewest = (a, b) => String(b.created_at || "").localeCompare(String(a.created_at || "")) || b.number - a.number;
  const GROUPS = ["Drafts", "In Zernio", "Posted", "Disliked"];
  const workGroup = (item) => {
    if (item.disliked && c.review !== "in-place") return 3;
    if (item.zernio && c.posts !== "published") return 1;
    return item.posts.published > 0 ? 2 : 0;
  };
  const groupTime = (item, group) => {
    if (group === 3) return item.disliked_ms ?? 0;
    if (group === 2) return item.last_posted_ms ?? 0;
    if (group === 1) return -Date.parse(item.zernio.scheduled_at) || 0;
    return Math.max(item.updated_ms || 0, Date.parse(item.created_at) || 0);
  };
  const byWorkOrder = (a, b) => {
    const first = workGroup(a), second = workGroup(b);
    return first - second || groupTime(b, second) - groupTime(a, first) || a.id.localeCompare(b.id);
  };
  const SORT = { newest: byNewest, title: (a, b) => UI.shortTitle(a.title).localeCompare(UI.shortTitle(b.title)), number: (a, b) => a.account.localeCompare(b.account) || a.number - b.number };
  const noPosts = { published: 0, planned: 0, attention: 0 };
  const scopedItems = (id = null) => {
    /* Use the same destination scope for receipts and publication counts. A cross-post
       can be queued for one account or platform and still be a draft for another. */
    const held = new Map(), now = Date.now();
    for (const p of RP.allPosts()) {
      if (!RP.inPostScope(p) || !RP.isZernioPost(p)) continue;
      const prev = held.get(p.content);
      const time = Date.parse(p.scheduled_at), previous = Date.parse(prev?.scheduled_at);
      if (!prev || !Number.isFinite(previous) || (time > now && (previous <= now || time < previous))) held.set(p.content, p);
    }
    return (data.content || []).filter((item) => id ? item.id === id : inScope(item) && queryMatch(item)).map((item) => {
      const account = state.scope === "all" ? item : item.posts_by_account?.[state.scope];
      const scope = c.platform === "all" ? account : account?.posts_by_platform?.[c.platform];
      const posts = c.platform === "all" ? scope?.posts : scope;
      return { ...item, posts: posts || noPosts, views: scope?.views, last_posted_ms: scope?.last_posted_ms, zernio: held.get(item.id) };
    });
  };

  RP.isDraft = (item) => postMatch(item, "drafts");
  RP.viewerDraft = (id) => scopedItems(id).some(RP.isDraft);
  const reviewMatch = (item) => {
    if (c.approval === "liked") return !!item.liked;
    if (c.approval === "unreviewed") return !item.liked && !item.disliked;
    return c.review !== "only" || item.disliked;
  };
  const visible = (base) => {
    const filtered = base.filter((item) => reviewMatch(item) && renderMatch(item) && postMatch(item));
    if (c.sort === "work-order") return filtered.sort(byWorkOrder);
    const compare = SORT[c.sort] ?? byNewest;
    return filtered.sort((a, b) => {
      if (c.review === "last" && !!a.disliked !== !!b.disliked) return a.disliked ? 1 : -1;
      return compare(a, b);
    });
  };
  RP.visibleItems = () => visible(scopedItems());
  const withCounts = (options, items, match) => options.map(([value, name, glyph, tone]) =>
    [value, name, glyph, tone, items.filter((item) => match(item, value)).length]);
  const accountGroup = () => ({
    label: "Account", glyph: "user", action: "scope", selected: state.scope, attr: "scope",
    options: [["all", "All accounts"], ...(data.accounts || []).filter(a=>!a.archived).map((a) => [a.slug, a.name]),
      ...(state.route.tab !== "schedule" && data.inbox?.videos ? [["inbox", "Inbox"]] : [])],
  });
  const platformGroup = () => ({ label: "Platform", glyph: "platforms", action: "content-platform", selected: c.platform, options: PLATFORMS });
  const settings = (base) => [
    accountGroup(), platformGroup(),
    { label: "Render", glyph: "library", action: "content-view", selected: c.view,
      options: withCounts(RENDERS, base.filter((item) => reviewMatch(item) && postMatch(item)), renderMatch) },
    { label: "Posts", glyph: "calendar", action: "content-posts", selected: c.posts,
      options: withCounts(POSTS, base.filter((item) => reviewMatch(item) && renderMatch(item)), postMatch) },
    { label: "Disliked", glyph: "dislike", action: "content-review", selected: c.review, options: REVIEWS },
    { label: "Sort", glyph: "sort", action: "content-sort", selected: c.sort, options: SORTS },
    { label: "Layout", glyph: "grid", action: "content-layout", selected: c.layout, options: LAYOUTS },
    { label: "Review", glyph: "heart", action: "content-approval", selected: c.approval, options: APPROVALS },
  ];
  const selection = ({ options, selected }) => options.find(([value]) => value === selected)?.[1] ?? options[0][1];
  const optionIcon = (group, [value, , glyph]) => {
    if (group.action === "content-platform") return RP.brand(value) || icon("platforms", "ic-s");
    if (group.action === "scope" && value !== "all") return icon("user", "ic-s");
    return glyph ? icon(glyph, "ic-s") : "";
  };
  const optionData = ({ action, attr = "v" }, value) => `data-act="${action}" data-${attr}="${esc(value)}"`;
  UI.accountChoice = () => {
    const group = accountGroup();
    return `<button id="${ACCOUNT_MENU}" class="btn btn-sm content-account" type="button" data-act="${ACCOUNT_MENU}" aria-haspopup="menu" aria-expanded="false">
      ${group.selected === "all" ? icon("accounts") : `<span class="account-initials" aria-hidden="true">${esc(RP.face(group.selected).monogram)}</span>`}<span class="ell">${esc(selection(group))}</span>${icon("down", "ic-s")}
    </button>`;
  };
  const choices = (group) => `<div class="content-options" role="group" aria-label="${esc(group.label)}">${group.options.map((option) => {
    const [value, name, , , count] = option;
    const onlyIcon = group.action === "content-layout" || (group.action === "content-platform" && value !== "all");
    const title = group.action === "content-layout" ? `${name} view` : name;
    const hint = group.action === "content-posts" ? HINTS[value] : onlyIcon ? title : "";
    return `<button id="${esc(`${group.action}-${value}`)}" class="content-option${onlyIcon ? " content-icon-option" : ""}" type="button" ${optionData(group, value)} aria-pressed="${group.selected === value}"
      ${onlyIcon ? `aria-label="${esc(title)}"` : ""} ${UI.tip(hint)}>${optionIcon(group, option)}${onlyIcon ? "" : `<span>${esc(name)}</span>`}${count == null ? "" : `<span class="content-count">${count}</span>`}</button>`;
  }).join("")}</div>`;
  UI.platformChoice = () => choices(platformGroup());
  UI.platformMenu = () => UI.select({ value: c.platform, act: "platform-pick", options: [["all", "All platforms"], ...PLATFORMS.slice(1)], label: "Platform", cls: "platform-select" });
  const clearable = () => c.view !== "all" || c.posts !== "any" || c.platform !== "all" || c.approval !== "all" || c.review === "only" || state.query;
  const toolbar = (base, total) => {
    const [, , , posts, , sort, layout] = settings(base);
    const primary = posts.options.slice(0, 4);
    const extra = !primary.some(([v]) => v === c.posts);
    const label = extra ? selection(posts) : c.review === "only" ? "Only disliked" : "Filters";
    const active = extra || c.review === "only" || c.view === "work";
    const filters = `<button id="${COMPACT_MENU}" class="btn content-filter-button${active ? " btn-tint" : ""}" type="button" data-act="${COMPACT_MENU}" aria-haspopup="menu" aria-expanded="false" aria-label="Filters" ${UI.tip("Filters and preferences")}>
      ${icon("sliders")}<span>${esc(label)}</span>
    </button>`;
    const toggle = (id, name, glyph, hint, pressed, action, value) =>
      `<button id="${id}-toggle" type="button" class="btn quick-filter" aria-pressed="${pressed}" data-act="${action}" data-v="${value}" ${UI.tip(hint)}>${icon(glyph)}<span>${name}</span></button>`;
    const status = choices({ ...posts, options: primary });
    const sortControl = UI.select({ value: c.sort, options: sort.options, act: "sort-pick", label: "Sort", cls: "popbtn-plain", align: "right", glyph: "sort" });
    return `<div class="ctl content-ctl" id="ctl">
      <div class="content-tools">
        ${status}
        <span class="content-total" role="status">${RP.plural(total, "video")}</span>
        <div class="quick-filters">
          ${toggle("ready", "Ready", "ready", "Only videos with a current render", c.view === "ready", "content-view", c.view === "ready" ? "all" : "ready")}
          ${toggle("liked", "Liked", "heart", "Videos you approved with a heart", c.approval === "liked", "content-approval", c.approval === "liked" ? "all" : "liked")}
          ${toggle("unreviewed", "Unreviewed", "unreviewed", "Videos without a like or dislike", c.approval === "unreviewed", "content-approval", c.approval === "unreviewed" ? "all" : "unreviewed")}
        </div>
        <div class="content-view-tools">${filters}${sortControl}${choices(layout)}</div>
      </div>
    </div>`;
  };

  V.content = () => {
    if (!data.content) return data.errors.content ? UI.empty({ iconName: "exclaim", title: "Can't read the library", text: data.errors.content.message }) : '<div class="skeleton grid">' + '<div class="card"><div class="poster"></div></div>'.repeat(10) + "</div>";
    if (!data.accounts || data.errors.accounts) return UI.empty({ iconName: "exclaim", title: "Can't check the posting queue",
      text: "Reload the accounts to see which videos are drafts.", actions: '<button class="btn" data-act="reload">Reload</button>' });
    const base = scopedItems(), list = visible(base), ctl = toolbar(base, list.length);
    const chips = [
      state.query && `<span class="chip">${icon("search", "ic-s")}${esc(state.query)}<button data-act="search-clear" aria-label="Clear search">${icon("x", "ic-s")}</button></span>`,
      c.view === "work" && `<span class="chip compact-render">In work<button data-act="content-view" data-v="all" aria-label="All renders">${icon("x", "ic-s")}</button></span>`,
    ].filter(Boolean).join("");
    const tags = chips ? `<div class="chips">${chips}</div>` : "";
    if (!data.content.length) return ctl + UI.empty({ iconName: "film", title: "No videos yet", text: "Ask the agent to copy a reference into a new video", actions: `<button class="btn btn-tint" data-act="ask" data-text="Find a trending reference for my account and reverse it into a new Ralphy video: ralphy trends --list, then ralphy content new.">${icon("send", "ic-s")}Copy for the agent</button>` });
    if (!list.length && c.review === "only") return ctl + tags + UI.empty({ iconName: "dislike",
      title: "No disliked videos in this view", actions: '<button class="btn" data-act="content-review" data-v="last">Show all reviews</button>' });
    if (!list.length && c.approval !== "all") return ctl + tags + UI.empty({
      iconName: c.approval === "liked" ? "heart" : "unreviewed",
      title: `No ${c.approval} ${c.posts === "drafts" ? "drafts" : "videos"} in this view`,
      text: c.approval === "liked" ? "Select the heart next to a draft to mark it as approved." : "",
      actions: '<button class="btn" data-act="content-approval" data-v="all">Show all reviews</button>' });
    if (!list.length) return ctl + tags + UI.empty({ iconName: "search",
      title: c.posts === "drafts" ? "No drafts match these filters" : c.posts === "zernio" ? "No videos in the Zernio queue" : "No matching videos",
      actions: clearable() ? '<button class="btn" data-act="content-reset">Clear filters</button>'
        : '<button class="btn" data-act="scope" data-scope="all">Show all accounts</button>' });
    const rows = c.layout === "list";
    const body = `<div class="${rows ? "list" : "grid"}"${rows ? "" : ' id="grid"'}>${list.map((item, index) => {
      const group = workGroup(item);
      const start = c.sort === "work-order" && (index === 0 || workGroup(list[index - 1]) !== group);
      const heading = start ? `<h2 class="sect library-group">${GROUPS[group]}</h2>` : "";
      return `${heading}<div class="${rows ? "review-row" : "review-card"}">${rows ? UI.row(item) : UI.card(item)}${UI.likeButton(item, RP.isDraft(item))}${UI.dislikeButton(item)}</div>`;
    }).join("")}</div>`;
    return ctl + tags + body;
  };

  /* ---------- settings menus ---------- */
  const menuRoot = (groups) => groups.map((group) => `<button class="mi" type="button" role="menuitem" data-act="content-filter-group" data-group="${group.action}">
      ${icon(group.glyph, "ic-s")}<span class="mi-l">${esc(group.label)}</span>
      <span class="mi-r"><span class="ell">${esc(selection(group))}</span>${icon("right", "ic-s")}</span>
    </button>`).join("") + (clearable()
      ? `<hr class="sep"><button class="mi" type="button" role="menuitem" data-act="content-reset">${icon("x", "ic-s")}<span class="mi-l">Clear filters</span></button>` : "");
  const menuOptions = (group) => group.options.map((option) => {
    const [value, name, , , count] = option;
    const selected = group.selected === value;
    return `<button class="mi" type="button" role="menuitemradio" aria-checked="${selected}" ${optionData(group, value)}>
      <span>${selected ? icon("check", "ic-s") : optionIcon(group, option)}</span><span class="mi-l ell">${esc(name)}</span>
      ${count == null ? "" : `<span class="n">${count}</span>`}
    </button>`;
  }).join("");
  const openSettings = (anchor, action, force = false) => {
    const groups = action === "scope" ? [accountGroup()] : settings(scopedItems());
    const group = groups.find((entry) => entry.action === action);
    const compact = anchor.id === COMPACT_MENU;
    const back = group && compact
      ? `<button class="mi mi-back" type="button" role="menuitem" data-act="content-filter-group">${icon("left", "ic-s")}<span class="mi-l">${esc(group.label)}</span></button><hr class="sep">` : "";
    RP.openMenu(anchor, group ? back + menuOptions(group) : menuRoot(groups),
      { align: compact ? "right" : "left", cls: "menu-content-settings", force });
  };
  A[COMPACT_MENU] = (el) => openSettings(el);
  A[ACCOUNT_MENU] = (el) => openSettings(el, "scope");
  A["content-filter-group"] = (el) => {
    if (RP.menuAnchor?.id === COMPACT_MENU) openSettings(RP.menuAnchor, el.dataset.group, true);
  };
  new ResizeObserver(() => {
    const anchor = RP.menuAnchor;
    if (anchor?.id !== COMPACT_MENU && anchor?.id !== ACCOUNT_MENU) return;
    const hadFocus = document.querySelector("#menus")?.contains(document.activeElement);
    const target = anchor.getClientRects().length ? anchor
      : document.getElementById(anchor.id === COMPACT_MENU ? ACCOUNT_MENU : COMPACT_MENU);
    RP.closeMenu();
    if (hadFocus) target?.focus({ preventScroll: true });
  }).observe(document.querySelector("#panel"));

  /* ---------- actions ---------- */
  const rerender = (el, focusId = el?.id) => {
    const menuId = RP.menuAnchor?.id;
    const target = menuId === COMPACT_MENU || menuId === ACCOUNT_MENU ? menuId : focusId;
    const restoreFocus = target && document.activeElement === el;
    RP.closeMenu();
    RP.render();
    document.getElementById("main").scrollTop = 0;
    if (restoreFocus) document.getElementById(target)?.focus({ preventScroll: true });
  };
  A["content-view"] = (el) => { c.view = el.dataset.v; rerender(el); };
  const rememberOrder = () => RP.remember("library-order", { sort: c.sort, review: c.review });
  A["content-review"] = (el) => {
    c.review = el.dataset.v;
    if (c.review === "only") c.approval = "all";
    rememberOrder();
    rerender(el);
  };
  A["content-approval"] = (el) => {
    c.approval = el.dataset.v;
    if (c.review === "only") { c.review = "last"; rememberOrder(); }
    rerender(el);
  };
  const saveReview = async (el, field) => {
    const id = el.dataset.id, mark = el.dataset.mark === "true", key = `review:${id}`;
    const before = RP.item(id) || data.details[id];
    if (!before || state.busy[key]) return;
    const like = field === "liked", action = like ? "content-like" : "content-dislike";
    const opposite = like ? "content-dislike" : "content-like";
    const restoreOpposite = mark && (like ? before.disliked : before.liked);
    state.busy[key] = true;
    try {
      const result = await RP.post(`/api/content/${id.split("/").map(encodeURIComponent).join("/")}/review`, { [field]: mark });
      const { liked, liked_ms, disliked, disliked_ms } = result;
      for (const item of [RP.item(id), data.details[id]]) {
        if (item) Object.assign(item, { liked, liked_ms, disliked, disliked_ms });
      }
      const focused = document.activeElement === el;
      RP.render({ keepScroll: true });
      if (state.viewer?.id === id) RP.viewerRefresh();
      if (focused) {
        const area = state.viewer ? "#v-top" : "#main";
        const button = document.querySelector(`${area} [data-act="${action}"][data-id="${CSS.escape(id)}"]`);
        (button || document.getElementById("main"))?.focus({ preventScroll: true });
      }
      const message = like ? (liked ? "Liked" : "Like removed") : (disliked ? "Marked as disliked" : "Dislike removed");
      RP.toast(message, like && liked ? "heart" : "check", "", {
        label: "Undo", act: restoreOpposite ? opposite : action, data: { id, mark: restoreOpposite ? true : !mark },
      });
    } catch (e) { RP.toast(e.message || "Could not save your review", "exclaim", "is-bad"); }
    finally { delete state.busy[key]; }
  };
  A["content-like"] = (el) => saveReview(el, "liked");
  A["content-dislike"] = (el) => saveReview(el, "disliked");
  A["content-sort"] = (el) => { c.sort = el.dataset.v; rememberOrder(); rerender(el); };
  A["sort-pick"] = ({ value }) => { c.sort = value; rememberOrder(); RP.render(); document.querySelector('[data-then="sort-pick"]')?.focus(); };
  A["content-posts"] = (el) => { c.posts = el.dataset.v; rerender(el); };
  A["content-platform"] = (el) => { c.platform = el.dataset.v; rerender(el); };
  A["platform-pick"] = ({ value }) => { c.platform = value; RP.render(); document.querySelector('[data-then="platform-pick"]')?.focus(); };
  A["content-layout"] = (el) => { c.layout = el.dataset.v; RP.remember("layout", c.layout); rerender(el); };
  A["content-reset"] = (el) => {
    c.approval = "all";
    c.view = "all";
    c.posts = "any";
    c.platform = "all";
    if (c.review === "only") { c.review = "last"; rememberOrder(); }
    state.query = "";
    state.searchOpen = false;
    rerender(el, ACCOUNT_MENU);
  };
  A["scope"] = (el) => {
    state.scope = el.dataset.scope;
    RP.remember("scope", state.scope);
    if (state.route.tab === "schedule") {
      RP.closeMenu();
      RP.go({ tab: "schedule", account: state.scope });
    } else rerender(el);
  };
  A["show-drafts"] = () => {
    c.approval = "all";
    c.posts = "drafts";
    c.view = "all";
    if (c.review === "only") { c.review = "last"; rememberOrder(); }
    state.query = "";
    RP.go({ tab: "content" });
  };
  A["open-item"] = (el) => { RP.stopPreview(); RP.openViewer(el.dataset.id, { tab: el.dataset.tab }); };

  /* ---------- hover preview: one muted clip at a time, after a short hover ---------- */
  let hoverTimer = null, previewing = null;
  const reduced = () => window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  RP.stopPreview = () => { clearTimeout(hoverTimer); if (previewing) { previewing.querySelector("video.pv")?.remove(); previewing = null; } };
  const startPreview = (poster) => {
    const src = poster.dataset.media; if (!src || RP.dragging) return;
    RP.stopPreview(); previewing = poster;
    const v = document.createElement("video");
    Object.assign(v, { muted: true, loop: true, playsInline: true, autoplay: true, preload: "auto" });
    v.className = "pv"; v.src = src; v.setAttribute("aria-hidden", "true");
    v.addEventListener("error", () => v.remove());
    poster.append(v); v.play().catch(() => {});
  };
  document.addEventListener("pointerover", (e) => {
    const poster = e.target.closest?.(".card .poster");
    if (!poster || poster === previewing || e.pointerType === "touch" || reduced()) return;
    clearTimeout(hoverTimer); hoverTimer = setTimeout(() => startPreview(poster), 380);
  });
  document.addEventListener("pointerout", (e) => {
    const poster = e.target.closest?.(".card .poster"); if (!poster) return;
    if (poster.contains(e.relatedTarget)) return;
    clearTimeout(hoverTimer); if (previewing === poster) RP.stopPreview();
  });

  /* ---------- live first frame: a poster or thumb with data-live shows that composition, paused near 1 s, while on screen ---------- */
  const watchers = new Map();
  /* every live frame is a whole composition with its media: keep only a few at once, the rest wait their turn */
  const LIVE_MAX = 3;
  const live = new Set(), waiting = new Set();
  const attach = (box) => {
    if (box.querySelector("hyperframes-player")) return;
    if (live.size >= LIVE_MAX) { waiting.add(box); return; }
    live.add(box);
    const player = document.createElement("hyperframes-player");
    player.className = "p-live"; player.setAttribute("muted", ""); player.setAttribute("aria-hidden", "true");
    player.addEventListener("ready", () => {
      const d = Number(player.duration) || 0;
      try { player.currentTime = Math.min(1, d / 2); } catch {}
      box.classList.add("has-live");
    }, { once: true });
    player.addEventListener("error", () => player.remove(), { once: true });
    player.setAttribute("src", box.dataset.live);
    box.prepend(player);
  };
  const detach = (box) => {
    waiting.delete(box);
    if (!live.delete(box)) return;
    box.querySelector("hyperframes-player")?.remove(); box.classList.remove("has-live");
    const next = [...waiting].find((b) => b.isConnected); waiting.delete(next);
    if (next) attach(next);
  };
  /* scope: the selector whose [data-live] boxes to watch; root: the scrolling element they sit in (null = the window) */
  RP.mountLive = (scope = "#main", root = null) => {
    watchers.get(scope)?.disconnect(); watchers.delete(scope);
    for (const box of [...live, ...waiting]) if (!box.isConnected) { live.delete(box); waiting.delete(box); }
    const boxes = document.querySelectorAll(`${scope} [data-live]`);
    if (!boxes.length || !window.IntersectionObserver) return;
    const seen = new IntersectionObserver((entries) => entries.forEach((e) => (e.isIntersecting ? attach(e.target) : detach(e.target))),
      { root, rootMargin: root ? "0px 120px" : "240px 0px" });
    boxes.forEach((b) => seen.observe(b));
    watchers.set(scope, seen);
  };
})();
