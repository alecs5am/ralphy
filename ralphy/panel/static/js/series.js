/* Account formats, series, working files and client selections. */
(function () {
  "use strict";
  const RP = window.RP, {esc, icon, ui: UI, actions: A, data, state} = RP;
  const $ = sel => document.querySelector(sel);
  const kinds = {all:"All", web:"HTML", link:"Links", model:"3D models", deck:"Decks", image:"Images", audio:"Audio", video:"Video", document:"Documents", folder:"Folders", source:"Files", missing:"Missing"};
  const glyphs = {web:"ext", link:"link", model:"cube", deck:"library", image:"eye", audio:"volume", video:"film", document:"note", folder:"folder", missing:"exclaim"};
  const title = a => a.label || a.name;
  const folder = v => v.id.split("/")[1];
  const active = () => ["series", "accounts"].includes(state.route.tab);
  const accounts = () => [...(data.accounts || []).filter(a => !a.archived), ...(data.inbox?.videos ? [{slug:"inbox",name:"Inbox"}] : [])];
  const account = () => state.route.account || accounts()[0]?.slug;
  const accountName = slug => RP.face(slug).name;
  const seriesFor = slug => (data.series || []).filter(p => p.account === slug);
  const formats = () => (data.formats || []).filter(f => f.account === account());
  const current = () => seriesFor(account()).find(p => p.key === state.route.series);
  const videos = p => (p?.videos || []).map(v => RP.item(`${p.account}/${v}`)).filter(Boolean);
  const available = slug => (data.content || []).filter(v => v.account === slug && !v.archived).sort((a,b) => b.number-a.number);
  const locationKey = () => `${account()}/${state.route.series || ""}`;
  const store = {type:"all", source:"", selected:new Map(), layout:state.seriesLayout, limit:80, picking:false};
  const go = (slug, key) => {
    state.overlay = null; state.query = ""; state.searchOpen = false;
    RP.go({tab:"series",account:slug,series:key});
  };
  const button = (action, label, glyph, attr="", cls="btn") =>
    `<button type="button" class="${cls}" data-act="${action}" ${attr}>${glyph ? icon(glyph,"ic-s") : ""}${esc(label)}</button>`;
  const ib = (action, label, glyph, attr="") => `<button type="button" class="ibtn" data-act="${action}" aria-label="${esc(label)}" ${UI.tip(label)} ${attr}>${icon(glyph)}</button>`;
  const mi = (action, label, glyph, attr="") => `<button class="mi" data-act="${action}" ${attr}>${icon(glyph,"ic-s")}<span class="mi-l">${esc(label)}</span></button>`;
  const empty = (msg, actions="") => UI.empty({title:msg,actions,iconName:"stack"});
  const bad = e => RP.toast(e.message,"exclaim","is-bad");
  const refresh = () => { if (active()) RP.refreshWhenIdle(); };
  let ticket = 0, lastKey, deleting = false;
  function setContext(route) {
    if (route.tab !== "series" || lastKey === locationKey()) return;
    lastKey = locationKey();
    Object.assign(store,{type:"all",source:"",limit:80,assets:null,error:null,selected:new Map(),picking:false});
    if ($("#main")) $("#main").scrollTop = 0;
  }
  async function load() {
    if (deleting) return;
    const id = ++ticket;
    const {series:key, tab} = state.route, slug = account();
    try {
      const both = tab === "series" && key && slug;
      const [catalog, body] = await Promise.all([RP.get("/api/series"), both && RP.get("/api/assets?"+new URLSearchParams({account:slug,key}))]);
      if (id !== ticket) return;
      data.series = catalog.series; data.formats = catalog.formats;
      if (both) { store.assets = body.assets.map(asset); store.truncated = body.truncated; }
      store.error = null;
    } catch (e) { if (id === ticket) store.error = e; }
    refresh();
  }
  RP.seriesChanged = () => { if (active()) return load(); };
  RP.seriesRoute = route => {
    if ($(".sr-dialog[open]")) $(".sr-dialog[open]").close();
    if (!active()) { ++ticket; return; }
    setContext(route);
    load();
  };
  RP.seriesVideos = () => state.route.tab === "series" && current() ? videos(current()).map(v => v.id) : null;
  A["series-open"] = el => { RP.closeMenu(); go(el.dataset.account || account(), el.dataset.key); };
  A["series-account"] = el => {
    if (el.value === "+") return A["account-new"]();
    store.format=""; go(el.value, gallery() ? "models" : undefined);
  };
  A["sr-format"] = el => { store.format=el.value; $("#main").scrollTop=0; RP.repaint(); };
  A["series-from-video"] = async el => {
    RP.closeMenu();
    const [slug, v] = el.dataset.id.split("/");
    try {
      const catalog = await RP.get("/api/series");
      const p = catalog.series.find(p => p.account === slug && p.videos.includes(v));
      go(slug, p?.key || "video-"+v);
    } catch(e) { bad(e); }
  };
  const to = p => `data-account="${esc(p.account)}" data-key="${esc(p.key)}"`;
  UI.accountSeries = a => `<button class="cell acct-series" data-act="series-open" data-account="${esc(a.slug)}">${icon("stack")}<span class="grow">Formats &amp; series</span><span class="t-sub">${data.series ? seriesFor(a.slug).length : ""}</span>${icon("right","ic-s")}</button>`;
  UI.accountSeriesList = a => {
    const list = seriesFor(a.slug).slice(0,4);
    return list.length ? `<div class="sect">Series</div><div class="group">${list.map(p => `<button class="cell" data-act="series-open" ${to(p)}>${UI.thumb(videos(p)[0]?.poster)}<span class="ell grow">${esc(p.name)}</span><span class="t-sub">${RP.plural(p.videos.length,"video")}</span>${icon("right","ic-s")}</button>`).join("")}</div>` : "";
  };
  function seriesCard(p) {
    const eps = videos(p), shots = eps.filter(v => v.poster).slice(0,3);
    if (!shots.length) {
      const cover = p.items.find(i=>i.cover)?.cover || p.items.find(i=>!/^(https?:)/i.test(i.path) && /\.(png|jpe?g|webp)$/i.test(i.path))?.path;
      if (cover) shots.push({poster:"/files/"+urlPath(cover)});
    }
    return `<button class="sr-card" data-act="series-open" ${to(p)}>
      <span class="sr-cover">${shots.length ? shots.map(v => `<img loading="lazy" decoding="async" alt="" src="${esc(v.poster)}">`).join("") : icon("stack","ic-l")}</span>
      <span class="sr-name ell">${esc(p.name)}</span><span class="t-sub">${RP.plural(eps.length,"video")}${p.items.length ? ` · ${p.items.length} pinned` : ""}</span></button>`;
  }

  const gallery = () => state.route.series === "models";
  const count = n => `<span class="sr-count">${n}</span>`;
  function libraryNav(slug, choices, filter, list) {
    const models = gallery();
    const nav = (label,glyph,key,active) => `<button class="sr-dest" data-act="sr-dest" data-key="${key}" aria-pressed="${active}">${icon(glyph)}${label}</button>`;
    const options = [["","All formats"], ...formats().map(f=>[f.id,f.name])];
    return `<aside class="sr-nav" aria-label="Library">
      <div class="sr-switch">${UI.avatar(slug,"avatar-s")}${UI.select({value:slug,options:choices,label:"Account",act:"series-account"})}</div>
      ${nav("All series","stack","",!models && !filter)}${nav("3D models","cube","models",models)}
      ${formats().length ? `<div class="sr-nav-list"><h2>Formats</h2>
        ${formats().map(f=>`<button data-act="sr-dest" data-format="${esc(f.id)}" aria-pressed="${!models && f.id===filter}">
          <span>${esc(f.name)}</span>${count(list.filter(p=>p.format_id===f.id).length)}</button>`).join("")}</div>
        ${models ? "" : UI.select({value:filter,options,label:"Format",act:"sr-format",cls:"sr-compact"})}` : ""}
    </aside>`;
  }
  A["sr-dest"] = el => {
    store.format=el.dataset.format||"";
    if (state.route.series || el.dataset.key) go(account(), el.dataset.key || undefined);
    else { $("#main").scrollTop=0; RP.repaint(); }
  };
  function indexView() {
    const slug = account(), list = seriesFor(slug), all = available(slug), q = state.query.trim().toLowerCase();
    const used = new Set(list.flatMap(p => p.videos));
    const other = all.filter(v => !used.has(folder(v)));
    const choices = accounts().map(a => [a.slug,a.name]);
    if (!choices.length) return empty("Create an account to organize your videos",button("account-new","New account","plus"));
    choices.push(["+","New account…"]);
    const match = txt => !q || txt.toLowerCase().includes(q);
    const format = formats().find(f=>f.id===store.format), filter = format?.id || "";
    const nav = libraryNav(slug, choices, filter, list);
    if (gallery()) return `<div class="sr-index">${nav}<div class="sr-content">${modelLibrary(list, q)}</div></div>`;
    let total = 0;
    const visible = new Set();
    const groups = [...formats(),{id:"",name:"Other series"}].map(f => {
      if (filter && f.id !== filter) return "";
      const series = list.filter(p => (p.format_id || "") === f.id && match([f.name,p.name,p.description,...p.items.map(i=>i.label+" "+i.path),...videos(p).map(v => v.title+" "+v.id)].join(" ")));
      if (!series.length && (!f.id || !match(f.name))) return "";
      total += series.length;
      for (const p of series) for (const v of videos(p)) visible.add(v.id);
      const id = `data-id="${esc(f.id)}"`;
      const heading = !filter && (f.id || formats().length) ? `<div class="row"><h2>${esc(f.name)}</h2>${count(series.length)}
        ${f.id ? ib("format-menu","Manage format","more",id) : ""}</div>` : "";
      return `<section class="sr-group">${heading}
        ${f.description ? `<p class="t-sub sr-description">${esc(f.description)}</p>` : ""}
        <div class="sr-covers">${series.map(seriesCard).join("")}${series.length ? "" : button("series-new","Add a series","plus",id,"btn btn-tint")}</div></section>`;
    }).join("");
    const loose = filter ? [] : other.filter(v => match(v.title+" "+v.id));
    return `<div class="sr-index">${nav}<div class="sr-content">
      <div class="row sr-tools">
        <div class="sr-title grow"><div class="row"><h1>${esc(format?.name || "All series")}</h1>
          ${filter ? ib("format-menu","Manage format","more",`data-id="${esc(filter)}"`) : ""}</div>
          <div class="t-sub sr-summary">${total} series · ${RP.plural(visible.size + loose.length,"video")}</div></div>
        ${button("format-new","New format","plus")}${button("series-new","New series","plus",`data-id="${esc(filter)}"`,"btn btn-primary")}</div>
      ${groups || (q || loose.length ? "" : UI.empty({title:"Group related videos into a series",text:"A format can hold several series. Each series brings its videos and working files together.",iconName:"stack",actions:button("series-new","New series","plus")}))}
      ${loose.length ? `<section class="sr-group"><div class="row"><h2>Without a series</h2>${count(loose.length)}</div>
        <div class="sr-loose">${loose.map(v => `<button class="cell" data-act="series-open" data-account="${esc(slug)}" data-key="video-${esc(folder(v))}">${UI.thumb(v.poster)}<span class="grow ell">${esc(v.title)}</span>${icon("right","ic-s")}</button>`).join("")}</div></section>` : ""}
      ${!groups && !loose.length && q ? empty("No matching series",button("search-clear","Clear search")) : ""}</div></div>`;
  }


  const layoutSwitch = () => UI.seg({key:"assets",label:"View",value:store.layout,act:"sr-layout",
    options:[["grid",icon("grid")+'<span class="sr-a11y">Grid view</span>'],["list",icon("list")+'<span class="sr-a11y">List view</span>']]});
  const fileType = a => a.name.split(".").pop().toUpperCase();
  const reading = text => `<div class="sr-reading" role="status"><i class="spin"></i>${text}</div>`;
  const moreRows = rows => (rows.length>store.limit ? button("sr-more-rows",`Show more · ${rows.length-store.limit} left`,"down","","btn sr-load") : "")
    + (store.truncated ? '<p class="t-sub">Scan limit reached. Browse a video folder to see the rest.</p>' : "");
  function modelLibrary(list,q) {
    const catalog = store.assets || [], groups = new Map(list.map(p=>[p.key,p.name]));
    const all = catalog.filter(a => (!store.source || a.series.includes(store.source))
      && (!q || [a.path,a.label,...a.series.map(k=>groups.get(k))].join(" ").toLowerCase().includes(q)));
    const choices = [["","All series"],...list.filter(p=>catalog.some(a=>a.series.includes(p.key))).map(p=>[p.key,p.name])];
    const types = [...new Set(catalog.map(fileType))].sort();
    const rows = all.filter(a => store.type==="all" || fileType(a)===store.type);
    store.rows=rows;
    const shown=rows.slice(0,store.limit);
    shown.forEach((a,i)=>{ a.index=i; a.group=a.series.map(k=>groups.get(k)).filter(Boolean)[0]; });
    return `<div class="row sr-tools">
      <div class="sr-title grow"><h1>3D models</h1>${store.assets ? `<div class="t-sub sr-summary">${RP.plural(rows.length,"model")} · ${esc(accountName(account()))}</div>` : ""}</div>
      ${choices.length>1 ? UI.select({value:store.source,options:choices,label:"Series",act:"sr-source"}) : ""}${layoutSwitch()}</div>
      ${types.length>1 ? `<div class="sr-filters">${["all",...types].map(k=>typeButton(k,k==="all"?"All":k, k==="all"?all.length:all.filter(a=>fileType(a)===k).length)).join("")}</div>` : ""}
      ${!store.assets ? reading("Finding 3D models…") : rows.length ? `<div class="sr-files is-${store.layout}">${shown.map(card).join("")}</div>` :
        catalog.length ? empty("No matching models",button("sr-reset","Clear filters")) :
        UI.empty({title:"No 3D models yet",text:"Add a model or a folder of models to a series. Files in video folders appear here automatically.",iconName:"cube",actions:button("series-open","Browse series","left")})}
      ${moreRows(rows)}`;
  }
  const typeButton = (k,label,n) => `<button class="sr-filter" aria-pressed="${store.type === k}" data-act="sr-filter" data-type="${k}">${k==="model"?icon("cube","ic-s"):""}${label}${count(n)}</button>`;

  const absolute = path => data.home + (data.home.includes("\\") ? "\\"+path.replaceAll("/","\\") : "/"+path);
  const urlPath = path => path.split("/").map(encodeURIComponent).join("/");
  function asset(a) {
    const link = a.kind === "link", file = urlPath(a.path), stamp = "?t="+a.modified;
    const url = link ? a.path : "/files/"+file+stamp;
    const thumb = a.cover ? "/files/"+urlPath(a.cover) : a.kind === "image" ? url : a.kind === "video" ? "/poster/"+file+stamp :
      ["model","web","deck"].includes(a.kind) ? "/api/asset-preview?path="+encodeURIComponent(a.path)+"&t="+a.modified : null;
    return {...a,url,thumb,absolute:link ? a.path : absolute(a.path)};
  }
  const render = v => ({kind:"video",name:v.title,path:`${v.account}/videos/${folder(v)}/render.mp4`,absolute:v.render,url:v.media_url,thumb:v.poster});
  const eligible = a => ["image","audio","video","link"].includes(a.kind) && !/\.svg$/i.test(a.path);
  const selected = a => store.selected.has(a.path);
  const tick = a => `<span class="sr-tick" aria-hidden="true">${selected(a) ? icon("check","ic-s") : ""}</span>`;
  function episode(v) {
    const key = folder(v), picking = store.picking && v.media_url;
    return `<div class="sr-episode">
      <button class="sr-video" data-act="${picking ? "sr-pick-video" : "open-item"}" data-id="${esc(v.id)}"
        ${picking ? `aria-pressed="${selected(render(v))}"` : ""} draggable="true" data-drag-path="${esc(v.drag_path)}" data-drag-label="${esc(v.title)}">
        <span class="sr-frame">${v.poster ? `<img loading="lazy" src="${esc(v.poster)}" alt="">` : icon("film")}${picking ? tick(render(v)) : v.duration ? `<small>${RP.dur(v.duration)}</small>` : ""}</span>
        <span><span class="t-foot">#${esc(key.split("-")[0])}</span><b>${esc(v.title)}</b></span></button>
      ${ib("sr-video-menu","Manage video","more",`data-id="${esc(v.id)}"`)}</div>`;
  }
  function thumbnail(a) {
    const model = /\.glb$/i.test(a.name) && a.size <= 16*1024*1024;
    return `<span class="sr-thumb">${icon(glyphs[a.kind] || "note","ic-l")}
      ${a.thumb ? `<img src="${esc(a.thumb)}" ${model ? `data-model="${esc(a.url)}"` : ""} alt="" loading="lazy" decoding="async" draggable="false">` : ""}
      ${a.pin != null && store.type !== "all" && !store.picking ? `<i class="sr-pin-mark" title="Pinned">${icon("bookmark","ic-s")}</i>` : ""}
      ${a.kind === "video" ? `<i>${icon("play","ic-s")}</i>` : ""}
      ${RP.supports3D(a) ? `<small>${icon("cube","ic-s")}View in 3D</small>` : ["web","deck"].includes(a.kind) ? `<small>${esc(fileType(a).slice(0,9))}</small>` : ""}
      ${store.picking && eligible(a) ? tick(a) : ""}</span>`;
  }

  // Only draw small, visible native models without cover art. Share one slot and release the GPU after each shot.
  const posters = new Map();
  let drawing = false;
  function showPoster(img) {
    const key = img.dataset.model, src = posters.get(key);
    delete img.dataset.model;
    delete img.dataset.pending;
    if (src) {
      img.classList.add("sr-rendered");
      img.src = src;
    } else img.remove();
  }
  async function drawPoster(url) {
    const engine = await import("/static/vendor/model-preview.js");
    const box = document.createElement("div");
    box.className = "sr-render-stage";
    box.inert=true;
    document.body.append(box);
    let release, timer;
    try {
      return await new Promise(resolve => {
        timer=setTimeout(()=>resolve(""),15000);
        box.addEventListener("model-error", ()=>resolve(""), {once:true});
        box.addEventListener("model-ready", () => {
          try { resolve(box.querySelector("canvas").toDataURL("image/webp",.87)); }
          catch { resolve(""); }
        }, {once:true});
        release=engine.mount(box,url);
      });
    } finally { clearTimeout(timer); release?.(); box.remove(); }
  }
  async function drawNext() {
    if (drawing || document.hidden || $("dialog[open]") || state.viewer) return;
    const target = Array.from(document.querySelectorAll(".sr-thumb img[data-pending]")).find(el=>{
      const r=el.getBoundingClientRect();
      return r.bottom > 0 && r.top < innerHeight;
    });
    if (!target) return;
    drawing=true;
    const url=target.dataset.model;
    if (!posters.has(url)) {
      if (posters.size >= 100) posters.delete(posters.keys().next().value);
      posters.set(url, await drawPoster(url).catch(()=>""));
    }
    showPoster(target);
    drawing=false;
    requestAnimationFrame(drawNext);
  }
  document.addEventListener("load", e => {
    const img = e.target;
    if (img.matches?.('.sr-thumb img[data-model]') && img.naturalHeight > img.naturalWidth)
      img.classList.add("sr-portrait");
  }, true);
  document.addEventListener("error", e => {
    const img=e.target;
    if (!img.matches?.(".sr-thumb img")) return;
    if (!img.dataset.model) return img.remove();
    if (posters.has(img.dataset.model)) return showPoster(img);
    img.dataset.pending="";
    drawNext();
  }, true);
  document.addEventListener("scroll",drawNext,{capture:true,passive:true});
  document.addEventListener("close",drawNext,true);
  document.addEventListener("visibilitychange",drawNext);
  window.addEventListener("resize",drawNext);

  function card(a) {
    const i = a.index, parent = a.path.split("/").slice(0,-1).pop();
    const subtitle = [a.episode ? "#"+a.episode.split("-")[0] : "", a.kind === "link" ? a.name : a.kind === "missing" ? "File unavailable" : a.label ? a.name : parent, a.group || (a.size != null ? RP.bytes(a.size) : "")].filter(Boolean).join(" · ");
    return `<article class="sr-asset" data-kind="${a.kind}"><button class="sr-open" data-act="sr-open" data-index="${i}" draggable="true" data-drag-path="${esc(a.absolute)}" data-drag-label="${esc(title(a))}" ${UI.tip(a.path)}
      ${store.picking && eligible(a) ? `aria-pressed="${selected(a)}"` : ""}>${thumbnail(a)}
      <span class="sr-caption"><b title="${esc(title(a))}">${esc(title(a))}</b><span class="ell t-foot">${esc(subtitle)}</span></span></button>
      ${ib("sr-more","Asset options","more",`data-index="${i}"`)}</article>`;
  }
  function detailView(p) {
    const f = formats().find(f => f.id === p.format_id), eps = videos(p);
    const loose = p.key.startsWith("video-"), q = state.query.trim().toLowerCase();
    const all = (store.assets || []).filter(a => (!store.picking || eligible(a)) && (!store.source || a.episode === store.source)
      && (!q || `${a.label || ""} ${a.path}`.toLowerCase().includes(q)));
    const counts = {all:all.length};
    for (const a of all) counts[a.kind] = (counts[a.kind] || 0)+1;

    const compact = a => !a.thumb && store.layout === "grid";
    const blocks = [];
    for (const pinned of store.type === "all" ? [true,false] : [null]) {
      const group = all.filter(a => pinned === null ? a.kind === store.type : (a.pin != null) === pinned);
      if (!group.length) continue;
      const name = pinned ? "Pinned" : (blocks.length ? "More assets" : "");
      const visuals = group.filter(a=>!compact(a)), files = group.filter(compact);
      if (visuals.length) blocks.push({name,rows:visuals,layout:store.layout});
      if (files.length) blocks.push({name:visuals.length?"":name,rows:files,layout:"compact"});
    }
    const rows = store.rows = blocks.flatMap(b=>b.rows);
    let shown=0;
    const list = blocks.map(b => {
      const entries=b.rows.slice(0,store.limit-shown);
      if (!entries.length) return "";
      entries.forEach(a=>{ a.index=shown++; });
      return `${b.name ? `<h3 class="sr-section">${b.name}</h3>` : ""}<div class="sr-files is-${b.layout}">${entries.map(card).join("")}</div>`;
    }).join("");

    const types = Object.entries(kinds).filter(([k])=>counts[k] || k === "all" || store.type === k);
    const filters = types.map(([k,label]) => typeButton(k,label,counts[k] || 0)).join("");
    const layout = layoutSwitch();
    const add = button("sr-add","Add files","plus","","btn btn-primary");
    const exportBar = store.picking ? `<div class="row sr-pick"><span class="grow">${store.selected.size} selected<span class="t-sub"> · Choose videos, images, audio or links</span></span>${button("sr-picking","Cancel")}${button("sr-export","Review HTML","share",store.selected.size ? "" : "disabled","btn btn-primary")}</div>` : "";
    return `<div class="sr-detail">
      <div class="row sr-crumb">${button("series-open",accountName(p.account),"left",`data-account="${esc(p.account)}"`,"link row")}${f ? `${icon("right","ic-s")}<span class="ell">${esc(f.name)}</span>` : ""}</div>
      <div class="sr-tools row"><div class="row sr-title grow"><h1>${esc(p.name)}</h1>${loose ? "" : ib("series-menu","Manage series","more")}</div>
      ${loose ? button("series-new","Create series","plus",`data-video="${esc(p.videos[0])}"`,"btn btn-primary") : store.picking ? "" : `${button("sr-picking","Create presentation","share")}${add}`}</div>
      ${p.description ? `<p class="t-sub sr-description">${esc(p.description)}</p>` : ""}
      ${exportBar}
      <div class="sr-split">
        <aside><div class="row sr-sub"><h2>Videos</h2>${count(eps.length)}<span class="grow"></span>${loose || store.picking ? "" : button("series-edit","Choose","",'aria-label="Choose videos"',"link")}</div>
          <div class="sr-reels">${eps.map(episode).join("") || '<span class="t-sub">No videos yet</span>'}</div>
          ${loose || store.picking ? "" : button("video-new","New video","plus","","btn btn-sm")}</aside>
        <section class="sr-work"><div class="row sr-sub"><h2>Assets</h2><span class="grow"></span>
          ${eps.length > 1 ? UI.select({value:store.source,options:[["","All videos"],...eps.map(v => [folder(v),v.title])],act:"sr-source",label:"Filter by video"}) : ""}
          ${layout}</div>
          <div class="sr-filters">${filters}</div>
          ${!store.assets ? reading("Reading files…") : list || (q || store.type !== "all" || store.source ? empty("No matching files",button("sr-reset","Clear filters")) : empty("No working files yet",loose ? "" : add))}
          ${moreRows(rows)}
        </section></div></div>`;
  }
  RP.views.series = () => {
    if (store.error) return empty(store.error.message,button("series-open","All series","left")+button("reload","Retry","refresh"));
    if (!data.series || !data.content || !data.accounts) return '<div class="sr-loading t-sub">Loading series…</div>';
    if (!state.route.series || gallery()) return indexView();
    let p = current();
    if (state.route.series.startsWith("video-")) {
      const v = RP.item(account()+"/"+state.route.series.slice(6));
      if (v) p = {account:v.account,name:v.title,key:state.route.series,videos:[folder(v)]};
    }
    return p ? detailView(p) : empty("Series unavailable",button("series-open","All series","left"));
  };
  A["sr-filter"] = el => { store.type=el.dataset.type; store.limit=80; RP.repaint(); };
  A["sr-source"] = el => { store.source=el.value; store.type="all"; store.limit=80; RP.repaint(); };
  A["sr-reset"] = () => { state.query=""; state.searchOpen=false; store.source=""; store.type="all"; RP.repaint(); };
  A["sr-layout"] = el => { store.layout=el.dataset.v; RP.remember("series-layout",store.layout); RP.repaint(); };
  A["sr-more-rows"] = () => { store.limit+=100; RP.repaint(); };

  /* Native dialogs keep unsaved inputs and keyboard focus alive across panel refreshes. */
  function dialog(name, html, action, save, danger=false) {
    RP.closeMenu();
    const d = document.createElement("dialog");
    d.className = "sr-dialog"; d.setAttribute("aria-label",name);
    d.innerHTML = `<form><header class="row"><h2 class="t-title grow">${esc(name)}</h2><button class="ibtn" aria-label="Close" type="button" data-dismiss>${icon("x")}</button></header>
      <div class="sr-fields">${html}</div><div class="sr-error" role="alert"></div>
      <footer class="row"><span class="t-sub grow" data-message></span><button type="button" class="btn" data-dismiss>Cancel</button><button type="submit" class="btn ${danger?"btn-danger":"btn-primary"}">${esc(action)}</button></footer></form>`;
    $("#panel").append(d);
    const form = d.querySelector("form"), ok = form.querySelector("[type=submit]");
    d.querySelectorAll("[data-dismiss]").forEach(b=>b.onclick=()=>d.close());
    d.addEventListener("close",()=>d.remove(),{once:true});
    form.onsubmit = async e => {
      e.preventDefault();
      if (ok.disabled) return;
      ok.disabled = true;
      const err = d.querySelector(".sr-error"); err.textContent="";
      try { await save(Object.fromEntries(new FormData(form)),d); d.close(); }
      catch(e) { err.textContent = e.message; }
      finally { ok.disabled=false; }
    };
    d.showModal();
    return d;
  }
  const field = (label,name,value="",required=false) => `<label>${esc(label)}<input name="${name}" value="${esc(value)}" ${required?"required":""} maxlength="${name === "title" ? 250 : 160}" autocomplete="off"></label>`;
  const description = p => `<label>Instructions for the agent<textarea name="description" rows="3" maxlength="4000" placeholder="Style, deliverables, references…">${esc(p?.description)}</textarea></label>`;
  const save = async body => (await RP.post("/api/series",body)).project;
  const manage = async body => {
    const result = await RP.post("/api/manage",body);
    data.details={};
    await Promise.all([RP.loadContent(),RP.loadAccounts()]);
    await load();
    return result;
  };
  const saveSeries = (p, changes) => save(p?.id ? {action:"edit",id:p.id,...changes} : {action:"create",account:account(),format:p?.format || "",name:p?.name,...changes});
  const select = (name,options,value) => `<select name="${name}">${options.map(([id,label]) => `<option value="${esc(id)}" ${id===value?"selected":""}>${esc(label)}</option>`).join("")}</select>`;
  function editSeries(p, formatId, initialVideo) {
    const slug = account(), choices = available(slug), picked = p?.videos || [initialVideo];
    const options = [["","No format"],...formats().map(f=>[f.id,f.name])];
    const d = dialog(p?"Edit series":"New series",
      field("Series name","name",p?.name,true)+`<label>Format${select("format_id",options,p?.format_id || formatId)}</label>`+description(p)+
      `<div class="row"><b class="grow">Videos</b><span data-count class="t-sub"></span></div>
      <input type="search" placeholder="Find a video by title or number" aria-label="Find a video">
      <div class="sr-choices">${choices.map(v=>`<label class="sr-choice"><input type="checkbox" name="video" value="${esc(folder(v))}" ${picked.includes(folder(v))?"checked":""}>${UI.thumb(v.poster)}
        <span>${esc(v.title)}</span><small class="t-sub">#${v.number}</small></label>`).join("") || '<p class="t-sub">You can add videos after creating this series.</p>'}</div>`,
      p ? "Save" : "Create series", async ({name,description,format_id},d) => {
        const chosen = new FormData(d.querySelector("form")).getAll("video");
        const auto = p?.auto || [];
        const hidden = p?.archived_videos || [];
        const excluded = [...new Set([...(p?.excluded || []),...auto])].filter(v=>!chosen.includes(v));
        const row = await saveSeries(p,{name,description,format_id,videos:chosen.filter(v=>!auto.includes(v)).concat(hidden),excluded});
        if (store.format) store.format=format_id;
        await load();
        go(slug, row.format ? "tag-"+row.format : row.id);
      });
    const check = () => d.querySelector("[data-count]").textContent=`${d.querySelectorAll("input:checked").length} selected`;
    d.onchange=check; check();
    d.querySelector("input[type=search]").oninput = e => {
      const q=e.target.value.toLowerCase();
      d.querySelectorAll(".sr-choice").forEach(row=>row.hidden=!(row.textContent+row.querySelector("input").value).toLowerCase().includes(q));
    };
  }
  function editFormat(f) {
    dialog(f?"Edit format":"New format",field("Format name","name",f?.name,true)+description(f),f?"Save":"Create format",async fields=>{
      await save({action:f?"edit-format":"create-format",id:f?.id,account:account(),...fields});
      if (!f) store.format="";
      await load();
    });
  }
  A["format-new"] = () => editFormat(null);
  A["format-edit"] = el => editFormat(formats().find(f=>f.id===el.dataset.id));
  A["series-new"] = el => editSeries(null,el.dataset.id,el.dataset.video);
  A["series-edit"] = () => editSeries(current());
  A["format-menu"] = el => {
    const id = `data-id="${esc(el.dataset.id)}"`;
    RP.openMenu(el,mi("series-new","Add series","plus",id)+mi("format-edit","Edit format","note",id)+mi("sr-delete","Delete format","trash",id));
  };
  A["series-menu"] = el => RP.openMenu(el,mi("series-edit","Edit series & videos","note")+mi("sr-context","Copy for the agent","send")+
    (current().id ? mi("sr-delete","Delete series","trash") : ""));
  A["sr-context"] = () => {
    const p=current(), f=formats().find(f=>f.id===p.format_id);
    RP.closeMenu();
    RP.ask([`Account ${p.account}`,f?.name,f?.description,`Series ${p.name}`,p.description,
      `ralphy series show ${p.account} "${p.key}" --json`, ...videos(p).map(v=>`${v.id}  ${v.title}`),
      ...p.items.map(i=>`${i.label || ""}  ${/^https?:/.test(i.path)?i.path:absolute(i.path)}`)].filter(Boolean).join("\n"));
  };
  A["sr-delete"] = el => {
    const f = el.dataset.id, entry = f ? formats().find(x=>x.id===f) : current();
    dialog(`Delete ${entry.name}?`,f ? "Its series will stay in this account without a format." : "This removes the selection and pinned links. All videos and files stay on disk. A group defined in video notes may still appear.", "Delete",async()=>{
      deleting=!f;
      try { await save({action:f?"delete-format":"delete",id:entry.id}); }
      finally { deleting=false; }
      if (!f) go(entry.account); else await load();
    },true);
  };
  function editAccount(a) {
    dialog(a?"Edit account":"New account",field("Account name","name",a?.name,true)+field("Niche","niche",a?.niche)+field("Schedule","schedule",a?.schedule),a?"Save":"Create account",async fields=>{
      const result = await manage({kind:"account",action:a?"edit":"create",account:a?.slug,...fields});
      if (!a) go(result.account);
    });
  }
  A["account-new"] = () => editAccount(null);
  A["account-edit"] = el => editAccount(RP.account(el.dataset.slug));
  A["sr-archive"] = el => {
    const {slug,id} = el.dataset, video = id ? RP.item(id) : null, item = video || RP.account(slug);
    const action = item.archived ? "restore" : "archive";
    dialog(`${item.archived?"Restore":"Archive"} ${item.title || item.name}?`,
      item.archived ? "Return this item to the panel." : "Hide this item from the library. Files, connections and scheduled posts stay unchanged. Restore it from Accounts.",
      item.archived?"Restore":"Archive",async()=>{
        await manage({kind:video?"video":"account",action,account:video?.account || slug,folder:video?folder(video):undefined});
        if (!video && action==="archive") { state.scope="all"; RP.remember("scope","all"); RP.go({tab:"accounts"}); }
      },!item.archived);
  };
  function editVideo(v) {
    const p=current(), slug = v?.account || account();
    dialog(v?"Edit video":"New video",field("Video title","title",v?.title,true)+
      (!v ? `<p class="t-sub">${esc(accountName(slug))} · ${esc(p?.name || "Without a series")}</p>` : ""),
      v?"Save":"Create video",async fields=>{
        const target = !v && p && !p.id ? await saveSeries(p,{}) : p;
        await manage({kind:"video",action:v?"edit":"create",account:slug,series:target?.id,folder:v?folder(v):undefined,...fields});
      });
  }
  A["video-new"] = () => editVideo(null);
  A["library-video"] = async () => {
    RP.closeMenu();
    if (current()) return editVideo(null);
    if (!accounts().length) return editAccount(null);
    try { data.series=(await RP.get("/api/series")).series; }
    catch(e) { bad(e); return; }
    const choices=accounts().map(a=>[a.slug,a.name]);
    const slug=state.route.account || (choices.some(([key])=>key===state.scope) ? state.scope : account());
    const targets=id=>select("series",[["","Without a series"],...seriesFor(id).filter(p=>p.id).map(p=>[p.id,p.name])],"");
    const d=dialog("New video",field("Video title","title","",true)+
      `<label>Account${select("account",choices,slug)}</label><label>Series<span data-series-choice>${targets(slug)}</span></label>`,
      "Create video",async fields=>{
        const result=await manage({kind:"video",action:"create",...fields});
        const group=seriesFor(fields.account).find(p=>p.id===fields.series);
        go(fields.account,group?.key || "video-"+result.id.split("/")[1]);
      });
    d.querySelector("[name=account]").onchange=e=>d.querySelector("[data-series-choice]").innerHTML=targets(e.target.value);
  };
  A["sr-move-video"] = el => {
    const v=RP.item(el.dataset.id);
    const targets=seriesFor(v.account).filter(p=>p.id && p.id!==current()?.id);
    if (!targets.length) return editSeries(null,"",folder(v));
    dialog("Move to series",`<label>Series${select("destination",targets.map(p=>[p.id,p.name]))}</label>
      <p class="t-sub">${esc(v.title)} will appear in the selected series only. Shared pins stay where they are.</p>`,
      "Move video",async ({destination})=>{
        await save({action:"move-video",id:destination,account:v.account,folder:folder(v)});
        await load();
        go(v.account,targets.find(p=>p.id===destination).key);
      });
  };
  A["video-edit"] = el => editVideo(RP.item(el.dataset.id));
  A["sr-video-menu"] = el => {
    const id = `data-id="${esc(el.dataset.id)}"`, v=RP.item(el.dataset.id);
    RP.openMenu(el,mi("video-edit","Edit title","note",id)+
      (seriesFor(v.account).some(p=>p.id && p.id!==current()?.id) ? mi("sr-move-video","Move to series","stack",id) : "")+
      mi("sr-folder","Browse video files","folder",`data-path="${esc(v.account+"/videos/"+folder(v))}"`)+
      mi("sr-copy","Copy path","copy",`data-path="${esc(v.path)}"`)+mi("sr-archive","Archive video","restore",id));
  };
  UI.srAccounts = () => {
    const archived = [...(data.accounts||[]), ...(data.content||[])].filter(x=>x.archived);
    return `<div class="row sr-tools"><h2 class="t-title grow">Accounts</h2>${archived.length ? button("sr-archived",`Archived (${archived.length})`,"restore") : ""}${button("account-new","New account","plus","","btn btn-primary")}</div>`;
  };
  A["sr-archived"] = () => {
    const items=[...data.accounts,...data.content].filter(x=>x.archived);
    const d=dialog("Archived",items.map((x,i)=>`<button class="cell" type="button" data-restore="${i}"><span class="grow">${esc(x.title || x.name)}</span><span class="link">Restore</span></button>`).join(""),"Done",async()=>{});
    d.querySelectorAll("[data-restore]").forEach(b=>b.onclick=()=>{d.close();A["sr-archive"]({dataset:items[b.dataset.restore]});});
  };
  const rowOf = el => store.rows[Number(el.dataset.index)];
  const canView = a => a.kind!=="folder" && a.kind!=="missing";
  function preview(rows,a) {
    if (a.kind==="missing") return RP.toast("File unavailable. Check its path.","exclaim","is-bad");
    if (a.kind==="folder") return browse(a.path);
    const items=rows.filter(canView);
    RP.previewAsset(items,items.indexOf(a));
  }
  const toggle = a => {
    if (selected(a)) store.selected.delete(a.path); else store.selected.set(a.path,a);
    RP.repaint();
  };
  A["sr-open"] = el => {
    const a=rowOf(el);
    if (store.picking && eligible(a)) return toggle(a);
    preview(store.rows,a);
  };
  A["sr-pick-video"] = el => toggle(render(RP.item(el.dataset.id)));
  A["sr-picking"] = () => { store.picking=!store.picking; store.selected.clear(); store.type="all"; store.source=""; RP.repaint(); };
  A["sr-copy"] = el => { RP.closeMenu(); RP.copy(el.dataset.path,"Copied"); };
  A["sr-folder"] = el => browse(el.dataset.path);
  A["sr-add"] = () => browse("");
  A["sr-more"] = el => {
    const a=rowOf(el), i=`data-index="${a.index}"`, pinned = a.pin!=null;
    const visiblePins = store.rows.filter(row=>row.pin!=null && (store.layout==="list" || !!a.thumb===!!row.thumb));
    const pos = visiblePins.indexOf(a);
    const pins = current() ? (pinned ? mi("sr-label","Rename label","note",i)+
      (pos>0 ? mi("sr-pin","Move up","up",i+' data-move="'+(visiblePins[pos-1].pin-a.pin)+'"') : "")+
      (pos+1<visiblePins.length ? mi("sr-pin","Move down","down",i+' data-move="'+(visiblePins[pos+1].pin-a.pin)+'"') : "")+mi("sr-pin","Unpin","x",i)
      : mi("sr-pin","Pin to series","bookmark",i)) : "";
    const source = gallery() ? a.series.map(key => seriesFor(account()).find(p=>p.key===key)).filter(Boolean)
      .map(p=>mi("series-open","Open "+p.name,"stack",to(p))).join("") : "";
    RP.openMenu(el, source + pins + mi("sr-copy",a.kind==="link"?"Copy link":"Copy path","copy",`data-path="${esc(a.absolute)}"`) +
      (a.kind==="link" || a.kind==="missing" ? "" : mi("sr-reveal","Show in folder","folder",i)),{align:"right"});
  };
  const pin = async items => {
    const p=current();
    if (p.id) await save({action:"add",id:p.id,items}); else await saveSeries(p,{items});
    store.type="all"; store.source=""; state.query=""; state.searchOpen=false;
    await load();
  };
  A["sr-reveal"] = el => {
    RP.closeMenu(); RP.post("/api/assets/reveal",{path:rowOf(el).path}).catch(bad);
  };
  A["sr-pin"] = async el => {
    RP.closeMenu();
    const a=rowOf(el), move=Number(el.dataset.move);
    try {
      if (a.pin==null) return await pin([{path:a.path}]);
      await save({action:move?"move":"remove",id:current().id,path:a.path,index:a.pin+move});
      await load();
    } catch(e) { bad(e); }
  };
  A["sr-label"] = el => {
    const a=rowOf(el);
    dialog("Edit display",field("Display name","label",title(a))+
      `<label>Preview image<input name="cover" value="${esc(a.cover)}" placeholder="Automatic or paste a local image path"></label>
      <p class="t-sub">Only the series changes. Original files stay in place.</p>`,"Save",async ({label,cover})=>{
      await save({action:"label",id:current().id,path:a.path,label,cover}); await load();
    });
  };

  function browse(initial) {
    const picked = new Set(), p=current();
    const d = dialog(p?"Add files & links":"Video files",`
      ${p?'<label>Paste file paths or website links<textarea name="paths" rows="2" placeholder="One per line, or choose files below"></textarea></label>':""}
      <div class="row"><button type="button" class="ibtn" data-up aria-label="Parent folder">${icon("up")}</button><span class="ell grow t-sub" data-dir></span></div>
      <input type="search" placeholder="Search in folder" aria-label="Search in folder"><div class="sr-choices sr-browser"></div>`,
      p?"Add to series":"Done",async fields=>{
        if (!p) return;
        const paths = [...picked,...fields.paths.split(/\r?\n/).map(x=>x.trim()).filter(Boolean)];
        if (!paths.length) throw new Error("Choose files or folders, or paste a link.");
        await pin(paths.map(path=>({path})));
      });
    let dir, rows=[];
    const box=d.querySelector(".sr-browser"), filter=d.querySelector("[type=search]"), up=d.querySelector("[data-up]");
    const count=()=>d.querySelector("[data-message]").textContent=p?`${picked.size} selected`:"";
    const draw=()=>{
      const q=filter.value.toLowerCase();
      box.innerHTML=rows.map((a,i)=>a.name.toLowerCase().includes(q)?`<div class="sr-choice">
        ${p?`<input type="checkbox" aria-label="Select ${esc(a.name)}" data-index="${i}" ${picked.has(a.path)?"checked":""}>`:""}
        <button type="button" class="row grow" data-browse="${i}">${UI.thumb(a.thumb,"",glyphs[a.kind] || "note")}<span class="ell grow">${esc(a.name)}</span>${a.kind==="folder"?icon("right","ic-s"):`<small class="t-foot">${RP.bytes(a.size)}</small>`}</button></div>`:"").join("") || '<p class="t-sub">No matching files</p>';
    };
    async function read(path) {
      dir=path; up.disabled=!path; filter.value=""; rows=[];
      d.querySelector("[data-dir]").textContent=dir || data.home;
      box.textContent="Reading folder…";
      try {
        const response=await RP.get("/api/assets?folder="+encodeURIComponent(path));
        if (dir!==path) return;
        rows=response.assets.map(asset); draw(); box.scrollTop=0;
      } catch(e) { box.textContent=e.message; }
    }
    up.onclick=()=>read(dir.split("/").slice(0,-1).join("/"));
    box.onchange=e=>{ const path=rows[e.target.dataset.index].path; if(e.target.checked) picked.add(path); else picked.delete(path); count(); };
    box.onclick=e=>{
      const b=e.target.closest("[data-browse]"); if (!b) return;
      const a=rows[b.dataset.browse];
      if (a.kind==="folder") read(a.path); else preview(rows,a);
    };
    filter.oninput=draw; count(); read(initial);
  }
  A["sr-export"] = () => {
    const items=[...store.selected.values()].map(a=>({...a,name:title(a)}));
    const d=dialog("Client presentation",field("Presentation title","title",current().name,true)+`
      <p class="t-sub">The HTML file includes the selected media and their original metadata. Links need internet access. Nothing is published.</p>
      <div class="sr-slides"></div>`, "Download HTML",async ({title},d)=>{
        if (!items.length) throw new Error("Select at least one item.");
        const blob=await RP.makePresentation(title,items,(done,total)=>d.querySelector("[data-message]").textContent=`Preparing ${done} of ${total}`);
        const a=document.createElement("a");
        a.href=URL.createObjectURL(blob); a.download=title.replace(/[\\/:?*"<>|]/g,"-")+".html";
        a.click(); setTimeout(()=>URL.revokeObjectURL(a.href),60000);
        RP.toast("Presentation downloaded"); A["sr-picking"]();
      });
    const box=d.querySelector(".sr-slides");
    const draw=()=>{
      box.innerHTML=items.map((a,i)=>`<div class="sr-choice">${UI.thumb(a.thumb,"",glyphs[a.kind])}<input type="text" data-name="${i}" aria-label="Slide ${i+1} title" class="grow" value="${esc(a.name)}">
        <button type="button" class="ibtn" aria-label="Move up" data-up="${i}" ${i?"":"disabled"}>${icon("up")}</button>
        <button type="button" class="ibtn" aria-label="Remove slide" data-remove="${i}">${icon("x")}</button></div>`).join("");
      d.querySelector("[data-message]").textContent=RP.plural(items.length,"slide");
    };
    box.oninput=e=>items[e.target.dataset.name].name=e.target.value;
    box.onclick=e=>{
      const b=e.target.closest("button"); if(!b)return;
      if (b.dataset.up) { const i=+b.dataset.up; items.splice(i-1,0,...items.splice(i,1)); }
      else items.splice(+b.dataset.remove,1);
      draw();
    };
    draw();
  };
})();
