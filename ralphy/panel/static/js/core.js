/* Ralphy panel: core. Formatting, icons, state, the JSON API, routing, menus, tooltips, toasts, drag, live updates. */
(function () {
  "use strict";
  const BOOT = window.RALPHY || {};
  const RP = (window.RP = { boot: BOOT, actions: {}, views: {}, inputs: {} });

  /* ---------- formatting ---------- */
  const esc = (RP.esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]));
  RP.dur = (s) => { if (s == null) return ""; const t = Math.max(0, Math.round(s)); return `${Math.floor(t / 60)}:${String(t % 60).padStart(2, "0")}`; };
  RP.tc = (s) => { const t = Math.max(0, s || 0); return `${Math.floor(t / 60)}:${String(Math.floor(t % 60)).padStart(2, "0")}.${Math.floor((t * 10) % 10)}`; };
  const fixed = (x, digits) => x.toFixed(digits).replace(/\.0$/, "");
  RP.bytes = (n) => (n == null ? "–" : n >= 1e9 ? `${fixed(n / 1e9, 1)} GB` : n >= 1e6 ? `${fixed(n / 1e6, n >= 1e8 ? 0 : 1)} MB` : `${Math.max(1, Math.round(n / 1e3))} KB`);
  RP.compact = (n) => (n == null ? "–" : Intl.NumberFormat("en", { notation: "compact", maximumFractionDigits: 1 }).format(n));
  RP.mult = (m) => (m == null ? "–" : `${m >= 100 ? RP.compact(Math.round(m)) : m >= 10 ? Math.round(m) : m.toFixed(1)}×`);
  RP.plural = (n, one, many) => `${n} ${n === 1 ? one : many ?? one + "s"}`;
  const fmt = (opts) => new Intl.DateTimeFormat("en-GB", opts);
  RP.time = (iso) => fmt({ hour: "2-digit", minute: "2-digit", hour12: false }).format(new Date(iso));
  RP.day = (iso) => fmt({ weekday: "short", day: "numeric", month: "short" }).format(new Date(iso));
  RP.date = (iso) => fmt({ day: "numeric", month: "short", year: "numeric" }).format(new Date(iso));
  RP.longDay = (iso) => fmt({ weekday: "long", day: "numeric", month: "long" }).format(new Date(iso));
  RP.dayKey = (d) => { const x = new Date(d); return `${x.getFullYear()}-${String(x.getMonth() + 1).padStart(2, "0")}-${String(x.getDate()).padStart(2, "0")}`; };
  RP.stamp = (iso) => `${RP.day(iso)} · ${RP.time(iso)}`;
  RP.ago = (iso) => {
    const s = Math.max(0, (Date.now() - new Date(iso)) / 1000);
    if (s < 3600) return `${Math.max(1, Math.floor(s / 60))} min ago`;
    if (s < 86400) return `${Math.floor(s / 3600)} h ago`;
    if (s < 86400 * 60) return `${Math.floor(s / 86400)} d ago`;
    if (s < 86400 * 730) return `${Math.floor(s / (86400 * 30))} mo ago`;
    return `${Math.floor(s / (86400 * 365))} y ago`;
  };
  RP.fileUrl = (path) => {
    const raw = String(path).replaceAll("\\", "/");
    if (/^https?:\/\//i.test(raw)) return raw;
    const drive = /^[a-z]:\//i.test(raw) ? raw.slice(0, 2) : "";
    return "file://" + (drive ? "/" + drive : "") + raw.slice(drive.length).split("/").map(encodeURIComponent).join("/");
  };

  /* ---------- icons (16 px grid) ---------- */
  const I = {
    up: '<path d="M8 13V3.5M3.8 7.7 8 3.5l4.2 4.2"/>',
    x: '<path d="m4 4 8 8M12 4l-8 8"/>',
    circle: '<circle cx="8" cy="8" r="5.5"/>',
    play: '<path d="M5 3.2v9.6l7.5-4.8z" fill="currentColor" stroke="none"/>',
    pause: '<path d="M5.5 3.5v9M10.5 3.5v9" stroke-width="2.2"/>',
    volume: '<path d="M2.5 6v4H5l3 2.5v-9L5 6z"/><path d="M10.5 6a3 3 0 0 1 0 4M12.3 4.2a5.5 5.5 0 0 1 0 7.6"/>',
    mute: '<path d="M2.5 6v4H5l3 2.5v-9L5 6z"/><path d="m10.5 6.5 3 3m0-3-3 3"/>',
    full: '<path d="M2.5 6V2.5H6M10 2.5h3.5V6M13.5 10v3.5H10M6 13.5H2.5V10"/>',
    loop: '<path d="M2.5 8.5V7a2.5 2.5 0 0 1 2.5-2.5h8.5M11.5 2.5l2 2-2 2M13.5 7.5V9a2.5 2.5 0 0 1-2.5 2.5H2.5M4.5 13.5l-2-2 2-2"/>',
    ext: '<path d="M9 2.5h4.5V7M13.5 2.5l-6 6M11.5 9.5v4h-9v-9h4"/>',
    copy: '<rect x="5.5" y="5.5" width="8" height="8" rx="1.5"/><path d="M10.5 5.5V3.5a1 1 0 0 0-1-1h-6a1 1 0 0 0-1 1v6a1 1 0 0 0 1 1h2"/>',
    note: '<path d="m2.5 13.5.7-3 7.3-7.3a1.4 1.4 0 0 1 2 0l.3.3a1.4 1.4 0 0 1 0 2l-7.3 7.3zM9.5 4.2l2.3 2.3"/>',
    clock: '<circle cx="8" cy="8" r="5.5"/><path d="M8 5v3l2 1.5"/>',
    send: '<path d="m2 8 11.5-5.5-4 11.5-2-4.5z"/><path d="m7.5 9.5 2.5-2.5"/>',
    plus: '<path d="M8 3v10M3 8h10"/>',
    exclaim: '<path d="M8 3.5v5.5"/><path d="M8 12h.01" stroke-width="2.2"/>',
    lock: '<rect x="3.5" y="7" width="9" height="6.5" rx="1.5"/><path d="M5.5 7V5a2.5 2.5 0 0 1 5 0v2"/>',
    help: '<circle cx="8" cy="8" r="5.5"/><path d="M6.3 6.3a1.8 1.8 0 1 1 2.5 1.7c-.5.3-.8.7-.8 1.3"/><path d="M8 11.2h.01" stroke-width="2"/>',
    eye: '<path d="M1.5 8S4 3.5 8 3.5 14.5 8 14.5 8 12 12.5 8 12.5 1.5 8 1.5 8z"/><circle cx="8" cy="8" r="1.8"/>',
    publish: '<path d="M8 10.5V3m0 0L5 6m3-3 3 3M2.5 11v2.5h11V11"/>',
    film: '<rect x="3" y="2" width="10" height="12" rx="1.5"/><path d="M6.8 6v4L10 8z" fill="currentColor" stroke="none"/>',
    flag: '<path d="M4 14V2.5M4 3h8l-1.8 2.7L12 8.5H4"/>',
    folder: '<path d="M2 4.5v8h12v-7H8l-1.5-2H2z"/>',
    hourglass: '<path d="M4.5 2.5h7M4.5 13.5h7M5 2.5c0 3 3 3.5 3 5.5s-3 2.5-3 5.5M11 2.5c0 3-3 3.5-3 5.5s3 2.5 3 5.5"/>',
    pulse: '<circle cx="8" cy="8" r="2.2" fill="currentColor" stroke="none"/><circle cx="8" cy="8" r="5.5"/>',
    comment: '<path d="M3 3h10a1 1 0 0 1 1 1v6.2a1 1 0 0 1-1 1H7.2L4.4 13.6v-2.4H3a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1z"/>',
    share: '<path d="M9.6 3.2 13.4 7l-3.8 3.8M13.4 7H7.2A4.2 4.2 0 0 0 3 11.2v1.3"/>',
    link: '<path d="M6.5 9.5a3 3 0 0 0 4.2 0l2-2a3 3 0 0 0-4.2-4.2l-.8.8M9.5 6.5a3 3 0 0 0-4.2 0l-2 2a3 3 0 0 0 4.2 4.2l.8-.8"/>',
    compare: '<rect x="1.75" y="2.5" width="5.5" height="11" rx="1.5"/><rect x="8.75" y="2.5" width="5.5" height="11" rx="1.5"/>',
    restore: '<path d="M3 8a5 5 0 1 0 1.5-3.5"/><path d="M3 2.5v3h3"/>',
    trash: '<path d="M2.5 4.5h11M6 4.5V3a1 1 0 0 1 1-1h2a1 1 0 0 1 1 1v1.5M4 4.5l.7 8.6a1 1 0 0 0 1 .9h4.6a1 1 0 0 0 1-.9l.7-8.6M6.8 7.2v4M9.2 7.2v4"/>',
  };
  /* Toolbar symbols share a 24-unit canvas, round terminals and the same optical weight. */
  const symbols = {
    library: '<rect x="2.25" y="8.5" width="19.5" height="13" rx="3.2"/><path d="M5 5.3h14M8 2.2h8"/><path fill="currentColor" stroke="none" d="M10 12.3q0-.85.8-.42l4.7 2.7q.68.42 0 .84l-4.7 2.7q-.8.43-.8-.42z"/>',
    heart: '<path d="M12 21C9.4 19.2 2 14 2 8.6A5.4 5.4 0 0 1 12 5.8a5.4 5.4 0 0 1 10 2.8C22 14 14.6 19.2 12 21Z"/>',
    unreviewed: '<circle cx="12" cy="12" r="9.35"/><circle cx="12" cy="12" r="2.6" fill="currentColor" stroke="none"/>',
    accounts: '<circle cx="9" cy="8" r="3.6"/><path d="M2 19.5c0-3.1 3.1-5.3 7-5.3s7 2.2 7 5.3c0 .55-.45 1-1 1H3a1 1 0 0 1-1-1ZM15 4.7a3.55 3.55 0 0 1 0 6.7M17.5 14.5c2.8.8 4.5 2.6 4.5 4.8 0 .8-.4 1.2-1.25 1.2h-1.6"/>',
    user: '<circle cx="12" cy="7.5" r="4.25"/><path d="M4.2 20.25c0-3.5 3.3-6 7.8-6s7.8 2.5 7.8 6"/>',
    calendar: '<rect x="2.5" y="4.5" width="19" height="17" rx="3.6"/><path d="M7.5 2.3v4M16.5 2.3v4M3 9.5h18"/><path stroke-width="2.3" d="M8 13.4h.01M12 13.4h.01M16 13.4h.01M8 17.4h.01M12 17.4h.01"/>',
    bookmark: '<path d="M5.2 6.1c0-2.5 1-3.5 3.5-3.5h6.6c2.5 0 3.5 1 3.5 3.5v14.2c0 .95-.52 1.16-1.25.65L12 16.8l-5.55 4.15c-.73.51-1.25.3-1.25-.65z"/>',
    trend: '<path d="M3 4v14a2 2 0 0 0 2 2h16M6.7 14.2l4.4-4.7 3.4 3.1L21 5.5M16 5.5h5v5"/>',
    platforms: '<circle cx="12" cy="12" r="9.5"/><ellipse cx="12" cy="12" rx="4.3" ry="9.5"/><path d="M3 9.1h18M3 14.9h18"/>',
    search: '<circle cx="10.4" cy="10.4" r="7.45"/><path d="m16 16 5.2 5.2" stroke-width="2.2"/>',
    more: '<circle cx="12" cy="12" r="9.55"/><path stroke-width="2.7" d="M7.7 12h.01M12 12h.01M16.3 12h.01"/>',
    refresh: '<path d="M20.5 9.5A8.8 8.8 0 0 0 4 8M20.5 4v5.5H15M3.5 14.5A8.8 8.8 0 0 0 20 16M3.5 20v-5.5H9"/>',
    sliders: '<circle cx="7.8" cy="5.5" r="2.2"/><circle cx="16.3" cy="12" r="2.2"/><circle cx="9.8" cy="18.5" r="2.2"/><path d="M2 5.5h3.6M10 5.5h12M2 12h12.1M18.5 12H22M2 18.5h5.6M12 18.5h10"/>',
    sort: '<path d="M7.4 20V4m-4.1 4.2L7.4 4l4 4.2M16.6 4v16m-4-4.2 4 4.2 4.1-4.2"/>',
    grid: '<rect x="2.75" y="2.75" width="7.5" height="7.5" rx="1.85"/><rect x="13.75" y="2.75" width="7.5" height="7.5" rx="1.85"/><rect x="2.75" y="13.75" width="7.5" height="7.5" rx="1.85"/><rect x="13.75" y="13.75" width="7.5" height="7.5" rx="1.85"/>',
    list: '<path d="M8.5 5.5H21M8.5 12H21M8.5 18.5H21"/><path stroke-width="3" d="M3.3 5.5h.01M3.3 12h.01M3.3 18.5h.01"/>',
    ready: '<circle cx="12" cy="12" r="9.45"/><path d="m7.8 12.2 2.9 3.1 5.9-6.5"/>',
    check: '<path stroke-width="2.3" d="m4.5 12 5 5.3 10-11"/>',
    down: '<path stroke-width="2.1" d="m5 9 7 7 7-7"/>',
    updown: '<path stroke-width="2.1" d="m6.8 9 5.2-5.2L17.2 9M6.8 15l5.2 5.2 5.2-5.2"/>',
    right: '<path stroke-width="2.1" d="m9 4.5 7.5 7.5L9 19.5"/>',
    left: '<path stroke-width="2.1" d="m15 4.5-7.5 7.5 7.5 7.5"/>',
    stack: '<rect x="2.7" y="7.3" width="14" height="14" rx="3.2"/><path d="M7.3 4.5a3 3 0 0 1 3-1.8h7.6a3.25 3.25 0 0 1 3.4 3.4v7.6a3 3 0 0 1-1.8 3"/>',
    cube: '<path d="m12 2 9 5v10l-9 5-9-5V7zM3 7l9 5 9-5m-9 5v10"/>',
    wire: '<path d="M2 19 8 4h8l6 15H2Zm0 0L16 4m6 15L8 4m-6 15 10-7.5L22 19"/>',
    orbit: '<circle cx="12" cy="12" r="4.3"/><path d="M18 7c2.4.4 4 1.4 4 2.8 0 2.8-5 5.8-10 7.1S2 17.6 2 14.5c0-1.5 1.3-3.1 3.1-4.3M17.5 4l-2 2.8L18 9"/>',
    dislike: '<path d="M7 4.2v9.1c3 2.2 4.3 4.5 5.3 7.3.4 1.1 1.6 1.1 2.3.4.85-.9 1.05-2.1.55-3.9l-.8-3.1h5.1c1.65 0 2.45-1.05 2.05-2.7L19.7 5c-.36-1.27-1.21-2-2.55-2H10c-1.3 0-2.1.45-3 1.2Z"/><rect x="2.2" y="3.4" width="4.8" height="10.5" rx="1.55"/>',
  };
  /* platform marks: Simple Icons (CC0, simple-icons@11.14.0), one colour, drawn in the text colour */
  const BRAND = {
    instagram: "M7.0301.084c-1.2768.0602-2.1487.264-2.911.5634-.7888.3075-1.4575.72-2.1228 1.3877-.6652.6677-1.075 1.3368-1.3802 2.127-.2954.7638-.4956 1.6365-.552 2.914-.0564 1.2775-.0689 1.6882-.0626 4.947.0062 3.2586.0206 3.6671.0825 4.9473.061 1.2765.264 2.1482.5635 2.9107.308.7889.72 1.4573 1.388 2.1228.6679.6655 1.3365 1.0743 2.1285 1.38.7632.295 1.6361.4961 2.9134.552 1.2773.056 1.6884.069 4.9462.0627 3.2578-.0062 3.668-.0207 4.9478-.0814 1.28-.0607 2.147-.2652 2.9098-.5633.7889-.3086 1.4578-.72 2.1228-1.3881.665-.6682 1.0745-1.3378 1.3795-2.1284.2957-.7632.4966-1.636.552-2.9124.056-1.2809.0692-1.6898.063-4.948-.0063-3.2583-.021-3.6668-.0817-4.9465-.0607-1.2797-.264-2.1487-.5633-2.9117-.3084-.7889-.72-1.4568-1.3876-2.1228C21.2982 1.33 20.628.9208 19.8378.6165 19.074.321 18.2017.1197 16.9244.0645 15.6471.0093 15.236-.005 11.977.0014 8.718.0076 8.31.0215 7.0301.0839m.1402 21.6932c-1.17-.0509-1.8053-.2453-2.2287-.408-.5606-.216-.96-.4771-1.3819-.895-.422-.4178-.6811-.8186-.9-1.378-.1644-.4234-.3624-1.058-.4171-2.228-.0595-1.2645-.072-1.6442-.079-4.848-.007-3.2037.0053-3.583.0607-4.848.05-1.169.2456-1.805.408-2.2282.216-.5613.4762-.96.895-1.3816.4188-.4217.8184-.6814 1.3783-.9003.423-.1651 1.0575-.3614 2.227-.4171 1.2655-.06 1.6447-.072 4.848-.079 3.2033-.007 3.5835.005 4.8495.0608 1.169.0508 1.8053.2445 2.228.408.5608.216.96.4754 1.3816.895.4217.4194.6816.8176.9005 1.3787.1653.4217.3617 1.056.4169 2.2263.0602 1.2655.0739 1.645.0796 4.848.0058 3.203-.0055 3.5834-.061 4.848-.051 1.17-.245 1.8055-.408 2.2294-.216.5604-.4763.96-.8954 1.3814-.419.4215-.8181.6811-1.3783.9-.4224.1649-1.0577.3617-2.2262.4174-1.2656.0595-1.6448.072-4.8493.079-3.2045.007-3.5825-.006-4.848-.0608M16.953 5.5864A1.44 1.44 0 1 0 18.39 4.144a1.44 1.44 0 0 0-1.437 1.4424M5.8385 12.012c.0067 3.4032 2.7706 6.1557 6.173 6.1493 3.4026-.0065 6.157-2.7701 6.1506-6.1733-.0065-3.4032-2.771-6.1565-6.174-6.1498-3.403.0067-6.156 2.771-6.1496 6.1738M8 12.0077a4 4 0 1 1 4.008 3.9921A3.9996 3.9996 0 0 1 8 12.0077",
    youtube: "M23.498 6.186a3.016 3.016 0 0 0-2.122-2.136C19.505 3.545 12 3.545 12 3.545s-7.505 0-9.377.505A3.017 3.017 0 0 0 .502 6.186C0 8.07 0 12 0 12s0 3.93.502 5.814a3.016 3.016 0 0 0 2.122 2.136c1.871.505 9.376.505 9.376.505s7.505 0 9.377-.505a3.015 3.015 0 0 0 2.122-2.136C24 15.93 24 12 24 12s0-3.93-.502-5.814zM9.545 15.568V8.432L15.818 12l-6.273 3.568z",
    tiktok: "M12.525.02c1.31-.02 2.61-.01 3.91-.02.08 1.53.63 3.09 1.75 4.17 1.12 1.11 2.7 1.62 4.24 1.79v4.03c-1.44-.05-2.89-.35-4.2-.97-.57-.26-1.1-.59-1.62-.93-.01 2.92.01 5.84-.02 8.75-.08 1.4-.54 2.79-1.35 3.94-1.31 1.92-3.58 3.17-5.91 3.21-1.43.08-2.86-.31-4.08-1.03-2.02-1.19-3.44-3.37-3.65-5.71-.02-.5-.03-1-.01-1.49.18-1.9 1.12-3.72 2.58-4.96 1.66-1.44 3.98-2.13 6.15-1.72.02 1.48-.04 2.96-.04 4.44-.99-.32-2.15-.23-3.02.37-.63.41-1.11 1.04-1.36 1.75-.21.51-.15 1.07-.14 1.61.24 1.64 1.82 3.02 3.5 2.87 1.12-.01 2.19-.66 2.77-1.61.19-.33.4-.67.41-1.06.1-1.79.06-3.57.07-5.36.01-4.03-.01-8.05.02-12.07z",
    x: "M18.901 1.153h3.68l-8.04 9.19L24 22.846h-7.406l-5.8-7.584-6.638 7.584H.474l8.6-9.83L0 1.154h7.594l5.243 6.932ZM17.61 20.644h2.039L6.486 3.24H4.298Z",
  };
  RP.brand = (name, cls = "") => (BRAND[name] ? `<svg class="ic brand ${cls}" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="${BRAND[name]}"/></svg>` : "");
  RP.icon = (name, cls = "") => {
    const symbol = symbols[name];
    return `<svg class="ic ${symbol ? "symbol " : ""}${cls}" viewBox="0 0 ${symbol ? "24 24" : "16 16"}" fill="none" stroke="currentColor" stroke-width="${symbol ? 1.8 : 1.5}" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${symbol || I[name] || I.circle}</svg>`;
  };

  /* ---------- state ---------- */
  const store = (key, fallback) => { try { const v = localStorage.getItem(`ralphy-panel:${key}`); return v == null ? fallback : JSON.parse(v); } catch { return fallback; } };
  RP.remember = (key, value) => { try { localStorage.setItem(`ralphy-panel:${key}`, JSON.stringify(value)); } catch {} };
  const order = store("library-order", null);
  const state = (RP.state = {
    route: { tab: "content" },
    scope: store("scope", "all"),
    seriesLayout: store("series-layout", "grid") === "list" ? "list" : "grid",
    query: "", searchOpen: false,
    content: { view: "all", sort: order?.sort || "work-order", layout: store("layout", "grid"), posts: "any", platform: "all",
      review: order?.review || "last", approval: "all", scroll: 0 },
    accounts: { detail: null },
    schedule: { anchor: RP.dayKey(new Date()), day: null, mode: store("schedule-mode", "month") },
    trends: { niche: store("niche", null), sort: "outliers", limit: 60 },
    viewer: null,
    loops: store("viewer-loops", {}), // content id -> false: loop is on by default; turning it off is kept per video
    overlay: null,
    busy: {},
  });
  const data = (RP.data = { content: null, accounts: null, inbox: null, home: BOOT.home || "", details: {}, trends: null, niches: {}, errors: {} });

  /* ---------- JSON API ---------- */
  RP.get = async (url) => {
    const res = await fetch(url, { headers: { Accept: "application/json" } });
    const body = await res.json().catch(() => ({ ok: false, error: { code: "E_BAD_RESPONSE", message: `HTTP ${res.status}` } }));
    if (!body.ok) { const err = new Error(body.error?.message || `HTTP ${res.status}`); err.code = body.error?.code; err.hint = body.error?.hint; throw err; }
    return body;
  };
  /* `keepalive` lets a write finish while the page closes. A refused token means the server restarted since the
     page loaded (the token is per process): take the new one and send again; the refused write changed nothing. */
  RP.post = async (url, payload = {}, { keepalive = false, signal } = {}) => {
    const upload = payload instanceof Blob;
    const send = async () => {
      const res = await fetch(url, { method: "POST", keepalive, signal, headers: { "Content-Type": upload ? payload.type : "application/json", "X-Ralphy-Token": BOOT.token || "" }, body: upload ? payload : JSON.stringify(payload) });
      return res.json().catch(() => ({ ok: false, error: { message: `HTTP ${res.status}` } }));
    };
    let body = await send();
    if (!body.ok && body.error?.code === "E_TOKEN" && await RP.refreshToken()) body = await send();
    if (!body.ok) { const err = new Error(body.error?.message || "Not saved"); err.code = body.error?.code; err.hint = body.error?.hint; throw err; }
    return body;
  };
  /* the server puts the token only in the page it renders, so read it from there */
  RP.refreshToken = async () => {
    try {
      const html = await (await fetch("/", { cache: "no-store" })).text();
      const boot = JSON.parse(html.match(/window\.RALPHY = (\{.*?\});<\/script>/)?.[1] || "null");
      if (!boot?.token || boot.token === BOOT.token) return false;
      BOOT.token = boot.token; return true;
    } catch { return false; }
  };
  RP.loadContent = async () => { try { const body = await RP.get("/api/content"); data.content = body.content; data.home = body.home; delete data.errors.content; } catch (e) { data.errors.content = e; } };
  RP.loadAccounts = async () => { try { const body = await RP.get("/api/accounts"); data.accounts = body.accounts; data.inbox = body.inbox; delete data.errors.accounts; } catch (e) { data.errors.accounts = e; } };
  RP.loadDetail = async (id) => { try { data.details[id] = (await RP.get(`/api/content/${id.split("/").map(encodeURIComponent).join("/")}`)).content; } catch (e) { data.details[id] = { error: e }; } return data.details[id]; };
  RP.loadTrends = async () => { try { data.trends = await RP.get("/api/trends"); delete data.errors.trends; } catch (e) { data.errors.trends = e; } };
  RP.loadNiche = async (slug) => { try { data.niches[slug] = await RP.get(`/api/trends/${encodeURIComponent(slug)}`); } catch (e) { data.niches[slug] = { error: e }; } return data.niches[slug]; };

  /* ---------- lookups ---------- */
  RP.item = (id) => (data.content || []).find((c) => c.id === id) || null;
  RP.account = (slug) => (data.accounts || []).find((a) => a.slug === slug) || null;
  RP.face = (slug) => RP.account(slug) || (slug === "inbox" ? { slug: "inbox", name: "Inbox", monogram: "IN", color: "df" } : { slug, name: slug, monogram: "?", color: "df" });
  RP.allPosts = () => (data.accounts || []).flatMap((a) => a.posts || []);
  RP.postWhen = (post) => {
    const when = post.status === "published" ? post.posted_at || post.scheduled_at : post.scheduled_at;
    return Number.isFinite(Date.parse(when)) ? when : null;
  };
  RP.inPostScope = (post) => (state.scope === "all" || post.account === state.scope)
    && (state.content.platform === "all" || post.platform === state.content.platform);
  RP.ATTENTION = ["unknown", "failed", "needs_login"];
  RP.UPCOMING = ["planned", "approved", "uploading"];

  /* ---------- routing: #/content, #/view/<account>/<folder>, #/accounts[/<slug>], #/schedule, #/trends[/<niche>],
     #/refs[/<account>/<slug>] ---------- */
  RP.parse = (hash) => {
    const parts = hash.replace(/^#\/?/, "").split("/").filter(Boolean).map(decodeURIComponent);
    const [head, a, b] = parts;
    if (head === "view" && a && b) return { tab: "content", view: `${a}/${b}` };
    if (head === "accounts") return { tab: "accounts", account: a || null };
    if (head === "series") return { tab: "series", account: a || null, series: b || null };
    if (head === "schedule") return { tab: "schedule", account: a || null };
    if (head === "trends") return { tab: "trends", niche: a || null };
    if (head === "refs") return { tab: "refs", ref: a && b ? `${a}/${b}` : null };
    return { tab: "content" };
  };
  RP.href = (route) => {
    if (route.view) return `#/view/${route.view.split("/").map(encodeURIComponent).join("/")}`;
    if (route.tab === "series") return "#/series" + [route.account, route.series].filter(Boolean).map(s => "/" + encodeURIComponent(s)).join("");
    if (route.tab === "accounts") return route.account ? `#/accounts/${encodeURIComponent(route.account)}` : "#/accounts";
    if (route.tab === "schedule") return route.account && !["all", "inbox"].includes(route.account) ? `#/schedule/${encodeURIComponent(route.account)}` : "#/schedule";
    if (route.tab === "trends") return route.niche ? `#/trends/${encodeURIComponent(route.niche)}` : "#/trends";
    if (route.tab === "refs") return route.ref ? `#/refs/${route.ref.split("/").map(encodeURIComponent).join("/")}` : "#/refs";
    return "#/content";
  };
  RP.go = (route, replace = false) => {
    const href = RP.href(route);
    if (location.hash === href) { RP.onRoute(); return; }
    if (replace) { history.replaceState(null, "", href); RP.onRoute(); } else location.hash = href;
  };

  /* ---------- clipboard, toast ---------- */
  RP.copy = async (text, label = "Copied") => {
    try { await navigator.clipboard.writeText(text); }
    catch { const ta = document.createElement("textarea"); ta.value = text; ta.style.position = "fixed"; ta.style.opacity = "0"; document.body.append(ta); ta.select(); try { document.execCommand("copy"); } catch {} ta.remove(); }
    RP.toast(label);
  };
  let toastTimer;
  /* `action` ({label, act, data, ms}) adds a button such as Undo, and the toast stays `ms` (6 s) */
  RP.toast = (text, glyph = "check", tone = "", action = null) => {
    const root = document.querySelector("#toasts"); if (!root) return;
    const btn = action ? `<button class="link" data-act="${esc(action.act)}"${Object.entries(action.data || {}).map(([k, v]) => ` data-${k}="${esc(v)}"`).join("")}>${esc(action.label)}</button>` : "";
    root.innerHTML = `<div class="toast ${tone}" role="status">${glyph ? RP.icon(glyph, "ic-s") : ""}<span>${esc(text)}</span>${btn}</div>`;
    RP.hideTip();
    clearTimeout(toastTimer); toastTimer = setTimeout(() => { root.innerHTML = ""; }, action ? action.ms ?? 6000 : 2800);
  };
  RP.hideToast = () => { clearTimeout(toastTimer); const root = document.querySelector("#toasts"); if (root) root.innerHTML = ""; };
  /* Work the panel does not do itself is a short instruction the person pastes into the agent chat. */
  RP.ask = (text) => RP.copy(text, "Copied for the agent");

  /* ---------- menus ---------- */
  RP.closeMenu = () => { document.querySelector("#menus").innerHTML = ""; RP.menuAnchor?.setAttribute?.("aria-expanded", "false"); RP.menuAnchor = null; };
  RP.openMenu = (anchor, html, opts = {}) => {
    const same = RP.menuAnchor === anchor; RP.closeMenu(); if (same && !opts.force) return;
    const root = document.querySelector("#menus"), panel = document.querySelector("#panel");
    root.innerHTML = `<div class="menu ${opts.cls ?? ""}" role="menu">${html}</div>`;
    const menu = root.firstElementChild, p = panel.getBoundingClientRect(), a = anchor.getBoundingClientRect();
    const mw = menu.offsetWidth, mh = menu.offsetHeight;
    let left = opts.align === "right" ? a.right - p.left - mw : a.left - p.left;
    left = Math.max(8, Math.min(left, p.width - mw - 8));
    let top = a.bottom - p.top + 6, above = false;
    if (top + mh > p.height - 8) { top = a.top - p.top - mh - 6; above = true; }
    top = Math.max(8, Math.min(top, p.height - mh - 8));
    menu.style.left = `${left}px`; menu.style.top = `${top}px`;
    menu.style.setProperty("--origin", `${above ? "bottom" : "top"} ${opts.align === "right" ? "right" : "left"}`);
    RP.menuAnchor = anchor; anchor.setAttribute?.("aria-expanded", "true");
    (menu.querySelector('[aria-checked="true"]') ?? menu.querySelector("button, a"))?.focus({ preventScroll: true });
    RP.hideTip();
  };
  RP.refreshMenu = (html) => { const menu = document.querySelector("#menus .menu"); if (menu) { menu.innerHTML = html; menu.querySelector("button")?.focus({ preventScroll: true }); } };

  /* ---------- tooltips: data-tip, never title ---------- */
  let tipTimer, tipShownAt = 0, tipFor = null;
  RP.hideTip = () => { clearTimeout(tipTimer); tipFor = null; const t = document.querySelector("#tips"); if (t) t.innerHTML = ""; };
  RP.showTip = (el) => {
    const text = el.dataset.tip; if (!text || !el.getClientRects().length) return;
    const root = document.querySelector("#tips"), panel = document.querySelector("#panel");
    root.innerHTML = `<div class="tip" role="tooltip">${esc(text)}</div>`;
    const tip = root.firstElementChild, p = panel.getBoundingClientRect(), r = el.getBoundingClientRect();
    let left = r.left + r.width / 2 - tip.offsetWidth / 2 - p.left; left = Math.max(6, Math.min(left, p.width - tip.offsetWidth - 6));
    let top = r.bottom - p.top + 6; if (top + tip.offsetHeight > p.height - 6) top = r.top - p.top - tip.offsetHeight - 6;
    tip.style.left = `${left}px`; tip.style.top = `${top}px`; tipShownAt = Date.now();
  };
  document.addEventListener("pointerover", (e) => {
    const el = e.target.closest?.("[data-tip]");
    if (el === tipFor) return;
    RP.hideTip(); if (!el || e.pointerType === "touch") return;
    tipFor = el; tipTimer = setTimeout(() => RP.showTip(el), Date.now() - tipShownAt < 600 ? 60 : 520);
  });
  ["pointerdown", "keydown", "scroll", "dragstart"].forEach((type) => document.addEventListener(type, () => RP.hideTip(), true));
  window.addEventListener?.("resize", RP.hideTip);
  document.addEventListener("pointerleave", RP.hideTip);

  /* ---------- drag to chat: an element with data-drag-path leaves the panel as its absolute path ---------- */
  document.addEventListener("dragstart", (e) => {
    const el = e.target.closest?.("[data-drag-path]"); if (!el) return;
    const path = el.dataset.dragPath;
    e.dataTransfer.effectAllowed = "copy";
    e.dataTransfer.setData("text/plain", path);
    e.dataTransfer.setData("text/uri-list", RP.fileUrl(path));
    const ghost = document.createElement("div");
    ghost.className = "dragghost";
    const img = el.querySelector("img")?.getAttribute("src");
    ghost.innerHTML = `${img ? `<span class="thumb"><img src="${esc(img)}" alt=""></span>` : RP.icon("film")}<span class="ell">${esc(el.dataset.dragLabel || path.split("/").pop())}</span>`;
    document.body.append(ghost);
    try { e.dataTransfer.setDragImage(ghost, 18, 23); } catch {}
    setTimeout(() => ghost.remove(), 0);
    el.classList.add("is-dragging");
    RP.dragging = true; RP.stopPreview?.();
  });
  document.addEventListener("dragend", (e) => { e.target.closest?.("[data-drag-path]")?.classList.remove("is-dragging"); RP.dragging = false; });

  /* ---------- live updates: the server watches the files and says what changed ---------- */
  RP.listen = () => {
    if (!window.EventSource) return;
    let pending = [], timer = null;
    const source = new EventSource("/api/events");
    source.addEventListener("change", (e) => {
      try { pending.push(JSON.parse(e.data)); } catch { return; }
      clearTimeout(timer); timer = setTimeout(() => { const batch = pending; pending = []; RP.onChanges(batch); }, 250);
    });
    source.onopen = () => { if (RP.offline) { RP.offline = false; RP.refreshToken(); RP.onChanges([{ type: "library" }]); } };
    source.onerror = () => { RP.offline = true; };
  };
  /* render, versions and notes change what the card and the viewer show; work (the working tree) can make the
     render stale and reloads the live preview */
  RP.onChanges = async (events) => {
    const ids = new Set(), work = new Set();
    let content = false, accounts = false;
    for (const ev of events) {
      if (ev.type === "library") { content = true; accounts = true; }
      if (ev.type === "account") { accounts = true; content = true; }
      if (ev.type === "content") { content = true; ids.add(ev.id); if ((ev.what || []).includes("work")) work.add(ev.id); }
    }
    await Promise.all([content && RP.loadContent(), accounts && RP.loadAccounts()]);
    if (content || accounts || events.some(e => e.type === "series")) RP.seriesChanged?.();
    const open = state.viewer?.id;
    if (open && (ids.has(open) || accounts)) await RP.loadDetail(open);
    for (const id of ids) if (id !== open) delete data.details[id];
    if (content || accounts) RP.refreshWhenIdle();
    if (open && (ids.has(open) || accounts)) RP.viewerRefresh?.();
    if (open && work.has(open)) RP.viewerWorkChanged?.();
  };
})();
