/* Ralphy panel: posting calendar. Dates and delivery times use the browser's local zone. */
(function () {
  "use strict";
  const RP = window.RP, { esc, icon } = RP, state = RP.state, data = RP.data, UI = RP.ui, V = RP.views, A = RP.actions;
  const s = state.schedule;
  const today = () => RP.dayKey(new Date());
  const fromKey = (key) => { const [y, m, d] = key.split("-").map(Number); return new Date(y, m - 1, d); };
  const addDays = (key, n) => { const d = fromKey(key); d.setDate(d.getDate() + n); return RP.dayKey(d); };
  const monday = (key) => addDays(key, -(fromKey(key).getDay() + 6) % 7);
  const dayOf = (p) => RP.postWhen(p) ? RP.dayKey(new Date(RP.postWhen(p))) : null;
  const stamp = (p) => Date.parse(RP.postWhen(p));
  const monthName = (date) => `${date.toLocaleString("en-GB", { month: "long" })} <span>${date.getFullYear()}</span>`;
  const dayName = (key) => key === today() ? "Today" : key === addDays(today(), 1) ? "Tomorrow" : RP.day(fromKey(key));
  const zone = Intl.DateTimeFormat().resolvedOptions().timeZone || "Local time";
  const modes = [["month", "Month"], ["week", "Week"], ["list", "List"]];
  const byDay = (posts) => {
    const groups = new Map();
    for (const p of posts) {
      const key = dayOf(p);
      if (!groups.has(key)) groups.set(key, []);
      groups.get(key).push(p);
    }
    return groups;
  };
  const upcoming = (p, now) => RP.UPCOMING.includes(p.status) && stamp(p) > now;
  const unconfirmed = (p) => RP.isZernioPost(p) && !(stamp(p) > Date.now());
  const kind = (post) => RP.isZernioPost(post) && !unconfirmed(post) ? "scheduled" : post.status === "published" ? "posted" : "other";
  const statusText = (p) => RP.isZernioPost(p) ? RP.zernioLabel(p) : UI.post(p.status).label;
  const dot = (type) => `<i class="dot cal-dot-${type}" aria-hidden="true"></i>`;
  const dots = (items) => {
    const kinds = items.map(kind);
    const types = ["scheduled", "posted", "other"].filter((type) => kinds.includes(type));
    let spare = 3 - types.length;
    return types.map((type) => {
      const extra = Math.min(spare, kinds.filter((k) => k === type).length - 1);
      spare -= extra;
      return dot(type).repeat(1 + extra);
    }).join("");
  };

  const controls = () => `<div class="ctl cal-ctl" id="ctl">
    ${UI.accountChoice()}${UI.platformChoice()}${UI.platformMenu()}
    ${UI.seg({ key: "calendar-mode", label: "Calendar view", value: s.mode, act: "schedule-mode", options: modes })}
    <div class="cal-actions">${UI.syncButton()}
      <button class="ibtn cal-add" data-act="ask" data-text="${esc(`Plan a post for ${state.scope === "all" ? "my account" : state.scope}: ralphy post plan <content-id> --to ${state.scope === "all" ? "<account>" : state.scope}:${state.content.platform === "all" ? "<platform>" : state.content.platform} --at <ISO time> --caption "<caption>"`)}" aria-label="Copy a post plan request" ${UI.tip("Plan a post · copy for the agent")}>${icon("plus")}</button>
    </div>
  </div>`;
  const jump = (label, post) => `<button type="button" class="cal-jump" data-act="schedule-jump" data-v="${dayOf(post)}" ${UI.tip(`${RP.date(post.scheduled_at)} · ${RP.time(post.scheduled_at)} · ${zone}`)}>
    <span>${label}</span> <b class="t-num">${esc(label === "Next" ? dayName(dayOf(post)) : RP.day(post.scheduled_at))} · ${RP.time(post.scheduled_at)}</b></button>`;
  const overview = (queue, waiting) => `<div class="cal-overview">
    <div class="cal-summary">
      <strong>${queue.length ? `${RP.plural(queue.length, "post")} on Zernio` : "No upcoming posts on Zernio"}</strong>
      ${queue.length > 1 ? jump("Next", queue[0]) : ""}${queue.length ? jump("Last", queue.at(-1)) : ""}
      ${waiting ? `<span class="t-foot">${waiting} awaiting sync</span>` : ""}
    </div>
    <button class="btn btn-plain btn-sm" data-act="show-drafts">View drafts${icon("right", "ic-s")}</button>
  </div>`;

  /* Published dates reflect actual delivery. */
  const empty = (text) => `<div class="cal-none">${icon("calendar", "ic-l")}<span>${esc(text)}</span></div>`;
  const row = (p, dated = false) => `<div class="post-wrap">
    ${RP.postWhen(p) ? `<span class="post-time t-num">${RP.time(RP.postWhen(p))}${dated ? `<small>${esc(RP.date(RP.postWhen(p)))}</small>` : ""}</span>` : ""}
    ${UI.postRow(p, { when: false, dest: state.scope === "all" ? "full" : "plat", status: statusText(p) })}
  </div>`;
  const rows = (items, dated = false) => `<div class="cal-list">${items.map((p) => row(p, dated)).join("")}</div>`;
  const dayRows = (items) => [...byDay(items)].map(([key, day]) =>
    `<h3 class="sect cal-sect">${esc(dayName(key))}<span class="n">${day.length}</span></h3>${rows(day)}`).join("");
  const alert = (items) => items.length ? `<button class="cal-alert" data-act="schedule-attention">${UI.glyph("bad", "exclaim", "glyph-s")}${items.length} to check${icon("right", "ic-s")}</button>` : "";
  const nav = (title, unit) => `<div class="cal-head">
    <h2 class="cal-title" aria-live="polite">${title}</h2>
    <button class="ibtn" data-act="schedule-step" data-d="-1" aria-label="Previous ${unit}">${icon("left")}</button>
    <button class="btn btn-plain btn-sm" data-act="schedule-today">Today</button>
    <button class="ibtn" data-act="schedule-step" data-d="1" aria-label="Next ${unit}">${icon("right")}</button>
  </div>`;
  const dayButton = (key, items, selected, narrow = false) => {
    const d = fromKey(key), now = key === today();
    const queued = items.filter((p) => kind(p) === "scheduled").length;
    const label = `${RP.longDay(d)}, ${RP.plural(items.length, "post")}${queued ? `, ${queued} on Zernio` : ""}`;
    return `<button class="cal-day${now ? " is-today" : ""}" type="button" aria-pressed="${key === selected}" ${now ? 'aria-current="date"' : ""}
        data-act="schedule-day" data-v="${key}" aria-label="${esc(label)}" ${UI.tip(label)}>
      ${narrow ? `<span class="cal-wd">${d.toLocaleString("en-GB", { weekday: "short" })}</span>` : ""}
      <span class="cal-n t-num">${d.getDate()}</span><span class="cal-dots">${dots(items)}</span>
    </button>`;
  };

  function monthView(groups, ahead, attention) {
    const d = fromKey(s.anchor), first = new Date(d.getFullYear(), d.getMonth(), 1);
    const leading = (first.getDay() + 6) % 7, length = new Date(d.getFullYear(), d.getMonth() + 1, 0).getDate();
    const dates = Array.from({ length }, (_, i) => addDays(RP.dayKey(first), i));
    const selected = s.day && dates.includes(s.day) ? s.day : null;
    const items = selected ? groups.get(selected) || [] : ahead;
    const month = `<div class="cal-month">
      ${nav(monthName(d), "month")}
      <div class="cal-week" role="group" aria-label="Days">
        ${["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"].map((name) => `<span class="cal-wd">${name}</span>`).join("")}
        ${'<span aria-hidden="true"></span>'.repeat(leading)}
        ${dates.map((key) => dayButton(key, groups.get(key) || [], selected)).join("")}
      </div>
      <div class="cal-key t-foot"><span>${dot("scheduled")}Zernio</span><span>${dot("posted")}Posted</span><span ${UI.tip("Local plans, pending uploads and posts to check")}>${dot("other")}Pending</span></div>
      ${alert(attention)}
    </div>`;
    const agenda = `<section class="cal-agenda" aria-label="Agenda">
      <div class="cal-head"><h2 class="cal-title" aria-live="polite">${selected ? esc(RP.longDay(fromKey(selected))) : "Upcoming"}</h2>
        ${selected ? `<button class="btn btn-plain btn-sm" data-act="schedule-upcoming">Upcoming</button>` : `<span class="t-foot">${esc(zone)}</span>`}
      </div>
      ${!items.length ? empty(selected ? "No posts on this day" : "No upcoming posts") : selected ? rows(items) : dayRows(items)}
    </section>`;
    return `<div class="cal-split">${month}${agenda}</div>`;
  }

  /* In the seven-column week, show platforms together only when their delivery and state match. */
  const together = (list) => {
    const out = new Map();
    for (const p of list) {
      const key = `${p.content}|${p.account}|${Math.floor(stamp(p) / 60000)}|${statusText(p)}`;
      if (!out.has(key)) out.set(key, []);
      out.get(key).push(p);
    }
    return [...out.values()].map((g) => g.sort(UI.byPlatform));
  };
  function weekCard(group) {
    const p = group[0], item = RP.item(p.content), title = item ? UI.shortTitle(item.title) : p.content;
    const label = [RP.time(RP.postWhen(p)), title, RP.face(p.account).name, ...group.map((x) => UI.platName(x.platform)), statusText(p)].join(" · ");
    return `<button class="wpost" ${item ? `data-act="open-item" data-id="${esc(item.id)}" data-tab="posts" draggable="true" data-drag-path="${esc(item.drag_path)}" data-drag-label="${esc(item.title)}"` : "disabled"}
      aria-label="${esc(label)}" ${UI.tip(label)}>
      ${UI.thumb(item?.poster, "thumb-s")}<span class="wpost-b"><b class="t-num">${RP.time(RP.postWhen(p))}</b>
      <span class="wpost-d">${state.scope === "all" ? UI.dot(p.account, false) : ""}${group.map((x) => UI.plat(x.platform)).join("")}</span></span>
      ${UI.postGlyphFor(p, "glyph-s")}<span class="wpost-t ell">${esc(title)}</span></button>`;
  }
  function weekView(groups, attention) {
    const start = monday(s.anchor), days = Array.from({ length: 7 }, (_, i) => addDays(start, i));
    const selected = days.includes(s.day) ? s.day : days.includes(today()) ? today() : start;
    const first = fromKey(start), last = fromKey(days[6]);
    const title = first.getMonth() === last.getMonth() ? monthName(first) :
      `${first.toLocaleString("en-GB", { month: "short" })} – ${last.toLocaleString("en-GB", { month: "short" })} <span>${last.getFullYear()}</span>`;
    const day = groups.get(selected) || [];
    const strip = `<div class="cal-week cal-narrow" role="group" aria-label="Days">${days.map((k) => dayButton(k, groups.get(k) || [], selected, true)).join("")}</div>
      <div class="cal-narrow"><h3 class="sect cal-sect">${esc(RP.longDay(fromKey(selected)))}</h3>${day.length ? rows(day) : empty("No posts on this day")}</div>`;
    const grid = `<div class="wk cal-wide">${days.map((k) => {
      const d = fromKey(k);
      return `<div class="wk-col ${k === today() ? "is-today" : ""}">
        <div class="wk-h"><span>${d.toLocaleString("en-GB", { weekday: "short" })}</span><b class="t-num">${d.getDate()}</b></div>
        ${together(groups.get(k) || []).map(weekCard).join("")}</div>`;
    }).join("")}</div>`;
    return nav(title, "week") + strip + grid + alert(attention);
  }

  function listView(list, ahead, attention, now) {
    const pending = list.filter((p) => RP.UPCOMING.includes(p.status) && !upcoming(p, now));
    const recent = list.filter((p) => p.status === "published").reverse().slice(0, 20);
    const section = (id, name, items) => items.length ? `<h3 id="${id}" class="sect cal-sect" tabindex="-1">${name}<span class="n">${items.length}</span></h3>${rows(items, true)}` : "";
    return `<div class="cal-stream">${dayRows(ahead) + section("needs-attention", "Needs a look", attention)
      + section("pending", "Past due or no time set", pending) + section("recent", "Recently posted", recent) || empty("No posts yet")}</div>`;
  }

  V.schedule = () => {
    if (data.errors.accounts) return UI.empty({ iconName: "exclaim", title: "Can't read the posts", text: data.errors.accounts.message,
      actions: '<button class="btn" data-act="reload">Reload</button>' });
    if (!data.accounts) return '<div class="skeleton cal-loading" aria-label="Loading calendar"><div class="card-t"></div><div class="card-t"></div></div>';
    const now = Date.now();
    const list = RP.allPosts().filter((p) => p.status !== "cancelled" && RP.inPostScope(p))
      .sort((a, b) => (stamp(a) || 0) - (stamp(b) || 0));
    const queue = RP.zernioQueue(list, now), ahead = list.filter((p) => upcoming(p, now));
    const attention = list.filter((p) => RP.ATTENTION.includes(p.status));
    const body = s.mode === "list" ? listView(list, ahead, attention, now)
      : s.mode === "week" ? weekView(byDay(list), attention) : monthView(byDay(list), ahead, attention);
    return controls() + overview(queue, list.filter(unconfirmed).length) + body;
  };

  /* ---------- actions ---------- */
  const render = (el) => {
    const selector = el ? `[data-act="${el.dataset.act}"]${el.dataset.v ? `[data-v="${el.dataset.v}"]` : ""}${el.dataset.d ? `[data-d="${el.dataset.d}"]` : ""}` : "";
    RP.render({ keepScroll: true });
    const main = document.querySelector("#main");
    const agenda = main.querySelector(".cal-agenda");
    if (agenda) {
      const top = main.querySelector("#ctl")?.getBoundingClientRect().bottom ?? main.getBoundingClientRect().top;
      const offset = agenda.getBoundingClientRect().top - top;
      if (offset < 0) main.scrollTop += offset - 12;
    }
    if (selector) document.querySelector(selector)?.focus({ preventScroll: true });
  };
  A["schedule-day"] = (el) => {
    s.day = s.mode === "month" && s.day === el.dataset.v ? null : el.dataset.v;
    render(el);
  };
  A["schedule-step"] = (el) => {
    const n = Number(el.dataset.d);
    if (s.mode === "week") s.anchor = addDays(monday(s.anchor), 7 * n);
    else {
      const d = fromKey(s.anchor);
      s.anchor = RP.dayKey(new Date(d.getFullYear(), d.getMonth() + n, 1));
    }
    s.day = s.anchor;
    render(el);
  };
  A["schedule-today"] = (el) => { s.anchor = s.day = today(); render(el); };
  A["schedule-upcoming"] = () => { s.anchor = today(); s.day = null; render(); document.querySelector("#main").scrollTop = 0; };
  A["schedule-jump"] = (el) => {
    s.anchor = s.day = el.dataset.v;
    s.mode = "month";
    render(el);
  };
  A["schedule-mode"] = (el) => {
    s.mode = el.dataset.v;
    RP.remember("schedule-mode", s.mode);
    if (s.mode === "week" && s.day) s.anchor = s.day;
    if (s.mode === "month") { s.day = null; s.anchor = today(); }
    render(el);
    document.querySelector("#main").scrollTop = 0;
  };
  A["schedule-attention"] = () => {
    s.mode = "list";
    render();
    const section = document.querySelector("#needs-attention");
    section?.focus({ preventScroll: true });
    section?.scrollIntoView({ block: "center" });
  };
})();
