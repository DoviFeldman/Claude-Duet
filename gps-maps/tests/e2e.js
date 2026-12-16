// Headless browser test of the GPS Maps web app (mobile viewport).
//   BASE_URL=http://localhost:8765/ OUT=out node e2e.js
//   STUB=1  -> answer OpenFreeMap / Photon / Nominatim requests locally (for sandboxes
//              without internet); everything else, including the road graph, is real.
// Checks: map loads, blue location dot, search shows Chicago results, a route is computed
// by the built-in router in all modes (with turn list), no console errors.
"use strict";
const fs = require("fs");
const path = require("path");
let chromium;
try { chromium = require("playwright").chromium; } catch (e) { chromium = require(path.join(process.env.NODE_PATH || "", "playwright")).chromium; }

const BASE = process.env.BASE_URL || "http://localhost:8765/";
const OUT = process.env.OUT || "out";
const STUB = process.env.STUB === "1";
const HERE = { latitude: 41.9088, longitude: -87.6776, accuracy: 25 }; // Wicker Park
fs.mkdirSync(OUT, { recursive: true });

const errors = [];
const logs = [];
const results = { base: BASE, stub: STUB, checks: [] };
function check(name, ok, detail) {
  results.checks.push({ name, ok: !!ok, detail });
  console.log((ok ? "PASS " : "FAIL ") + name + (detail ? " - " + detail : ""));
}

const PLACES = [
  { name: "Millennium Park", city: "Chicago", state: "Illinois", country: "United States", lon: -87.6226, lat: 41.8826 },
  { name: "Millennium Park Station", city: "Chicago", state: "Illinois", country: "United States", lon: -87.6243, lat: 41.8843 }
];

// a street-grid-like set of lines around Chicago so stubbed maps have visible content
function stubGrid() {
  const f = [];
  for (let i = 0; i <= 60; i++) {
    const lon = -87.95 + i * 0.0075, lat = 41.65 + i * 0.0065;
    f.push({ type: "Feature", properties: {}, geometry: { type: "LineString", coordinates: [[lon, 41.6], [lon, 42.05]] } });
    f.push({ type: "Feature", properties: {}, geometry: { type: "LineString", coordinates: [[-88, lat], [-87.5, lat]] } });
  }
  return { type: "FeatureCollection", features: f };
}

async function stub(context) {
  await context.route("https://tiles.openfreemap.org/**", (route) => {
    const u = route.request().url();
    if (u.includes("/styles/")) {
      return route.fulfill({ contentType: "application/json", body: JSON.stringify({
        version: 8, name: "stub", sources: { grid: { type: "geojson", data: stubGrid() } },
        layers: [{ id: "bg", type: "background", paint: { "background-color": "#eef0e6" } },
          { id: "grid", type: "line", source: "grid", paint: { "line-color": "#f5c26b", "line-width": 3 } }] }) });
    }
    if (/\/planet$/.test(u)) {
      return route.fulfill({ contentType: "application/json", body: JSON.stringify({
        tilejson: "2.2.0", tiles: ["https://tiles.openfreemap.org/stub/{z}/{x}/{y}.pbf"], minzoom: 0, maxzoom: 14 }) });
    }
    return route.fulfill({ status: 200, contentType: "application/x-protobuf", body: Buffer.alloc(0) });
  });
  await context.route("https://photon.komoot.io/**", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify({
    type: "FeatureCollection",
    features: PLACES.map((p) => ({ type: "Feature", geometry: { type: "Point", coordinates: [p.lon, p.lat] },
      properties: { name: p.name, city: p.city, state: p.state, country: p.country } })) }) }));
  await context.route("https://nominatim.openstreetmap.org/**", (route) => route.fulfill({ contentType: "application/json",
    body: JSON.stringify(PLACES.map((p) => ({ name: p.name, display_name: p.name + ", Chicago, Illinois, United States", lon: String(p.lon), lat: String(p.lat) }))) }));
}

function waitLog(re, ms, from) {
  const t0 = Date.now();
  const start = from === undefined ? logs.length : from;
  return new Promise((resolve, reject) => {
    const iv = setInterval(() => {
      for (let i = start; i < logs.length; i++) if (re.test(logs[i])) { clearInterval(iv); return resolve(logs[i]); }
      if (Date.now() - t0 > ms) { clearInterval(iv); reject(new Error("timeout waiting for log " + re)); }
    }, 100);
  });
}

(async () => {
  // full Chromium in new headless mode (closer to a real browser than the headless shell)
  const browser = await chromium.launch({
    channel: process.env.PW_CHANNEL || undefined,
    args: ["--enable-unsafe-swiftshader", "--ignore-gpu-blocklist", "--force-gpu-mem-available-mb=2048"]
  });
  const context = await browser.newContext({
    viewport: { width: 390, height: 844 }, deviceScaleFactor: 2, isMobile: true, hasTouch: true,
    geolocation: HERE, permissions: ["geolocation"], locale: "en-US",
    serviceWorkers: "block" // keep runs deterministic
  });
  if (STUB) await stub(context);
  const page = await context.newPage();
  page.on("console", (m) => {
    const t = m.text();
    logs.push(t);
    if (m.type() === "error") errors.push("console: " + t);
  });
  page.on("pageerror", (e) => errors.push("pageerror: " + e.message));
  page.on("requestfailed", (r) => {
    const f = r.failure() && r.failure().errorText;
    if (f && !/ERR_ABORTED/.test(f)) errors.push("requestfailed: " + r.url() + " " + f);
  });

  // wait until the map has finished moving and loading tiles
  async function settle(ms, name) {
    const t0 = Date.now();
    const r = await page.evaluate((limit) => new Promise((resolve) => {
      const m = window.__map;
      if (!m) return resolve("no map");
      const t = setTimeout(() => resolve("timeout, tiles loaded=" + (m.areTilesLoaded ? m.areTilesLoaded() : "?")), limit);
      const done = () => { clearTimeout(t); setTimeout(() => resolve("idle"), 300); };
      if (m.loaded() && !m.isMoving() && (!m.areTilesLoaded || m.areTilesLoaded())) done(); else m.once("idle", done);
    }), STUB ? 10000 : 45000).catch((e) => "error " + e.message);
    console.log("   settle " + (name || "") + ": " + r + " after " + (Date.now() - t0) + " ms");
    await page.waitForTimeout(ms || 500);
  }
  // Page screenshot, plus the map canvas read back from WebGL: headless Chromium on CI
  // runners sometimes fails to composite fresh WebGL frames into page screenshots even
  // though the canvas holds the correct image.
  async function shot(name) {
    await settle(STUB ? 200 : 1500, name);
    await page.screenshot({ path: path.join(OUT, name) });
    const png = await page.evaluate(() => { try { return window.__map.getCanvas().toDataURL("image/png"); } catch (e) { return null; } }).catch(() => null);
    if (png) fs.writeFileSync(path.join(OUT, name.replace(/\.png$/, "-canvas.png")), Buffer.from(png.split(",")[1], "base64"));
  }

  let failed = false;
  try {
    await page.goto(BASE, { waitUntil: "domcontentloaded" });
    await page.waitForSelector("body.map-ready", { timeout: 60000 });
    check("map loaded", true, (await waitLog(/GPSMAPS map loaded/, 5000, 0).catch(() => "")) || "");

    await page.waitForFunction(() => window.gpsMaps && window.gpsMaps.getState().myLoc, null, { timeout: 20000 });
    const st = await page.evaluate(() => {
      const s = window.gpsMaps.getState();
      const d = window.__map.getSource("me").serialize().data;
      return { loc: s.myLoc, dot: !!(d && d.geometry), center: window.__map.getCenter(), zoom: window.__map.getZoom() };
    });
    check("blue location dot", st.dot && Math.abs(st.loc.lat - HERE.latitude) < 1e-6, JSON.stringify(st.loc && { lat: st.loc.lat, lon: st.loc.lon, acc: st.loc.acc }));
    await waitLog(/GPSMAPS graph loaded/, 60000, 0).then((l) => check("road graph loaded", true, l), (e) => check("road graph loaded", false, e.message));
    await shot("01-map-location.png");

    // search
    await page.fill("#searchInput", "Millennium Park");
    await page.waitForSelector("#searchResults li .r-name", { timeout: 20000 });
    const items = await page.$$eval("#searchResults li", (lis) => lis.map((l) => l.textContent));
    check("search results", items.length > 0 && /Chicago/i.test(items.join(" ")), items.slice(0, 3).join(" | "));
    await shot("02-search.png");
    await page.click("#searchResults li");
    await page.waitForSelector("#sheetDir", { timeout: 10000 });

    // route (quiet & straight) from the current location
    let mark = logs.length;
    await page.click("#sheetDir");
    const q = await waitLog(/GPSMAPS route (ok|failed)/, 60000, mark);
    check("route quiet", /route ok mode=quiet/.test(q), q);
    const steps = await page.$$eval("#stepList li", (lis) => lis.map((l) => l.textContent.trim()));
    check("turn list", steps.length >= 2, steps.length + " steps: " + steps.slice(0, 4).join(" / "));
    const summary = await page.textContent("#sheetBody");
    check("route summary shows time and distance", /min/.test(summary) && /(mi|km|ft|m)\)/.test(summary), summary.slice(0, 80));
    await shot("03-route-quiet.png");
    // diagnostics: what is on top at the map centre, and what does the GL canvas contain?
    const diag = await page.evaluate(() => {
      const c = window.__map.getCanvas();
      const x = Math.round(c.clientWidth / 2), y = 300;
      const el = document.elementFromPoint(x, y);
      const t = document.createElement("canvas"); t.width = c.width; t.height = c.height;
      const ctx = t.getContext("2d"); ctx.drawImage(c, 0, 0);
      const dpr = c.width / c.clientWidth;
      const px = Array.from(ctx.getImageData(Math.round(x * dpr), Math.round(y * dpr), 1, 1).data);
      return { top: el && (el.tagName + "." + el.className), px, size: c.width + "x" + c.height,
        css: c.clientWidth + "x" + c.clientHeight, rect: c.getBoundingClientRect().toJSON() };
    }).catch((e) => ({ error: e.message }));
    delete diag.png;
    console.log("   canvas diag: " + JSON.stringify(diag));

    for (const mode of ["fastest", "bike"]) {
      mark = logs.length;
      await page.click('#modes .mode[data-mode="' + mode + '"]');
      const r = await waitLog(/GPSMAPS route (ok|failed)/, 60000, mark);
      check("route " + mode, new RegExp("route ok mode=" + mode).test(r), r);
      await shot("04-route-" + mode + ".png");
    }

    // a longer route through a shareable link: Wicker Park -> Hyde Park, quiet & straight
    // (inside the stub grid when only the synthetic graph is available)
    const far = process.env.FAR_ROUTE || "41.9088,-87.6776;41.7943,-87.5966;quiet";
    mark = logs.length;
    await page.goto(BASE + "#route=" + far, { waitUntil: "domcontentloaded" });
    await page.reload({ waitUntil: "domcontentloaded" });
    const l = await waitLog(/GPSMAPS route (ok|failed)/, 90000, mark);
    check("route from #route= link", /route ok/.test(l), l);
    await shot("05-route-link.png");
  } catch (e) {
    failed = true;
    check("scenario completed", false, e.message);
    await page.screenshot({ path: path.join(OUT, "99-failure.png") }).catch(() => {});
  }

  const realErrors = errors.filter((e) => !/favicon/.test(e));
  check("no console errors", realErrors.length === 0, realErrors.slice(0, 5).join(" || "));
  results.errors = realErrors;
  results.logs = logs;
  fs.writeFileSync(path.join(OUT, "results.json"), JSON.stringify(results, null, 2));
  await browser.close();
  const bad = results.checks.filter((c) => !c.ok);
  if (failed || bad.length) { console.error(bad.length + " check(s) failed"); process.exit(1); }
  console.log("E2E OK");
})();
