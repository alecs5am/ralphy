/* Build a standalone client gallery. Only the chosen display names and media enter the document. */
(function () {
  "use strict";
  const RP = window.RP, { esc, icon } = RP;
  const types = {
    image: { png: "png", apng: "apng", jpg: "jpeg", jpeg: "jpeg", webp: "webp", gif: "gif", avif: "avif", bmp: "bmp" },
    audio: { mp3: "mpeg", m4a: "mp4", aac: "aac", ogg: "ogg", opus: "ogg", wav: "wav", flac: "flac", weba: "webm" },
    video: { mp4: "mp4", m4v: "mp4", mov: "quicktime", webm: "webm" },
  };

  function display(text, fallback) {
    const label = String(text || "").trim();
    return (/^(?:file:|[a-z]:[\\/]|[\\/])/i.test(label) ? label.split(/[\\/]/).pop() : label) || fallback;
  }

  function source({ kind, url }) {
    const link = kind === "link", path = link ? new URL(url) : new URL(url, location.origin);
    if (path.username || path.password || !["http:", "https:"].includes(path.protocol)) {
      throw new Error("Use a public HTTP or HTTPS link.");
    }
    if (link) {
      if (path.origin === location.origin || /^(?:127\.|0\.0\.0\.0$|\[::1\]$)|(?:^|\.)localhost\.?$/i.test(path.hostname)) {
        throw new Error("Use a public link the recipient can open.");
      }
      return { path };
    }
    const ext = path.pathname.split(".").pop().toLowerCase();
    if (path.origin !== location.origin || !path.pathname.startsWith("/files/") ||
        !Object.hasOwn(types, kind) || !Object.hasOwn(types[kind], ext)) {
      throw new Error("Select local images, audio, video or public links.");
    }
    return { path, mime: kind + "/" + types[kind][ext] };
  }

  // Slice on multiples of three so only the last base64 fragment can have padding.
  // Keep the assembled media in Blob storage without building a giant HTML string.
  async function embed(parts, { path, mime }, name) {
    const response = await fetch(path.href, { mode: "same-origin", redirect: "error" });
    if (!response.ok) throw new Error("Unable to read " + name + ". Refresh and try again.");
    const file = await response.blob(), step = 3 * 512 * 1024;
    if (!file.size) throw new Error(name + " is empty.");
    parts.push("data:" + mime + ";base64,");
    for (let offset = 0; offset < file.size; offset += step) {
      const fragment = await new Promise((resolve, reject) => {
        const reader = new FileReader();
        reader.onload = () => resolve(reader.result.slice(reader.result.indexOf(",") + 1));
        reader.onerror = () => reject(new Error("Unable to read " + name + "."));
        reader.readAsDataURL(file.slice(offset, offset + step));
      });
      parts.push(new Blob([fragment]));
    }
  }

  // This function runs entirely in the downloaded HTML, without panel APIs.
  function playGallery() {
    const pages = Array.from(document.querySelectorAll("figure"));
    const index = Array.from(document.querySelectorAll("nav a"));
    const [prev, next] = document.querySelectorAll("header button");
    let at = 0;
    function show(i) {
      if (i < 0 || i >= pages.length) return;
      if (i !== at) pages[at].querySelector("audio,video")?.pause();
      pages[at].hidden = true;
      index[at].removeAttribute("aria-current");
      at = i;
      pages[at].hidden = false;
      index[at].setAttribute("aria-current", "true");
      index[at].scrollIntoView({ block: "nearest", inline: "nearest" });
      document.querySelector("output").textContent = (at + 1) + " / " + pages.length;
      prev.disabled = at === 0;
      next.disabled = at === pages.length - 1;
    }
    index.forEach((a, i) => a.addEventListener("click", event => {
      event.preventDefault();
      show(i);
    }));
    pages.forEach(page => {
      page.hidden = true;
      const media = page.querySelector("img,audio,video");
      if (!media) return;
      const failed = () => {
        const fallback = page.querySelector(".fallback");
        media.hidden = true;
        fallback.hidden = false;
        fallback.querySelector("a").href = media.src;
      };
      media.addEventListener("error", failed);
      if (media.error || (media.tagName === "IMG" && media.complete && !media.naturalWidth)) failed();
    });
    prev.onclick = () => show(at - 1);
    next.onclick = () => show(at + 1);
    document.addEventListener("keydown", event => {
      if (event.altKey || event.ctrlKey || event.metaKey || event.target.matches("audio,video")) return;
      if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") return;
      event.preventDefault();
      show(at + (event.key === "ArrowLeft" ? -1 : 1));
      if (event.target.closest("nav")) index[at].focus({ preventScroll: true });
    });
    document.body.classList.add("ready");
    show(0);
  }

  const style = `
    * { box-sizing:border-box }
    :root { color-scheme:dark; background:#0e0e10; color:#f5f5f7; --muted:#a9a9b0; --gap:clamp(16px,2.4vw,36px);
      font:15px/1.4 -apple-system,BlinkMacSystemFont,"Helvetica Neue","Segoe UI Variable Text","Segoe UI",system-ui,sans-serif;
      scrollbar-color:#56565e transparent; scrollbar-width:thin }
    [hidden] { display:none !important }
    ::selection { background:#235fa0; color:white }
    :focus-visible { outline:2px solid #65b5ff; outline-offset:2px }
    body,figure,h1,h2 { margin:0 }
    body { padding:0 var(--gap) var(--gap) }
    header,header div,nav a,figure,.link { display:flex; align-items:center }
    header { justify-content:space-between; gap:16px; padding:16px 0 }
    h1 { font-size:clamp(18px,2vw,26px); line-height:1.2; letter-spacing:-.03em; font-weight:600; overflow-wrap:anywhere;
      display:-webkit-box; -webkit-box-orient:vertical; -webkit-line-clamp:3; overflow:hidden }
    header div { gap:8px; flex:none }
    output { font-variant-numeric:tabular-nums; color:var(--muted); margin-right:8px; font-size:14px }
    button { border:0; background:#252529; color:inherit; border-radius:50%; width:42px; height:42px;
      display:grid; place-items:center; cursor:pointer }
    button:disabled { opacity:.38; cursor:default }
    svg { width:20px; height:20px; flex:none; stroke-width:1.5 }
    body:not(.ready) header div, .single header div, .single nav { display:none }
    body.ready { display:grid; height:100vh; height:100dvh; grid-template-rows:auto minmax(0,1fr) }
    .ready main { display:grid; grid-template-columns:minmax(0,1fr) clamp(244px,24vw,344px); gap:var(--gap); min-height:0 }
    .ready.single main { grid-template-columns:minmax(0,1fr) }
    article { min-width:0; min-height:0 }
    figure { height:75vh; background:#060607; border-radius:14px; justify-content:center;
      flex-direction:column; gap:24px; text-align:center; overflow:auto }
    .ready figure { height:100% }
    img,video { display:block; min-height:0; width:100%; height:100%; object-fit:contain; border-radius:inherit }
    audio { width:min(88%,480px); flex:none }
    h2 { font-size:clamp(22px,3vw,42px); letter-spacing:-.03em; line-height:1.15; font-weight:550;
      max-width:min(86%,32ch); overflow-wrap:anywhere; text-wrap:balance }
    a { color:#6cb7ff; text-underline-offset:3px }
    .link { gap:10px; text-decoration:none; font-size:17px; max-width:90%; overflow-wrap:anywhere }
    nav { overflow:auto; padding:4px; scrollbar-width:thin }
    nav a { min-height:56px; padding:12px 14px; margin-bottom:4px; gap:14px; text-decoration:none; color:var(--muted);
      font-weight:500; overflow-wrap:anywhere; border-radius:10px; transition:background .15s, color .15s }
    nav a[aria-current] { background:#28282e; color:#fff }
    nav a[aria-current] svg { color:#6cb7ff }
    nav svg { width:18px; height:18px }
    @media (hover:hover) {
      button:hover:enabled { background:#3a3a40 }
      nav a:hover { background:#212125; color:white }
      .link:hover { text-decoration:underline }
    }
    @media (max-width:740px) and (orientation:portrait), (max-width:540px) {
      header { padding:12px 0 }
      header div { gap:5px }
      .ready:not(.single) main { grid-template-columns:minmax(0,1fr); grid-template-rows:minmax(0,1fr) min(31dvh,260px); gap:12px }
      nav a { min-height:46px; padding:10px }
      output { font-size:13px }
    }
    @media (prefers-reduced-motion:no-preference) {
      .ready figure:not([hidden]) { animation:enter .22s cubic-bezier(.2,.8,.2,1) }
      @keyframes enter { from { opacity:.6; transform:translateY(4px) } }
    }`;

  RP.makePresentation = async (title, items, onProgress) => {
    if (!items.length) throw new Error("Choose at least one item.");
    const entries = items.map(item => ({ name: display(item.name, item.kind), kind: item.kind, ...source(item) }));
    const heading = esc(display(title, "Preview"));
    const parts = [`<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="referrer" content="no-referrer">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data:; media-src data:; base-uri 'none'; form-action 'none'">
<title>${heading}</title><style>${style}</style></head>
<body class="${entries.length === 1 ? "single" : ""}">
<header><h1>${heading}</h1><div><output></output>
<button aria-label="Previous">${icon("left")}</button><button aria-label="Next">${icon("right")}</button></div></header>
<main><article aria-live="polite">`];
    const nav = [], glyph = { image: "eye", audio: "volume", video: "film", link: "link" };
    for (const [i, entry] of entries.entries()) {
      const { name, kind, path } = entry, label = esc(name);
      nav.push(`<a href="#item-${i}">${icon(glyph[kind])}<span>${label}</span></a>`);
      parts.push(`<figure id="item-${i}" aria-label="${label}">`);
      if (kind === "link") {
        parts.push(`<h2>${label}</h2><a class="link" href="${esc(path.href)}" target="_blank" rel="noopener noreferrer">${esc(path.hostname)}${icon("ext")}</a>`);
      } else {
        if (kind === "audio") parts.push(`<h2>${label}</h2>`);
        parts.push(kind === "image" ? `<img alt="${label}" loading="lazy" decoding="async" src="`
          : `<${kind} controls playsinline preload="metadata" aria-label="${label}" src="`);
        await embed(parts, entry, name);
        parts.push(kind === "image" ? '">' : `"></${kind}>`);
        parts.push(`<p class="fallback" hidden>Preview unavailable. <a download="${label}">Save file</a></p>`);
      }
      parts.push("</figure>");
      onProgress?.(i + 1, entries.length);
    }
    parts.push(`</article><nav aria-label="Contents">${nav.join("")}</nav></main>
<script>(${playGallery})();</script></body></html>`);
    return new Blob(parts, { type: "text/html;charset=utf-8" });
  };
})();
