// bun test tests/panel_schedule.test.js — load the shipped scripts without starting the panel.
import { expect, test } from "bun:test";
import { readFileSync } from "node:fs";
import { runInNewContext } from "node:vm";

const scripts = ["core", "ui", "content", "accounts", "schedule", "zernio"]
  .map(name => readFileSync(new URL(`../ralphy/panel/static/js/${name}.js`, import.meta.url), "utf8"))
  .join("\n");

function panel() {
  const window = {};
  runInNewContext(scripts, {
    window, document: { addEventListener() {}, querySelector() {} },
    ResizeObserver: class { observe() {} },
  });
  return window.RP;
}

const held = { status: "uploading", error: "zernio:remote", scheduled_at: "2020-01-01T10:00:00Z" };
const counts = (planned = 0, published = 0) => ({ planned, published, attention: 0 });
function visible(rp, posts) {
  rp.state.content.posts = posts;
  return rp.visibleItems().map(item => item.id).sort();
}

function reviewPanel() {
  const rp = panel();
  rp.data.accounts = [{ slug: "a", posts: [{ ...held, account: "a", platform: "instagram", content: "queued" }] }];
  const draft = { account: "a", state: "ready", versions: [], posts: counts() };
  rp.data.content = [
    { ...draft, id: "fresh" }, { ...draft, id: "brief", state: "work" },
    { ...draft, id: "keep", liked: true }, { ...draft, id: "idea", liked: true, state: "work" },
    { ...draft, id: "skip", disliked: true },
    { ...draft, id: "queued", liked: true, posts: counts(1) },
    { ...draft, id: "posted", posts: counts(0, 1) },
  ];
  rp.state.content.posts = "drafts";
  return rp;
}

test("Ready and Drafts agree on disliked videos in every review mode", () => {
  const rp = reviewPanel();
  rp.state.content.view = "ready";
  for (const review of ["last", "in-place", "only"]) {
    rp.state.content.review = review;
    const html = rp.views.content(), expected = review === "only" ? 1 : 3;
    expect(html).toContain(`>Drafts</span><span class="content-count">${expected}</span>`);
    expect(html.match(/data-act="open-item"/g)).toHaveLength(expected);
    expect(html).toContain('data-act="open-item" data-id="skip"');
  }
});

test("Liked and Unreviewed filter drafts independently of Ready", () => {
  const rp = reviewPanel(), filters = rp.state.content;
  expect(filters.approval).toBe("all");
  expect(visible(rp, "drafts")).toEqual(["brief", "fresh", "idea", "keep", "skip"]);
  for (const [approval, ready, work] of [["liked", "keep", "idea"], ["unreviewed", "fresh", "brief"]]) {
    Object.assign(filters, { approval, view: "all" });
    expect(visible(rp, "drafts")).toEqual([ready, work].sort());
    filters.view = "ready";
    expect(visible(rp, "drafts")).toEqual([ready]);
    const html = rp.views.content();
    expect(html).toContain('>Drafts</span><span class="content-count">1</span>');
    const likes = [];
    new HTMLRewriter().on('button[data-act="content-like"]', {
      element(el) { likes.push(el.getAttribute("aria-pressed")); },
    }).transform(html);
    expect(likes).toEqual([String(approval === "liked")]);
  }
});

test("the calendar toolbar offers each view exactly once", () => {
  const rp = panel();
  rp.data.accounts = [];
  rp.state.route = { tab: "schedule" };
  const modes = Array.from(rp.views.schedule().matchAll(/data-act="schedule-mode" data-v="([^"]+)"/g), match => match[1]);
  expect(modes).toEqual(["month", "week", "list"]);
});

test("drafts exclude posted videos and unresolved Zernio jobs, independently of render status", () => {
  const rp = panel();
  rp.data.accounts = [{ slug: "a", posts: [
    { ...held, account: "a", content: "queued", platform: "instagram" },
    { status: "approved", account: "a", content: "local", platform: "instagram" },
    { status: "published", account: "a", content: "posted", platform: "instagram" },
  ] }];
  rp.data.content = [
    { id: "brief", state: "work", posts: counts() },
    { id: "ready", state: "ready", posts: counts() },
    { id: "local", state: "ready", posts: counts(1) },
    { id: "queued", state: "ready", posts: counts(1) },
    { id: "posted", state: "ready", posts: counts(0, 1) },
  ];
  expect(visible(rp, "drafts")).toEqual(["brief", "local", "ready"]);
  expect(visible(rp, "zernio")).toEqual(["queued"]);
  expect(visible(rp, "planned")).toEqual(["local", "queued"]);
  expect(visible(rp, "none")).toEqual(["brief", "local", "queued", "ready"]);
  rp.state.content.view = "ready";
  expect(visible(rp, "drafts")).toEqual(["local", "ready"]);
});

test("a cross-post only leaves drafts for its destination account and platform", () => {
  const rp = panel();
  const id = "a/001-clip";
  rp.data.accounts = [
    { slug: "a", posts: [{ account: "a", platform: "youtube", status: "published", content: id }] },
    { slug: "b", posts: [{ ...held, account: "b", platform: "instagram", content: id }] },
  ];
  const youtube = counts(0, 1), instagram = counts(1);
  rp.data.content = [{
    id, account: "a", posts: counts(1, 1), post_accounts: ["a", "b"], posts_by_platform: { youtube, instagram },
    posts_by_account: {
      a: { posts: youtube, posts_by_platform: { youtube } },
      b: { posts: instagram, posts_by_platform: { instagram } },
    },
  }];
  expect(visible(rp, "drafts")).toEqual([]);
  expect(visible(rp, "zernio")).toEqual([id]);
  rp.state.scope = "a";
  expect(visible(rp, "drafts")).toEqual([]);
  expect(visible(rp, "zernio")).toEqual([]);
  rp.state.content.platform = "instagram";
  expect(visible(rp, "drafts")).toEqual([id]);
  expect(visible(rp, "zernio")).toEqual([]);
  rp.state.scope = "b";
  expect(visible(rp, "drafts")).toEqual([]);
  expect(visible(rp, "zernio")).toEqual([id]);
  rp.state.content.platform = "youtube";
  expect(visible(rp, "drafts")).toEqual([id]);
  rp.state.scope = "all";
  expect(visible(rp, "drafts")).toEqual([]);
});

test("queue bounds use future Zernio times in chronological order across UTC offsets", () => {
  const rp = panel();
  const now = Date.parse("2030-01-01T10:00:00Z");
  const first = { ...held, scheduled_at: "2030-01-01T14:00:00+03:00" };
  const last = { ...held, scheduled_at: "2030-01-01T12:00:00Z" };
  expect(rp.zernioQueue([
    last, held, { ...held, scheduled_at: null }, { ...held, scheduled_at: "invalid" },
    { ...held, scheduled_at: new Date(now).toISOString() }, { ...last, error: "zernio: " },
    { ...last, status: "cancelled" }, { ...last, status: "published" }, { ...last, error: "" },
    { ...last, status: "planned" }, { ...last, status: "approved" }, first,
  ], now)).toEqual([first, last]);
  expect(rp.zernioQueue([held], now)).toEqual([]);
});

test("calendar shows the last Zernio delivery for the selected destination, independently of local plans", () => {
  const rp = panel();
  const upcoming = (id, day, extra = {}) => ({
    ...held, account: "a", platform: "instagram", id, content: id, scheduled_at: `2096-02-${day}T12:00:00Z`, ...extra,
  });
  rp.data.accounts = [
    { slug: "a", name: "Studio", posts: [upcoming("last", 26), upcoming("first", 24),
      upcoming("cancelled", 27, { status: "cancelled" }), upcoming("local", 28, { status: "approved" }),
      upcoming("elsewhere", 29, { platform: "youtube" }), { ...held, account: "a", platform: "instagram", content: "past" }] },
    { slug: "b", name: "Other", posts: [upcoming("other", 29, { account: "b" })] },
  ];
  rp.state.route = rp.parse(rp.href({ tab: "schedule", account: "a" }));
  rp.state.scope = rp.state.route.account;
  rp.state.content.platform = "instagram";
  rp.state.schedule.anchor = "2096-02-01";
  const html = rp.views.schedule();
  expect(html).toContain("2 posts on Zernio");
  expect(html).toContain("1 awaiting sync");
  expect(html).toContain('data-act="schedule-jump" data-v="2096-02-26"');
  expect(html).toContain('data-act="schedule-day" data-v="2096-02-29"');
  expect(html).toContain(">local<");
  for (const id of ["other", "elsewhere", "cancelled", "past"]) expect(html).not.toContain(`>${id}<`);
  rp.state.schedule.day = "2096-02-29";
  expect(rp.views.schedule()).toContain("No posts on this day");
  rp.state.content.platform = "x";
  expect(rp.views.schedule()).toContain("No upcoming posts on Zernio");
});

test("calendar uses the actual delivery for published rows and tolerates missing times", () => {
  const rp = panel();
  const posted_at = "2021-12-01T10:00:00Z";
  expect(rp.postWhen({ ...held, posted_at, status: "published" })).toBe(posted_at);
  expect(rp.postWhen({ ...held, scheduled_at: "unknown" })).toBeNull();
  rp.data.accounts = [{ slug: "a", posts: [{ ...held, content: "missing", scheduled_at: "bad" }] }];
  for (const mode of ["month", "week", "list"]) {
    rp.state.schedule.mode = mode;
    expect(rp.views.schedule()).toContain("No upcoming posts on Zernio");
  }
});
