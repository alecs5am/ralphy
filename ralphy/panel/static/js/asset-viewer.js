/* Preview series files in place. A native dialog owns focus and Escape. */
(function () {
  "use strict";
  const RP = window.RP, { esc, icon } = RP;
  const textLimit = 256 * 1024;
  const extension = (item) => item.name.match(/\.([a-z0-9]+)$/i)?.[1].toLowerCase() || "";
  const button = (action, glyph, label, primary = false) =>
    `<button type="button" class="btn${primary ? " av-primary" : ""}" data-av="${action}" title="${label}" aria-label="${label}">${icon(glyph)}<span>${label}</span></button>`;
  const nav = (action, glyph, title) =>
    `<button type="button" class="ibtn" data-av="${action}" aria-label="${title}" title="${title}">${icon(glyph)}</button>`;

  async function showText(view, item, signal) {
    if (item.size === 0) { view.textContent = "This file is empty."; return; }
    const response = await fetch(item.url, { headers: { Range: `bytes=0-${textLimit - 1}` }, signal, mode: "same-origin" });
    if (!response.ok) throw new Error("Couldn’t read this file. Check its location.");
    const body = await response.text();
    const clipped = item.size > textLimit || body.length > textLimit;
    view.innerHTML = `<div class="av-read" tabindex="0">${clipped ? "<p>Showing the first 256 KB.</p>" : ""}<pre></pre></div>`;
    view.querySelector("pre").textContent = body.slice(0, textLimit);
  }

  async function showSlides(view, item) {
    const { slides } = await RP.get("/api/slides?path=" + encodeURIComponent(item.path));
    if (!view.isConnected) return;
    if (!slides.length) throw new Error("No readable slides. Download the file to open the deck.");
    const count = slides.length === 80 ? "First 80 slides" : RP.plural(slides.length, "slide");
    view.innerHTML = `<div class="av-read av-deck" tabindex="0" aria-label="Slide text">
      <p>Slide text · ${count}</p>${slides.map(({ image, text }, i) => {
        const picture = /^data:image\/(?:jpeg|png);base64,/i.test(image) ?
          `<img loading="lazy" src="${esc(image)}" alt="Image from slide ${i + 1}">` : "";
        return `<article><div><h3>Slide ${i + 1}</h3>
          ${text.length ? text.map((line) => `<p>${esc(line)}</p>`).join("") : picture ? "" : "<p>No text on this slide.</p>"}
          </div>${picture}</article>`;
      }).join("")}</div>`;
  }


  const native3D = ext => ["glb", "gltf"].includes(ext);
  const supported3D = ext => native3D(ext) || ["blend","obj","fbx","stl","ply","usd","usda","usdc","usdz","abc"].includes(ext);
  RP.supports3D = item => item.kind === "model" && supported3D(extension(item));

  function modelView(view, item, signal, direct) {
    const native = native3D(extension(item));
    view.classList.add("av-model");
    view.innerHTML = `<div class="av-scene"></div><div class="av-prepare" role="status"></div>
      <div class="av-inspect" hidden>
        <div class="av-geometry"></div>
        <div class="av-angles" role="group" aria-label="Camera">
          <button data-camera="camera" title="Scene camera" aria-label="Scene camera" hidden>${icon("film")}<span>Camera</span></button>
          ${["Front","Side","Top"].map(label=>`<button data-camera="${label.toLowerCase()}">${label}</button>`).join("")}
          <button data-camera="reset" title="Reset view (Home)" aria-label="Reset view">${icon("refresh","ic-s")}<span>Reset</span></button>
        </div>
        <div class="av-shading" role="group" aria-label="Display">
          <button data-mode="orbit" aria-pressed="false" aria-label="Auto-rotate" title="Auto-rotate">${icon("orbit")}<span>Auto-rotate</span></button>
          <button data-mode="wireframe" aria-pressed="false" aria-label="Wireframe" title="Wireframe">${icon("wire")}<span>Wireframe</span></button>
        </div>
        <div class="av-guide">Drag to rotate · Scroll to zoom · Right-drag to pan</div>
      </div>`;
    const scene = view.querySelector(".av-scene"), overlay = view.querySelector(".av-prepare");
    const toolbar = view.querySelector(".av-inspect");
    if (item.thumb) {
      const poster = new Image();
      poster.alt = "";
      poster.src = item.thumb;
      poster.onerror = () => poster.remove();
      overlay.append(poster);
    }
    const prompt = document.createElement("div");
    overlay.append(prompt);
    let controls;
    const ask = message => {
      if (signal.aborted) return;
      toolbar.hidden = true;
      overlay.hidden = false;
      scene.replaceChildren();
      prompt.innerHTML = `${message ? `<p>${esc(message)}</p>` : ""}
        <button class="btn av-primary">${icon("cube")}${message ? "Try again" : "View in 3D"}</button>`;
      prompt.querySelector("button").onclick = start;
    };
    async function start() {
      controls?.();
      prompt.innerHTML = `<i class="spin"></i>${native ? "Loading model…" : "Preparing 3D preview in Blender…"}`;
      try {
        const [engine, file] = await Promise.all([
          import("/static/vendor/model-preview.js"),
          native ? item : RP.post("/api/model-preview", {path:item.path}, {signal}),
        ]);
        if (signal.aborted) return;
        prompt.innerHTML = '<i class="spin"></i>Loading model…';
        controls = engine.mount(scene, file.url);
      } catch (e) { ask([e.message, e.hint].filter(Boolean).join(" ")); }
    }
    scene.addEventListener("model-error", e => ask(e.detail.message), {signal});
    scene.addEventListener("model-ready", ({detail}) => {
      overlay.hidden = true;
      toolbar.hidden = false;
      const stats = [native ? "" : "Static preview", ...["meshes","triangles","points"].map(key =>
        detail[key] ? detail[key].toLocaleString("en-US") + " " + (detail[key] > 1 ? key : key === "meshes" ? "mesh" : key.slice(0,-1)) : "")];
      toolbar.querySelector(".av-geometry").textContent = stats.filter(Boolean).join(" · ");
      toolbar.querySelector('[data-camera="camera"]').hidden = !detail.camera;
      toolbar.querySelector('[data-mode="wireframe"]').hidden = !detail.triangles;
    }, {signal});
    toolbar.addEventListener("click", e => {
      const b = e.target.closest("button");
      if (!b || !controls) return;
      const {mode, camera} = b.dataset;
      if (mode) {
        const active = b.getAttribute("aria-pressed") !== "true";
        b.setAttribute("aria-pressed", active);
        controls[mode](active);
      } else if (camera === "reset") controls.reset();
      else controls.view(camera);
    });
    signal.addEventListener("abort", () => controls?.(), {once:true});
    if (direct || native) start();
    else ask();
  }

  async function display(view, item, signal, direct) {
    const { kind, url, thumb, preview, name } = item, ext = extension(item);
    const title = esc(item.label || name);
    const fail = (message) => { if (!signal.aborted) view.textContent = message; };
    view.textContent = "Loading preview…";
    if (kind === "link") {
      view.innerHTML = `<div class="av-center">${icon("link", "ic-l")}<h2>${title}</h2><p>${esc(url)}</p></div>`;
    } else if (kind === "web" || ext === "pdf") {
      const src = kind === "web" ? preview : url;
      if (!src || (kind === "web" && !src.startsWith("/stage/"))) return fail("Reopen the file to refresh the preview.");
      view.innerHTML = `<iframe title="${title}" ${kind === "web" ? 'sandbox="allow-scripts"' : ""}
        referrerpolicy="no-referrer" src="${esc(src)}"></iframe>`;
    } else if (kind === "image" || kind === "video" || kind === "audio") {
      if (kind === "audio") view.innerHTML = `<div class="av-center">${icon("volume", "ic-l")}<h2>${title}</h2>
        <audio controls preload="metadata" aria-label="${title}"></audio></div>`;
      else if (kind === "video") view.innerHTML = `<video controls playsinline preload="metadata" aria-label="${title}"></video>`;
      else view.innerHTML = `<img alt="${title}">`;
      const media = view.querySelector("img,video,audio");
      media.addEventListener("error", () => fail("This browser can’t show the file. Try downloading it."), { signal });
      if (kind !== "image") signal.addEventListener("abort", () => {
        media.pause(); media.removeAttribute("src"); media.load();
      });
      media.src = url;
    } else if (RP.supports3D(item)) {
      modelView(view, item, signal, direct);
    } else if (ext === "pptx" || ext === "ppsx") {
      await showSlides(view, item);
    } else if (["txt", "md", "csv", "srt", "vtt"].includes(ext)) {
      await showText(view, item, signal);
    } else {
      const fallback = () => {
        view.innerHTML = `<div class="av-center"><h2>No preview available</h2>
          <p>Show the file in its folder or download a copy.</p></div>`;
      };
      if (!thumb) return fallback();
      const image = new Image();
      image.alt = "Preview of " + name;
      image.addEventListener("error", fallback, { signal });
      view.replaceChildren(image);
      image.src = thumb;
    }
  }

  async function copy(dialog, text) {
    try { await navigator.clipboard.writeText(text); }
    catch {
      const field = document.createElement("textarea");
      field.value = text;
      field.style.cssText = "position:fixed;opacity:0";
      const focused = document.activeElement;
      dialog.append(field);
      field.select();
      try {
        if (!document.execCommand("copy")) throw new Error("Allow clipboard access and try again.");
      } finally { field.remove(); focused?.focus(); }
    }
  }

  RP.previewAsset = (items, startIndex = 0) => {
    if (!items[startIndex]) return;
    document.querySelector("dialog.asset-viewer[open]")?.close();
    const dialog = document.createElement("dialog");
    dialog.className = "asset-viewer";
    dialog.setAttribute("aria-label", "File preview");
    dialog.innerHTML = `<header>${nav("close", "x", "Close preview")}
      <div class="grow" aria-live="polite"><h2 class="ell"></h2><p class="ell"></p></div>
      ${items.length > 1 ? `<nav aria-label="File navigation">${nav("prev", "left", "Previous file")}<span></span>${nav("next", "right", "Next file")}</nav>` : ""}
      </header><div class="av-stage"></div><footer></footer><div class="av-status" role="status"></div>`;
    document.getElementById("panel").append(dialog);
    const find = (selector) => dialog.querySelector(selector);
    const stage = find(".av-stage"), footer = find("footer"), status = find(".av-status");
    let index, controller, timer;

    function show(i, direct = false) {
      if (!items[i] || index === i) return;
      index = i;
      controller?.abort();
      controller = new AbortController();
      const { signal } = controller;
      status.textContent = "";
      const item = items[i], ext = extension(item), link = item.kind === "link";
      const href = link && /^https?:\/\//i.test(item.url) ? item.url
        : item.kind === "web" && item.preview?.startsWith("/stage/") ? item.preview
        : !link && ext === "pdf" && item.url.startsWith("/files/") ? item.url : null;
      const info = [ext.toUpperCase(), item.size == null ? "" : RP.bytes(item.size)].filter(Boolean);
      find("header h2").textContent = item.label || item.name;
      find("header p").textContent = link ? item.url : item.path;
      find("header p").title = item.absolute || item.path;
      if (items.length > 1) {
        find("nav span").textContent = `${i + 1} of ${items.length}`;
        find('[data-av="prev"]').disabled = i === 0;
        find('[data-av="next"]').disabled = i === items.length - 1;
        if (!find("header").contains(document.activeElement) || document.activeElement.disabled)
          find('[data-av="close"]').focus();
      }
      footer.innerHTML = `<span class="grow ell av-info">${link ? "Website" : esc(info.join(" · "))}</span>
        ${button("copy", "copy", link ? "Copy link" : "Copy path")}
        ${link ? "" : button("reveal", "folder", "Show in folder") + button("download", "publish", "Download")}
        ${!link && ext === "blend" ? button("blender", "ext", "Open in Blender", true) : ""}
        ${href ? `<a class="btn av-primary" href="${esc(href)}" target="_blank" rel="noopener noreferrer">${icon("ext")}Open in new tab</a>` : ""}`;
      const view = document.createElement("div");
      view.className = "av-content";
      stage.replaceChildren(view);
      display(view, item, signal, direct).catch((error) => {
        if (!signal.aborted) view.textContent = error.message || "Preview unavailable. Download the file to view it.";
      });
    }

    async function run(button) {
      const action = button.dataset.av, item = items[index], { signal } = controller;
      if (action === "close") return dialog.close();
      if (action === "prev" || action === "next") return show(index + (action === "prev" ? -1 : 1));
      if (action === "download") {
        const a = document.createElement("a");
        a.href = item.url; a.download = item.name; a.click();
        return;
      }
      if (button.getAttribute("aria-busy") === "true") return;
      button.setAttribute("aria-busy", "true");
      let message;
      try {
        if (action === "copy") {
          await copy(dialog, item.absolute || item.url);
          message = item.kind === "link" ? "Link copied" : "Path copied";
        } else {
          await RP.post("/api/assets/" + action, { path: item.path });
          message = action === "blender" ? "Opening Blender…" : "Opening folder…";
        }
      } catch (error) {
        message = [error.message, error.hint].filter(Boolean).join(" ");
      } finally { button.removeAttribute("aria-busy"); }
      if (signal.aborted) return;
      clearTimeout(timer);
      status.textContent = message;
      timer = setTimeout(() => { status.textContent = ""; }, message.length > 36 ? 6000 : 2400);
    }

    dialog.addEventListener("click", (event) => {
      const button = event.target.closest("button[data-av]");
      if (button && !button.disabled) run(button);
    });
    dialog.addEventListener("keydown", (event) => {
      if (event.defaultPrevented || event.altKey || event.ctrlKey || event.metaKey || event.shiftKey ||
          event.target.closest("video,audio,canvas,iframe,input,textarea")) return;
      if (event.key === "ArrowLeft" || event.key === "ArrowRight") {
        event.preventDefault();
        show(index + (event.key === "ArrowLeft" ? -1 : 1));
      }
    });
    const close = () => dialog.close();
    window.addEventListener("hashchange", close);
    dialog.addEventListener("close", () => {
      window.removeEventListener("hashchange", close);
      controller?.abort();
      clearTimeout(timer);
      dialog.remove();
    }, { once: true });
    dialog.showModal();
    show(startIndex, true);
  };
})();
