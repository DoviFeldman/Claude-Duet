/* GPS Maps - Google-free map + routing web app.
 * MapLibre GL JS + OpenStreetMap vector tiles (OpenFreeMap or self-hosted PMTiles),
 * Photon/Nominatim search, routing in the browser on a prebuilt Chicago road graph
 * (router-worker.js) or on a self-hosted GraphHopper, offline caching via service worker.
 * Written as plain ES2017 so it also runs in old Android WebViews (see boot.js).
 * Inside the Android app, location and offline PMTiles come from the native side
 * through window.AndroidBridge (see android/app/src/main/java/.../WebBridge.kt).
 */
(function () {
  "use strict";

  const $ = (id) => document.getElementById(id);
  const Native = window.AndroidBridge || null;
  const SETTINGS_KEY = "gpsmaps.settings";

  // ---------- configuration ----------
  function loadConfig() {
    const base = Object.assign({}, window.GPSMAPS_CONFIG || {});
    let stored = {};
    try { stored = JSON.parse(localStorage.getItem(SETTINGS_KEY) || "{}"); } catch (e) { /* ignore */ }
    let nativeCfg = {};
    if (Native && Native.getConfig) {
      try { nativeCfg = JSON.parse(Native.getConfig()); } catch (e) { console.warn("bad native config", e); }
    }
    // Native settings win inside the app; the web Settings dialog wins in the browser.
    const cfg = Object.assign(base, stored, nativeCfg);
    // Drop empty strings so defaults stay in effect.
    Object.keys(cfg).forEach((k) => { if (cfg[k] === "") cfg[k] = base[k]; });
    return cfg;
  }
  let CFG = loadConfig();
  // Remember the persisted view if we have one.
  try {
    const v = JSON.parse(localStorage.getItem("gpsmaps.view") || "null");
    if (v && Array.isArray(v.center)) { CFG.center = v.center; CFG.zoom = v.zoom; }
  } catch (e) { /* ignore */ }

  const imperial = () => CFG.units === "imperial" || (CFG.units !== "metric" && /^en-(US|LR|MM)/.test(navigator.language || ""));

  function absUrl(u) { return new URL(u, location.href).href; }
  function routerBase() { return CFG.routerUrl ? absUrl(String(CFG.routerUrl).replace(/\/+$/, "") + "/") : ""; }
  const LEGACY = !!window.GPSMAPS_LEGACY;

  // ---------- UI helpers ----------
  let toastTimer = null;
  function toast(msg, ms) {
    const t = $("toast");
    t.textContent = msg;
    t.classList.remove("hidden");
    clearTimeout(toastTimer);
    if (ms !== 0) toastTimer = setTimeout(() => t.classList.add("hidden"), ms || 3500);
  }
  function fmtDist(m) {
    if (imperial()) {
      const mi = m / 1609.344;
      return mi < 0.19 ? Math.round(m * 3.28084 / 10) * 10 + " ft" : (mi < 10 ? mi.toFixed(1) : Math.round(mi)) + " mi";
    }
    return m < 1000 ? Math.round(m) + " m" : (m < 10000 ? (m / 1000).toFixed(1) : Math.round(m / 1000)) + " km";
  }
  function fmtTime(ms) {
    const min = Math.round(ms / 60000);
    if (min < 60) return Math.max(min, 1) + " min";
    return Math.floor(min / 60) + " h " + (min % 60) + " min";
  }
  function esc(s) { return String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c])); }

  // ---------- map styles ----------
  let protocol = null;
  if (!LEGACY && window.pmtiles) {
    protocol = new pmtiles.Protocol();
    maplibregl.addProtocol("pmtiles", protocol.tile);
  }

  // Google-Maps-like style for MapLibre 1.x (old WebViews), on OpenFreeMap's
  // OpenMapTiles-schema vector tiles and fonts.
  function legacyStyle() {
    const F = ["Noto Sans Regular"];
    const road = (id, filter, color, w, minzoom) => ({
      id, type: "line", source: "omt", "source-layer": "transportation", minzoom: minzoom || 0, filter,
      layout: { "line-join": "round", "line-cap": "round" },
      paint: { "line-color": color, "line-width": ["interpolate", ["exponential", 1.5], ["zoom"], 8, w[0], 13, w[1], 18, w[2]] }
    });
    return {
      version: 8,
      glyphs: "https://tiles.openfreemap.org/fonts/{fontstack}/{range}.pbf",
      sources: { omt: { type: "vector", url: CFG.onlineTiles,
        attribution: '<a href="https://openfreemap.org">OpenFreeMap</a> &copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>' } },
      layers: [
        { id: "bg", type: "background", paint: { "background-color": "#f5f3ef" } },
        { id: "park", type: "fill", source: "omt", "source-layer": "park", paint: { "fill-color": "#c6e8c4" } },
        { id: "landcover", type: "fill", source: "omt", "source-layer": "landcover",
          filter: ["in", "class", "grass", "wood", "farmland"], paint: { "fill-color": "#d4ecd0", "fill-opacity": 0.7 } },
        { id: "landuse", type: "fill", source: "omt", "source-layer": "landuse",
          filter: ["in", "class", "hospital", "school", "university", "cemetery"], paint: { "fill-color": "#ebe7e0" } },
        { id: "water", type: "fill", source: "omt", "source-layer": "water", paint: { "fill-color": "#9cc0f9" } },
        { id: "waterway", type: "line", source: "omt", "source-layer": "waterway", paint: { "line-color": "#9cc0f9", "line-width": 1.5 } },
        { id: "building", type: "fill", source: "omt", "source-layer": "building", minzoom: 14,
          paint: { "fill-color": "#e8e5e0", "fill-outline-color": "#dcd8d2" } },
        road("road-minor-case", ["in", "class", "minor", "service", "tertiary"], "#dadce0", [0.5, 2.5, 18], 12),
        road("road-minor", ["in", "class", "minor", "service", "tertiary"], "#ffffff", [0.3, 1.8, 15], 12),
        road("road-path", ["in", "class", "path", "track"], "#c9c4bb", [0.2, 0.6, 2], 14),
        road("road-major-case", ["in", "class", "primary", "secondary", "trunk"], "#e3b55b", [0.8, 4, 24]),
        road("road-major", ["in", "class", "primary", "secondary", "trunk"], "#fde293", [0.5, 3, 20]),
        road("road-motorway-case", ["==", "class", "motorway"], "#e09d3a", [1.2, 4.5, 26]),
        road("road-motorway", ["==", "class", "motorway"], "#f6c26b", [0.8, 3.5, 22]),
        road("rail", ["==", "class", "rail"], "#bdbdbd", [0.3, 1, 2], 12),
        { id: "road-label", type: "symbol", source: "omt", "source-layer": "transportation_name", minzoom: 13,
          layout: { "symbol-placement": "line", "text-field": "{name}", "text-font": F, "text-size": 11 },
          paint: { "text-color": "#5f6368", "text-halo-color": "#ffffff", "text-halo-width": 1.5 } },
        { id: "water-label", type: "symbol", source: "omt", "source-layer": "water_name",
          layout: { "text-field": "{name}", "text-font": F, "text-size": 13 },
          paint: { "text-color": "#3367d6", "text-halo-color": "#ffffff", "text-halo-width": 1 } },
        { id: "poi-label", type: "symbol", source: "omt", "source-layer": "poi", minzoom: 15,
          filter: ["<=", "rank", 20],
          layout: { "text-field": "{name}", "text-font": F, "text-size": 11, "text-max-width": 8 },
          paint: { "text-color": "#6b6b6b", "text-halo-color": "#ffffff", "text-halo-width": 1 } },
        { id: "place-label", type: "symbol", source: "omt", "source-layer": "place",
          filter: ["in", "class", "city", "town", "suburb", "neighbourhood", "village"],
          layout: { "text-field": "{name}", "text-font": F, "text-max-width": 8,
            "text-size": ["match", ["get", "class"], "city", 16, "town", 14, "suburb", 13, 12] },
          paint: { "text-color": "#3c4043", "text-halo-color": "#ffffff", "text-halo-width": 1.5 } }
      ]
    };
  }

  // pmtiles Source that reads byte ranges from the offline file via the native bridge.
  class NativeSource {
    getKey() { return "native-offline"; }
    async getBytes(offset, length) {
      const b64 = Native.readRange(offset, length);
      if (b64 == null) throw new Error("native readRange failed");
      const bin = atob(b64);
      const out = new Uint8Array(bin.length);
      for (let i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
      return { data: out.buffer };
    }
  }

  function pmtilesStyle(sourceUrl) {
    return {
      version: 8,
      // (concatenate: new URL() would percent-encode the {tokens})
      glyphs: absUrl("assets/fonts/") + "{fontstack}/{range}.pbf",
      sprite: absUrl("assets/sprites/light"),
      sources: {
        protomaps: {
          type: "vector",
          url: sourceUrl,
          attribution: '<a href="https://protomaps.com">Protomaps</a> &copy; <a href="https://openstreetmap.org/copyright">OpenStreetMap</a>'
        }
      },
      layers: basemaps.layers("protomaps", basemaps.namedFlavor("light"), { lang: "en" })
    };
  }

  function withTimeout(p, ms) {
    return Promise.race([p, new Promise((_, rej) => setTimeout(() => rej(new Error("timeout")), ms))]);
  }

  let mapMode = "online"; // native | pmtiles | online
  async function chooseStyle() {
    const want = CFG.mapSource || "auto";
    if (LEGACY) { mapMode = "online (legacy engine)"; return legacyStyle(); }
    if (Native && Native.hasOfflineMap && Native.hasOfflineMap() && want !== "online") {
      try {
        const p = new pmtiles.PMTiles(new NativeSource());
        await p.getHeader();
        protocol.add(p);
        mapMode = "native";
        return pmtilesStyle("pmtiles://native-offline");
      } catch (e) { console.warn("offline map unreadable", e); }
    }
    if (want !== "online" && CFG.pmtilesUrl) {
      const url = absUrl(CFG.pmtilesUrl);
      try {
        const p = new pmtiles.PMTiles(url);
        await withTimeout(p.getHeader(), 5000);
        protocol.add(p);
        mapMode = "pmtiles";
        return pmtilesStyle("pmtiles://" + url);
      } catch (e) { console.info("server PMTiles not available, using online tiles", e.message); }
    }
    mapMode = "online";
    return CFG.onlineStyle;
  }

  // ---------- map ----------
  let map;
  let myLoc = null;       // {lat, lon, acc, ...}
  let follow = false;
  let firstFix = true;
  let placeMarker = null;
  let selected = null;    // {name, sub, lon, lat}
  let routeFrom = null;   // null = my location
  let routeTo = null;

  async function init() {
    const style = await chooseStyle();
    map = new maplibregl.Map({
      container: "map",
      style,
      center: CFG.center,
      zoom: CFG.zoom,
      attributionControl: false,
      hash: false,
      maxPitch: 60,
      // keep the last frame in the canvas: avoids blank map areas with software GL
      // (old WebViews, emulators, headless browsers) when the page is re-composited
      preserveDrawingBuffer: true,
      canvasContextAttributes: { preserveDrawingBuffer: true, antialias: false }
    });
    window.__map = map; // for debugging / tests
    if (CFG.canvasMirror || /[?&]mirror=1/.test(location.search)) setupCanvasMirror();
    map.addControl(new maplibregl.AttributionControl({ compact: true }), "bottom-left");
    map.addControl(new maplibregl.ScaleControl({ unit: imperial() ? "imperial" : "metric" }), "bottom-left");

    map.on("load", () => {
      addOverlayLayers();
      if (myLoc) updateLocationLayer();
      console.log("GPSMAPS map loaded (" + mapMode + ", MapLibre " + (maplibregl.getVersion ? maplibregl.getVersion() : maplibregl.version) + ")");
      document.body.classList.add("map-ready");
      applyHashRoute();
    });
    let mapErrors = 0;
    map.on("error", (e) => {
      // Missing glyph ranges / offline tiles produce errors; don't spam the user.
      if (mapErrors++ < 5) console.warn("GPSMAPS map error: " + (e && e.error && e.error.message));
    });
    let lastRenderLog = 0;
    map.on("idle", () => {
      if (Date.now() - lastRenderLog < 4000) return;
      lastRenderLog = Date.now();
      setTimeout(logRenderState, 500);
    });
    map.on("dragstart", () => setFollow(false));
    map.on("moveend", () => {
      localStorage.setItem("gpsmaps.view", JSON.stringify({ center: map.getCenter().toArray(), zoom: map.getZoom() }));
    });
    map.on("contextmenu", (e) => dropPin(e.lngLat));
    setupLongPress();
    updateDrawerStatus();
  }

  // Android emulator workaround: its GPU emulation draws WebGL fine, but the stock
  // WebView 66 never puts GPU-backed canvases (WebGL or 2D) on screen. Copy finished
  // frames into an <img> above the map (images are composited normally). Only enabled by
  // the Android app on emulators (WebBridge.getConfig), or with ?mirror=1.
  function setupCanvasMirror() {
    const gl = map.getCanvas();
    const img = document.createElement("img");
    img.className = "map-mirror";
    img.alt = "";
    img.style.cssText = "position:absolute;left:0;top:0;width:100%;height:100%;pointer-events:none;";
    gl.parentNode.insertBefore(img, gl.nextSibling);
    let busy = false, again = false, lastUrl = null, frames = 0;
    function copy() {
      if (busy) { again = true; return; }
      busy = true;
      gl.toBlob((blob) => {
        if (blob) {
          const url = URL.createObjectURL(blob);
          img.onload = () => { if (lastUrl) URL.revokeObjectURL(lastUrl); lastUrl = url; };
          img.src = url;
          if (++frames === 1) console.log("GPSMAPS canvas mirror: first frame " + blob.size + " bytes");
        }
        setTimeout(() => { busy = false; if (again) { again = false; copy(); } }, 250);
      }, "image/jpeg", 0.85);
    }
    map.on("render", copy);
    map.on("idle", copy);
    console.log("GPSMAPS canvas mirror on");
  }

  // Diagnostics for CI: are tiles loaded, and does the canvas actually contain a map?
  function logRenderState() {
    const src = Object.keys(map.getStyle().sources).filter((k) => map.getSource(k).type === "vector")[0];
    let n = -1, painted = -1;
    try { n = src ? map.querySourceFeatures(src, { sourceLayer: "transportation" }).length : -1; } catch (err) { /* ignore */ }
    try {
      const c = document.createElement("canvas"); c.width = 48; c.height = 48;
      const ctx = c.getContext("2d");
      ctx.drawImage(map.getCanvas(), 0, 0, 48, 48);
      const d = ctx.getImageData(0, 0, 48, 48).data;
      const seen = {};
      for (let i = 0; i < d.length; i += 4) seen[(d[i] >> 4) + "," + (d[i + 1] >> 4) + "," + (d[i + 2] >> 4)] = 1;
      painted = Object.keys(seen).length;
    } catch (err) { /* ignore */ }
    console.log("GPSMAPS render: source=" + src + " road features=" + n + " canvas colours=" + painted +
      " canvas=" + map.getCanvas().width + "x" + map.getCanvas().height + " zoom=" + map.getZoom().toFixed(1));
  }

  function setupLongPress() {
    let timer = null, start = null;
    const el = map.getCanvasContainer();
    el.addEventListener("touchstart", (e) => {
      if (e.touches.length !== 1) { clearTimeout(timer); return; }
      const t = e.touches[0];
      start = [t.clientX, t.clientY];
      timer = setTimeout(() => {
        const r = el.getBoundingClientRect();
        dropPin(map.unproject([start[0] - r.left, start[1] - r.top]));
      }, 650);
    }, { passive: true });
    el.addEventListener("touchmove", (e) => {
      const t = e.touches[0];
      if (start && Math.hypot(t.clientX - start[0], t.clientY - start[1]) > 10) clearTimeout(timer);
    }, { passive: true });
    el.addEventListener("touchend", () => clearTimeout(timer), { passive: true });
  }

  function emptyFC() { return { type: "FeatureCollection", features: [] }; }

  function addOverlayLayers() {
    map.addSource("route", { type: "geojson", data: emptyFC() });
    map.addLayer({ id: "route-casing", type: "line", source: "route",
      layout: { "line-join": "round", "line-cap": "round" },
      paint: { "line-color": "#1557b0", "line-width": ["interpolate", ["linear"], ["zoom"], 5, 5, 16, 12] } });
    map.addLayer({ id: "route-line", type: "line", source: "route",
      layout: { "line-join": "round", "line-cap": "round" },
      paint: { "line-color": "#4285f4", "line-width": ["interpolate", ["linear"], ["zoom"], 5, 3, 16, 8] } });

    map.addSource("route-ends", { type: "geojson", data: emptyFC() });
    map.addLayer({ id: "route-start", type: "circle", source: "route-ends",
      paint: { "circle-radius": 6, "circle-color": "#ffffff", "circle-stroke-color": "#202124", "circle-stroke-width": 2.5 } });

    map.addSource("me-acc", { type: "geojson", data: emptyFC() });
    map.addLayer({ id: "me-acc", type: "fill", source: "me-acc",
      paint: { "fill-color": "#4285f4", "fill-opacity": 0.15, "fill-outline-color": "#4285f4" } });
    map.addSource("me", { type: "geojson", data: emptyFC() });
    map.addLayer({ id: "me-halo", type: "circle", source: "me",
      paint: { "circle-radius": 11, "circle-color": "#ffffff", "circle-blur": 0.1,
        "circle-stroke-color": "rgba(0,0,0,0.15)", "circle-stroke-width": 1 } });
    map.addLayer({ id: "me-dot", type: "circle", source: "me",
      paint: { "circle-radius": 8, "circle-color": "#1a73e8" } });
  }

  // ---------- location (browser geolocation OR native GPS bridge) ----------
  function circlePolygon(lon, lat, radiusM, n) {
    n = n || 48;
    const coords = [];
    const dLat = radiusM / 111320;
    const dLon = radiusM / (111320 * Math.cos(lat * Math.PI / 180));
    for (let i = 0; i <= n; i++) {
      const a = (i / n) * 2 * Math.PI;
      coords.push([lon + dLon * Math.cos(a), lat + dLat * Math.sin(a)]);
    }
    return { type: "Feature", geometry: { type: "Polygon", coordinates: [coords] }, properties: {} };
  }

  function updateLocationLayer() {
    if (!map || !myLoc || !map.getSource("me")) return;
    map.getSource("me").setData({ type: "Feature", geometry: { type: "Point", coordinates: [myLoc.lon, myLoc.lat] }, properties: {} });
    map.getSource("me-acc").setData(myLoc.acc ? circlePolygon(myLoc.lon, myLoc.lat, myLoc.acc) : emptyFC());
  }

  let loggedLoc = null;
  function onLocation(loc) {
    myLoc = loc;
    if (!loggedLoc || Math.abs(loggedLoc.lat - loc.lat) + Math.abs(loggedLoc.lon - loc.lon) > 0.001) {
      loggedLoc = loc;
      console.log("GPSMAPS location " + loc.lat.toFixed(5) + "," + loc.lon.toFixed(5) + " ±" + Math.round(loc.acc || 0) + "m (" + loc.source + ")");
    }
    updateLocationLayer();
    if (!map) return;
    if (firstFix) {
      firstFix = false;
      setFollow(true);
      map.jumpTo({ center: [loc.lon, loc.lat], zoom: Math.max(map.getZoom(), 15) });
    } else if (follow) {
      map.easeTo({ center: [loc.lon, loc.lat], duration: 500 });
    }
    updateDrawerStatus();
  }

  function setFollow(on) {
    follow = on;
    $("locateBtn").classList.toggle("active", on);
  }

  // Called by the native Android app (MainActivity.kt) for every GPS fix.
  window.gpsMaps = {
    setLocation: function (lat, lon, acc, bearing, speed, sats) {
      onLocation({ lat, lon, acc, bearing, speed, sats, ts: Date.now(), source: "native-gps" });
    },
    getState: function () { return { myLoc, mapMode, cfg: CFG }; },
    reload: function () { location.reload(); }
  };

  function startBrowserGeolocation() {
    if (Native) return; // the native app pushes GPS fixes itself
    if (!("geolocation" in navigator)) return;
    navigator.geolocation.watchPosition(
      (p) => onLocation({ lat: p.coords.latitude, lon: p.coords.longitude, acc: p.coords.accuracy,
        bearing: p.coords.heading, speed: p.coords.speed, ts: p.timestamp, source: "browser" }),
      (err) => { if (err.code === 1) toast("Location permission denied"); else console.warn("geolocation", err.message); },
      { enableHighAccuracy: true, maximumAge: 5000, timeout: 120000 }
    );
  }

  // ---------- search ----------
  // Bias point: the map centre when zoomed into the Chicago area, else Chicago itself.
  function biasPoint() {
    const b = CFG.biasCenter || [-87.6298, 41.8781];
    if (!map) return { lon: b[0], lat: b[1] };
    const c = map.getCenter();
    const near = Math.abs(c.lng - b[0]) < 1.5 && Math.abs(c.lat - b[1]) < 1.5 && map.getZoom() > 8;
    return near ? { lon: c.lng, lat: c.lat } : { lon: b[0], lat: b[1] };
  }

  function searchUrl(q, type, baseUrl) {
    const p = biasPoint();
    const base = String(baseUrl).replace(/\/+$/, "");
    if (type === "nominatim") {
      const u = /\/search$/.test(base) ? base : base + "/search";
      // viewbox biases (bounded=0) results to ~70 km around the bias point
      const vb = [p.lon - 0.8, p.lat + 0.6, p.lon + 0.8, p.lat - 0.6].map((x) => x.toFixed(3)).join(",");
      return u + "?format=jsonv2&addressdetails=1&limit=8&viewbox=" + vb + "&bounded=0&q=" + encodeURIComponent(q);
    }
    return base + "?limit=8&lang=en&lat=" + p.lat.toFixed(4) + "&lon=" + p.lon.toFixed(4) +
      "&location_bias_scale=0.3&q=" + encodeURIComponent(q);
  }

  async function geocode(q) {
    const tries = [[CFG.searchType || "photon", CFG.searchUrl]];
    if (CFG.fallbackSearchUrl && CFG.fallbackSearchUrl !== CFG.searchUrl) tries.push(["nominatim", CFG.fallbackSearchUrl]);
    let lastErr = null;
    for (let i = 0; i < tries.length; i++) {
      try {
        const r = await withTimeout(fetch(searchUrl(q, tries[i][0], tries[i][1]), { headers: { Accept: "application/json" } }), 8000);
        if (!r.ok) throw new Error("HTTP " + r.status);
        return parseResults(await r.json(), tries[i][0]);
      } catch (e) { lastErr = e; console.warn("search via " + tries[i][1] + " failed: " + e.message); }
    }
    throw lastErr;
  }

  function parseResults(json, type) {
    if (type === "nominatim") {
      return (json || []).map((r) => {
        const parts = String(r.display_name || "").split(",");
        return { name: r.name || parts[0], sub: parts.slice(1).join(",").trim(), lon: +r.lon, lat: +r.lat };
      });
    }
    return ((json && json.features) || []).map((f) => {
      const p = f.properties || {};
      const street = [p.housenumber, p.street].filter(Boolean).join(" ");
      const name = p.name || street || p.city || "Unnamed";
      const sub = [p.name ? street : "", p.city && p.city !== name ? p.city : "", p.state, p.country].filter(Boolean).join(", ");
      return { name, sub, lon: f.geometry.coordinates[0], lat: f.geometry.coordinates[1] };
    });
  }

  function parseCoords(q) {
    const m = q.trim().match(/^(-?\d{1,2}(?:\.\d+)?)\s*[, ]\s*(-?\d{1,3}(?:\.\d+)?)$/);
    if (!m) return null;
    const lat = +m[1], lon = +m[2];
    if (Math.abs(lat) > 90 || Math.abs(lon) > 180) return null;
    return [{ name: lat.toFixed(5) + ", " + lon.toFixed(5), sub: "Coordinates", lat, lon }];
  }

  function attachSearch(input, list, onPick, extraItems) {
    let timer = null, seq = 0;
    function render(items) {
      list.innerHTML = "";
      const all = (extraItems ? extraItems() : []).concat(items);
      if (!all.length) { list.innerHTML = '<li class="r-empty">No results</li>'; }
      all.forEach((it) => {
        const li = document.createElement("li");
        li.innerHTML = '<span class="r-name">' + esc(it.name) + "</span>" + (it.sub ? '<span class="r-sub">' + esc(it.sub) + "</span>" : "");
        li.addEventListener("click", () => { list.classList.add("hidden"); input.blur(); onPick(it); });
        list.appendChild(li);
      });
      list.classList.remove("hidden");
    }
    input.addEventListener("input", () => {
      clearTimeout(timer);
      const q = input.value.trim();
      if (q.length < 2) { list.classList.add("hidden"); return; }
      const coords = parseCoords(q);
      if (coords) { render(coords); return; }
      timer = setTimeout(async () => {
        const my = ++seq;
        try {
          const items = await geocode(q);
          if (my === seq) render(items);
        } catch (e) {
          if (my === seq) { list.innerHTML = '<li class="r-empty">Search unavailable (' + esc(e.message) + ")</li>"; list.classList.remove("hidden"); }
        }
      }, 350);
    });
    input.addEventListener("keydown", (e) => { if (e.key === "Escape") list.classList.add("hidden"); });
    if (extraItems) input.addEventListener("focus", () => render([]));
  }

  // ---------- place / pin ----------
  function pinElement() {
    const d = document.createElement("div");
    d.innerHTML = '<svg class="pin" viewBox="0 0 27 43"><path fill="#ea4335" stroke="#a52714" d="M13.5 1C6.6 1 1 6.6 1 13.5 1 23 13.5 42 13.5 42S26 23 26 13.5C26 6.6 20.4 1 13.5 1z"/><circle cx="13.5" cy="13.5" r="5" fill="#a52714"/></svg>';
    return d.firstChild;
  }
  function setPlaceMarker(lon, lat) {
    if (!placeMarker) placeMarker = new maplibregl.Marker({ element: pinElement(), anchor: "bottom" });
    placeMarker.setLngLat([lon, lat]).addTo(map);
  }

  function showPlace(p) {
    selected = p;
    setPlaceMarker(p.lon, p.lat);
    map.flyTo({ center: [p.lon, p.lat], zoom: Math.max(map.getZoom(), 15) });
    setFollow(false);
    openSheet(
      "<h2>" + esc(p.name) + "</h2>" +
      '<div class="sub">' + esc(p.sub || (p.lat.toFixed(5) + ", " + p.lon.toFixed(5))) + "</div>" +
      '<div class="actions"><button class="btn primary" id="sheetDir">Directions</button>' +
      '<button class="btn" id="sheetCopy">' + p.lat.toFixed(5) + ", " + p.lon.toFixed(5) + "</button></div>"
    );
    $("sheetDir").onclick = () => openDirections(p);
    $("sheetCopy").onclick = () => {
      const txt = p.lat.toFixed(6) + ", " + p.lon.toFixed(6);
      if (navigator.clipboard) navigator.clipboard.writeText(txt).then(() => toast("Copied " + txt), () => toast(txt));
      else toast(txt);
    };
  }

  function dropPin(lngLat) {
    showPlace({ name: "Dropped pin", sub: lngLat.lat.toFixed(5) + ", " + lngLat.lng.toFixed(5), lon: lngLat.lng, lat: lngLat.lat });
  }

  function openSheet(html) {
    $("sheetBody").innerHTML = html;
    $("sheet").classList.remove("hidden");
    document.body.classList.add("sheet-open");
    requestAnimationFrame(() => document.body.style.setProperty("--sheet-h", Math.min($("sheet").offsetHeight, window.innerHeight * 0.5) + "px"));
  }
  function closeSheet() {
    $("sheet").classList.add("hidden");
    document.body.classList.remove("sheet-open");
  }

  // ---------- built-in router: prebuilt road graph + A* in a Web Worker ----------
  const Router = (function () {
    let worker = null, ready = null, seq = 0, status = "not loaded yet";
    const pending = {};
    function text(u) {
      return fetch(u).then((r) => { if (!r.ok) throw new Error(u + ": HTTP " + r.status); return r.text(); });
    }
    function scriptTag(src) {
      return new Promise((res, rej) => {
        const el = document.createElement("script");
        el.src = src; el.onload = res; el.onerror = () => rej(new Error("cannot load " + src));
        document.head.appendChild(el);
      });
    }
    // The worker is created from a Blob of (fflate + router-worker.js), which works the
    // same on GitHub Pages, a local server and inside the Android app's asset loader.
    async function startWorker() {
      const parts = await Promise.all([text("vendor/fflate.min.js"), text("router-worker.js")]);
      const url = URL.createObjectURL(new Blob([parts[0], "\n", parts[1]], { type: "application/javascript" }));
      const w = new Worker(url);
      w.onmessage = (ev) => {
        const m = ev.data || {};
        const key = m.type === "loaded" ? "load" : m.id;
        const p = pending[key];
        if (!p) return;
        delete pending[key];
        if (m.ok === false) p.reject(new Error(m.error)); else p.resolve(m);
      };
      w.onerror = (ev) => {
        Object.keys(pending).forEach((k) => { pending[k].reject(new Error("worker error: " + (ev.message || "?"))); delete pending[k]; });
      };
      return w;
    }
    function call(key, msg, transfer, timeoutMs) {
      return withTimeout(new Promise((resolve, reject) => {
        pending[key] = { resolve, reject };
        worker.postMessage(msg, transfer || []);
      }), timeoutMs || 60000);
    }
    function load() {
      if (ready) return ready;
      status = "loading Chicago road graph…";
      const t0 = Date.now();
      ready = (async () => {
        const res = await fetch(CFG.graphUrl);
        if (!res.ok) throw new Error("road graph " + CFG.graphUrl + ": HTTP " + res.status);
        const buf = await res.arrayBuffer();
        let stats = null;
        try {
          if (typeof Worker === "undefined" || typeof Blob === "undefined") throw new Error("no Worker support");
          worker = await startWorker();
          const copy = buf.slice(0);
          stats = (await call("load", { type: "load", buffer: copy }, [copy], 60000)).stats;
        } catch (e) {
          console.warn("Web Worker routing unavailable, routing on the main thread: " + e.message);
          if (worker) worker.terminate();
          worker = null;
          if (!window.fflate) await scriptTag("vendor/fflate.min.js");
          if (!window.GPSRouter) await scriptTag("router-worker.js");
          stats = window.GPSRouter.load(buf);
        }
        status = "built-in, Chicago graph (" + stats.vertices + " junctions, " + stats.edges + " road segments)";
        console.log("GPSMAPS graph loaded: " + stats.vertices + " vertices, " + stats.edges + " edges, " +
          (buf.byteLength / 1048576).toFixed(1) + " MB in " + (Date.now() - t0) + " ms" + (worker ? " (worker)" : " (main thread)"));
        updateDrawerStatus();
        return stats;
      })();
      ready.catch((e) => { status = "failed: " + e.message; ready = null; updateDrawerStatus(); });
      return ready;
    }
    async function route(from, to, mode) {
      await load();
      if (worker) {
        const id = ++seq;
        return (await call(id, { type: "route", id, from, to, mode }, null, 60000)).path;
      }
      return window.GPSRouter.route(from, to, mode);
    }
    return { load, route, status: () => status };
  })();

  // ---------- directions ----------
  const MODE_LABEL = { quiet: "Quiet & straight", fastest: "Fastest", bike: "Bike" };
  const MODE_SUB = { quiet: "Quiet streets, fewer turns", fastest: "Fastest route by car", bike: "Bike-friendly streets and trails" };
  let routeMode = localStorage.getItem("gpsmaps.mode") || "quiet";
  if (!MODE_LABEL[routeMode]) routeMode = "quiet";
  let routeSeq = 0;

  function setMode(m, recompute) {
    if (!MODE_LABEL[m]) return;
    routeMode = m;
    localStorage.setItem("gpsmaps.mode", m);
    Array.prototype.forEach.call(document.querySelectorAll("#modes .mode"), (b) => {
      const on = b.getAttribute("data-mode") === m;
      b.classList.toggle("active", on);
      b.setAttribute("aria-checked", on ? "true" : "false");
    });
    if (recompute && !$("dirPanel").classList.contains("hidden") && routeTo) computeRoute();
  }

  const myLocationItem = () => [{ name: "Your location", sub: myLoc ? "GPS ±" + Math.round(myLoc.acc || 0) + " m" : "Waiting for GPS…", mine: true }];

  function openDirections(dest, from) {
    $("topbar").classList.add("hidden");
    $("searchResults").classList.add("hidden");
    $("dirPanel").classList.remove("hidden");
    routeTo = dest || selected || null;
    routeFrom = from || null;
    $("fromInput").value = routeFrom ? routeFrom.name : "";
    $("fromInput").placeholder = "Your location";
    $("toInput").value = routeTo ? routeTo.name : "";
    if (!CFG.routerUrl) Router.load().catch(() => {});
    if (routeTo) computeRoute(); else { closeSheet(); $("toInput").focus(); }
  }
  function closeDirections() {
    routeSeq++;
    $("dirPanel").classList.add("hidden");
    $("dirResults").classList.add("hidden");
    $("topbar").classList.remove("hidden");
    if (map.getSource("route")) map.getSource("route").setData(emptyFC());
    if (map.getSource("route-ends")) map.getSource("route-ends").setData(emptyFC());
    closeSheet();
  }

  function pointOf(p) {
    if (!p || p.mine) return myLoc ? [myLoc.lon, myLoc.lat] : null;
    return [p.lon, p.lat];
  }

  async function graphhopperRoute(a, b) {
    const body = { points: [a, b], profile: CFG.profile || "quiet", points_encoded: false, instructions: true, locale: "en", calc_points: true };
    const r = await fetch(routerBase() + "route", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
    const j = await r.json();
    if (!r.ok || !j.paths || !j.paths.length) throw new Error(j.message || ("HTTP " + r.status));
    return j.paths[0];
  }

  async function computeRoute() {
    const a = pointOf(routeFrom);
    const b = pointOf(routeTo);
    if (!b) return;
    if (!a) { toast("Waiting for your location… or choose a start point"); return; }
    const my = ++routeSeq;
    openSheet('<div class="sub">Finding a route (' + esc(MODE_LABEL[routeMode]) + ')…</div>');
    try {
      const path = CFG.routerUrl ? await graphhopperRoute(a, b) : await Router.route(a, b, routeMode);
      if (my !== routeSeq) return;
      showRoute(path, a, b);
      console.log("GPSMAPS route ok mode=" + routeMode + " distance=" + Math.round(path.distance) + "m time=" +
        Math.round(path.time / 1000) + "s steps=" + (path.instructions || []).length);
    } catch (e) {
      if (my !== routeSeq) return;
      console.warn("GPSMAPS route failed: " + e.message);
      openSheet('<h2>No route</h2><div class="sub">' + esc(e.message) + (CFG.routerUrl ? "<br>Router: " + esc(routerBase()) : "") + "</div>");
    }
  }

  const SIGN_ICON = { "-3": "↲", "-2": "↰", "-1": "↖", "0": "↑", "1": "↗", "2": "↱", "3": "↳", "4": "◉", "6": "↻", "8": "↶" };

  function showRoute(path, a, b) {
    const line = { type: "Feature", geometry: path.points, properties: {} };
    map.getSource("route").setData(line);
    map.getSource("route-ends").setData({ type: "Feature", geometry: { type: "Point", coordinates: path.points.coordinates[0] || a }, properties: {} });
    if (routeTo && !routeTo.mine) setPlaceMarker(b[0], b[1]);
    setFollow(false);
    const steps = (path.instructions || []).map((i) =>
      '<li><span class="ic">' + (SIGN_ICON[String(i.sign)] || "↑") + '</span><span class="t">' + esc(i.text) + '</span><span class="d">' + (i.distance > 0 ? fmtDist(i.distance) : "") + "</span></li>").join("");
    const label = CFG.routerUrl ? "GraphHopper (" + esc(CFG.profile) + ")" : esc(MODE_SUB[routeMode]);
    openSheet(
      '<div><span class="route-time">' + fmtTime(path.time) + '</span><span class="route-dist">(' + fmtDist(path.distance) + ")</span></div>" +
      '<div class="sub">' + label + " &middot; to " + esc(routeTo.name) + "</div>" +
      '<div class="actions"><button class="btn primary" id="startNav">Start</button><button class="btn" id="showSteps">Hide steps</button></div>' +
      '<ul class="steps" id="stepList">' + steps + "</ul>"
    );
    const bb = path.bbox; // [minLon, minLat, maxLon, maxLat]
    if (bb) {
      const top = $("dirPanel").offsetHeight + 30;
      const bottom = Math.min($("sheet").offsetHeight, window.innerHeight * 0.5) + 24;
      const pad = window.innerHeight - top - bottom > 120 ? { top, bottom, left: 30, right: 80 } : { top: 40, bottom: 40, left: 30, right: 80 };
      map.fitBounds([[bb[0], bb[1]], [bb[2], bb[3]]], { padding: pad, duration: 600, maxZoom: 17 });
    }
    $("showSteps").onclick = () => {
      const hidden = $("stepList").classList.toggle("hidden");
      $("showSteps").textContent = hidden ? "Steps" : "Hide steps";
    };
    $("startNav").onclick = () => {
      if (!myLoc) { toast("Waiting for GPS…"); return; }
      setFollow(true);
      map.easeTo({ center: [myLoc.lon, myLoc.lat], zoom: 17, pitch: 45, duration: 800 });
      closeSheet();
    };
  }

  // #route=lat,lon;lat,lon[;mode] opens directions between two points (shareable link,
  // also used by the Android smoke test).
  function applyHashRoute() {
    const m = /[#&]route=([^&]+)/.exec(location.hash);
    if (!m) return;
    const parts = decodeURIComponent(m[1]).split(";");
    const pa = parts[0].split(",").map(Number), pb = (parts[1] || "").split(",").map(Number);
    if (pa.length !== 2 || pb.length !== 2 || pa.concat(pb).some(isNaN)) return;
    if (parts[2]) setMode(parts[2], false);
    const fmt = (p) => p[0].toFixed(5) + ", " + p[1].toFixed(5);
    openDirections({ name: fmt(pb), lat: pb[0], lon: pb[1] }, { name: fmt(pa), lat: pa[0], lon: pa[1] });
  }

  // ---------- offline ----------
  function lon2tile(lon, z) { return Math.floor((lon + 180) / 360 * Math.pow(2, z)); }
  function lat2tile(lat, z) {
    const r = lat * Math.PI / 180;
    return Math.floor((1 - Math.log(Math.tan(r) + 1 / Math.cos(r)) / Math.PI) / 2 * Math.pow(2, z));
  }

  async function downloadOffline() {
    closeDrawer();
    if (Native && Native.openOfflineManager) { Native.openOfflineManager(); return; }
    if (!("serviceWorker" in navigator) || !navigator.serviceWorker.controller) {
      toast("Offline download needs HTTPS (service worker not active). Reload once over HTTPS and retry.", 6000);
      return;
    }
    if (mapMode === "pmtiles") return downloadPmtilesFile();
    return downloadViewportTiles();
  }

  async function downloadPmtilesFile() {
    const url = absUrl(CFG.pmtilesUrl);
    let size = 0;
    try { const h = await fetch(url, { method: "HEAD" }); size = +h.headers.get("content-length") || 0; } catch (e) { /* ignore */ }
    if (!confirm("Download the whole region map (" + (size ? (size / 1048576).toFixed(0) + " MB" : "unknown size") + ") for offline use?")) return;
    toast("Downloading region map…", 0);
    try {
      const r = await fetch(url, { cache: "no-store" });
      if (!r.ok) throw new Error("HTTP " + r.status);
      const reader = r.body.getReader();
      const chunks = []; let got = 0;
      for (;;) {
        const { done, value } = await reader.read();
        if (done) break;
        chunks.push(value); got += value.length;
        if (size) toast("Downloading region map… " + Math.floor(got * 100 / size) + "%", 0);
      }
      const blob = new Blob(chunks, { type: "application/octet-stream" });
      const cache = await caches.open("gpsmaps-pmtiles");
      await cache.put(url, new Response(blob, { headers: { "Content-Length": String(blob.size), "Content-Type": "application/octet-stream" } }));
      toast("Region map saved for offline use (" + (blob.size / 1048576).toFixed(0) + " MB)");
    } catch (e) { toast("Download failed: " + e.message, 6000); }
  }

  async function downloadViewportTiles() {
    const src = Object.keys(map.getStyle().sources).map((k) => map.getSource(k))
      .find((s) => s && s.type === "vector" && s.tiles && /^https?:/.test(s.tiles[0]));
    const tmpl = src && src.tiles && src.tiles[0];
    if (!tmpl) { toast("Tile source not ready yet"); return; }
    const maxSrcZoom = Math.min(src.maxzoom || 14, 14);
    const b = map.getBounds();
    const z0 = Math.max(0, Math.floor(map.getZoom()) - 2);
    const urls = [];
    for (let z = z0; z <= maxSrcZoom; z++) {
      const x1 = lon2tile(b.getWest(), z), x2 = lon2tile(b.getEast(), z);
      const y1 = lat2tile(b.getNorth(), z), y2 = lat2tile(b.getSouth(), z);
      for (let x = x1; x <= x2; x++) for (let y = y1; y <= y2; y++) {
        urls.push(tmpl.replace("{z}", z).replace("{x}", x).replace("{y}", y));
      }
      if (urls.length > 6000) break;
    }
    if (urls.length > 6000) { toast("Area too large (" + urls.length + " tiles). Zoom in and try again.", 6000); return; }
    if (!confirm("Download " + urls.length + " map tiles of the visible area (zoom " + z0 + "–" + maxSrcZoom + ") for offline use?")) return;
    let done = 0, failed = 0, i = 0;
    async function worker() {
      while (i < urls.length) {
        const u = urls[i++];
        try { const r = await fetch(u); if (!r.ok) failed++; } catch (e) { failed++; }
        done++;
        if (done % 25 === 0) toast("Saving offline tiles… " + done + "/" + urls.length, 0);
      }
    }
    await Promise.all(Array.from({ length: 6 }, worker));
    toast("Offline area saved: " + (done - failed) + " tiles" + (failed ? " (" + failed + " failed)" : ""), 5000);
  }

  // ---------- drawer / settings ----------
  function openDrawer() { $("drawer").classList.add("open"); $("drawerScrim").classList.remove("hidden"); updateDrawerStatus(); }
  function closeDrawer() { $("drawer").classList.remove("open"); $("drawerScrim").classList.add("hidden"); }
  function updateDrawerStatus() {
    const loc = myLoc ? myLoc.lat.toFixed(5) + ", " + myLoc.lon.toFixed(5) + " ±" + Math.round(myLoc.acc || 0) + " m (" + myLoc.source + ")" : "no fix yet";
    const router = CFG.routerUrl ? "GraphHopper " + routerBase() : Router.status();
    $("drawerStatus").innerHTML = "Map: " + esc(mapMode) + "<br>Routing: " + esc(router) + "<br>Location: " + esc(loc);
  }

  function openSettings() {
    closeDrawer();
    if (Native && Native.openSettings) { Native.openSettings(); return; }
    $("setRouter").value = CFG.routerUrl || "";
    $("setProfile").value = CFG.profile || "";
    $("setSearch").value = CFG.searchUrl || "";
    $("setSearchType").value = CFG.searchType || "photon";
    $("setMapSource").value = CFG.mapSource || "auto";
    $("setPmtiles").value = CFG.pmtilesUrl || "";
    $("setUnits").value = CFG.units || "auto";
    $("settingsDlg").classList.remove("hidden");
  }
  function saveSettings() {
    const s = {
      routerUrl: $("setRouter").value.trim(), profile: $("setProfile").value.trim(),
      searchUrl: $("setSearch").value.trim(), searchType: $("setSearchType").value,
      mapSource: $("setMapSource").value, pmtilesUrl: $("setPmtiles").value.trim(), units: $("setUnits").value
    };
    localStorage.setItem(SETTINGS_KEY, JSON.stringify(s));
    location.reload();
  }

  // ---------- wiring ----------
  function wire() {
    attachSearch($("searchInput"), $("searchResults"), (p) => { $("searchInput").value = p.name; $("clearSearch").classList.remove("hidden"); showPlace(p); });
    $("searchInput").addEventListener("input", () => $("clearSearch").classList.toggle("hidden", !$("searchInput").value));
    $("clearSearch").onclick = () => {
      $("searchInput").value = ""; $("clearSearch").classList.add("hidden"); $("searchResults").classList.add("hidden");
      if (placeMarker) placeMarker.remove(); selected = null; closeSheet();
    };
    attachSearch($("fromInput"), $("dirResults"), (p) => { routeFrom = p.mine ? null : p; $("fromInput").value = p.mine ? "" : p.name; computeRoute(); }, myLocationItem);
    attachSearch($("toInput"), $("dirResults"), (p) => { routeTo = p.mine ? { mine: true, name: "Your location" } : p; $("toInput").value = routeTo.name; computeRoute(); }, myLocationItem);
    $("dirClose").onclick = closeDirections;
    $("dirSwap").onclick = () => {
      const f = routeFrom || { mine: true, name: "Your location" };
      routeFrom = routeTo && !routeTo.mine ? routeTo : null;
      routeTo = f;
      $("fromInput").value = routeFrom ? routeFrom.name : "";
      $("toInput").value = routeTo.name;
      computeRoute();
    };
    $("dirBtn").onclick = () => openDirections(selected);
    Array.prototype.forEach.call(document.querySelectorAll("#modes .mode"), (b) => {
      b.onclick = () => setMode(b.getAttribute("data-mode"), true);
    });
    setMode(routeMode, false);
    $("locateBtn").onclick = () => {
      if (!myLoc) { toast(Native ? "Waiting for GPS fix… (outdoors, can take 30 s – 2 min)" : "Waiting for location…"); return; }
      setFollow(true);
      map.easeTo({ center: [myLoc.lon, myLoc.lat], zoom: Math.max(map.getZoom(), 16), duration: 600 });
    };
    $("layersBtn").onclick = downloadOffline;
    $("menuBtn").onclick = openDrawer;
    $("drawerScrim").onclick = closeDrawer;
    $("miOffline").onclick = downloadOffline;
    $("miSettings").onclick = openSettings;
    $("miAbout").onclick = () => {
      closeDrawer();
      toast("Map data © OpenStreetMap contributors. Tiles: OpenFreeMap / Protomaps. Routing: built-in (OSM road graph) or GraphHopper. Search: Photon/Nominatim. No Google services.", 7000);
    };
    $("setCancel").onclick = () => $("settingsDlg").classList.add("hidden");
    $("setSave").onclick = saveSettings;
    $("map").addEventListener("click", () => { $("searchResults").classList.add("hidden"); $("dirResults").classList.add("hidden"); });
  }

  function registerSW() {
    if (Native) return; // assets are served by the native app
    if ("serviceWorker" in navigator && window.isSecureContext) {
      navigator.serviceWorker.register("sw.js").catch((e) => console.warn("SW registration failed", e));
    }
  }

  wire();
  registerSW();
  init().then(startBrowserGeolocation).catch((e) => { console.error(e); toast("Map failed to start: " + e.message, 8000); });
  // Warm up the router in the background so the first route is instant.
  if (!CFG.routerUrl) setTimeout(() => Router.load().catch((e) => console.warn("router: " + e.message)), 1500);
  window.addEventListener("hashchange", () => { if (map && map.loaded()) applyHashRoute(); });
  if (Native && Native.onWebReady) Native.onWebReady();
})();
