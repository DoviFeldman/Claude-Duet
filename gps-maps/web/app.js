/* GPS Maps - self-hosted, Google-free map + routing web app.
 * MapLibre GL JS + OpenStreetMap vector tiles (OpenFreeMap or self-hosted PMTiles),
 * Photon/Nominatim search, GraphHopper routing, offline caching via service worker.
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
  function routerBase() { return absUrl(String(CFG.routerUrl || "/api").replace(/\/+$/, "") + "/"); }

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
  const protocol = new pmtiles.Protocol();
  maplibregl.addProtocol("pmtiles", protocol.tile);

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
      maxPitch: 60
    });
    window.__map = map; // for debugging / tests
    map.addControl(new maplibregl.AttributionControl({ compact: true }), "bottom-left");
    map.addControl(new maplibregl.ScaleControl({ unit: imperial() ? "imperial" : "metric" }), "bottom-left");

    map.on("load", () => {
      addOverlayLayers();
      if (myLoc) updateLocationLayer();
    });
    map.on("error", (e) => {
      // Missing glyph ranges / offline tiles produce errors; don't spam the user.
      console.warn("map error", e && e.error && e.error.message);
    });
    map.on("dragstart", () => setFollow(false));
    map.on("moveend", () => {
      localStorage.setItem("gpsmaps.view", JSON.stringify({ center: map.getCenter().toArray(), zoom: map.getZoom() }));
    });
    map.on("contextmenu", (e) => dropPin(e.lngLat));
    setupLongPress();
    updateDrawerStatus();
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

  function onLocation(loc) {
    myLoc = loc;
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
  function searchUrl(q) {
    const c = map ? map.getCenter() : { lat: 0, lng: 0 };
    const base = String(CFG.searchUrl).replace(/\/+$/, "");
    if (CFG.searchType === "nominatim") {
      const u = base.endsWith("/search") ? base : base + "/search";
      return u + "?format=jsonv2&addressdetails=1&limit=8&q=" + encodeURIComponent(q);
    }
    let u = base + "?limit=8&q=" + encodeURIComponent(q);
    if (map && map.getZoom() > 4) u += "&lat=" + c.lat.toFixed(4) + "&lon=" + c.lng.toFixed(4);
    return u;
  }

  function parseResults(json) {
    if (CFG.searchType === "nominatim") {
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
          const r = await fetch(searchUrl(q), { headers: { Accept: "application/json" } });
          if (!r.ok) throw new Error("HTTP " + r.status);
          const items = parseResults(await r.json());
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

  // ---------- directions ----------
  const myLocationItem = () => [{ name: "Your location", sub: myLoc ? "GPS ±" + Math.round(myLoc.acc || 0) + " m" : "Waiting for GPS…", mine: true }];

  function openDirections(dest) {
    $("topbar").classList.add("hidden");
    $("searchResults").classList.add("hidden");
    $("dirPanel").classList.remove("hidden");
    routeTo = dest || selected || null;
    routeFrom = null;
    $("fromInput").value = "";
    $("fromInput").placeholder = "Your location";
    $("toInput").value = routeTo ? routeTo.name : "";
    if (routeTo) computeRoute(); else { closeSheet(); $("toInput").focus(); }
  }
  function closeDirections() {
    $("dirPanel").classList.add("hidden");
    $("dirResults").classList.add("hidden");
    $("topbar").classList.remove("hidden");
    if (map.getSource("route")) map.getSource("route").setData(emptyFC());
    closeSheet();
  }

  function pointOf(p) {
    if (!p || p.mine) return myLoc ? [myLoc.lon, myLoc.lat] : null;
    return [p.lon, p.lat];
  }

  async function computeRoute() {
    const a = pointOf(routeFrom);
    const b = pointOf(routeTo);
    if (!b) return;
    if (!a) { toast("Waiting for your GPS location… or choose a start point"); return; }
    openSheet('<div class="sub">Finding a quiet route…</div>');
    const body = { points: [a, b], profile: CFG.profile || "quiet", points_encoded: false, instructions: true, locale: "en", calc_points: true };
    try {
      const r = await fetch(routerBase() + "route", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
      const j = await r.json();
      if (!r.ok || !j.paths || !j.paths.length) throw new Error(j.message || ("HTTP " + r.status));
      showRoute(j.paths[0]);
    } catch (e) {
      openSheet('<h2>No route</h2><div class="sub">' + esc(e.message) + "<br>Router: " + esc(routerBase()) + "</div>");
    }
  }

  function showRoute(path) {
    const line = { type: "Feature", geometry: path.points, properties: {} };
    map.getSource("route").setData(line);
    const bb = path.bbox; // [minLon, minLat, maxLon, maxLat]
    if (bb) map.fitBounds([[bb[0], bb[1]], [bb[2], bb[3]]], { padding: { top: 160, bottom: 260, left: 40, right: 80 }, duration: 600 });
    setFollow(false);
    const steps = (path.instructions || []).map((i) =>
      "<li><span>" + esc(i.text) + '</span><span class="d">' + (i.distance > 0 ? fmtDist(i.distance) : "") + "</span></li>").join("");
    openSheet(
      '<div><span class="route-time">' + fmtTime(path.time) + '</span><span class="route-dist">(' + fmtDist(path.distance) + ")</span></div>" +
      '<div class="sub">Quiet roads, fewer turns &middot; to ' + esc(routeTo.name) + "</div>" +
      '<div class="actions"><button class="btn primary" id="startNav">Start</button><button class="btn" id="showSteps">Steps</button></div>' +
      '<ul class="steps hidden" id="stepList">' + steps + "</ul>"
    );
    $("showSteps").onclick = () => { $("stepList").classList.toggle("hidden"); };
    $("startNav").onclick = () => {
      if (!myLoc) { toast("Waiting for GPS…"); return; }
      setFollow(true);
      map.easeTo({ center: [myLoc.lon, myLoc.lat], zoom: 17, pitch: 45, duration: 800 });
      closeSheet();
    };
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
    $("drawerStatus").innerHTML = "Map: " + esc(mapMode) + "<br>Router: " + esc(routerBase()) + "<br>Location: " + esc(loc);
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
      toast("Map data © OpenStreetMap contributors. Tiles: OpenFreeMap / Protomaps. Routing: GraphHopper. Search: Photon/Nominatim. No Google services.", 7000);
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
  if (Native && Native.onWebReady) Native.onWebReady();
})();
