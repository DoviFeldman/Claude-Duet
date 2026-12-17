# No-Google Maps: project log

Plain-language notes on what we started with, what you found, what we changed, and what's in progress.

Live site: https://dovifeldman.github.io/Claude-Duet/ (capital C and D. The lowercase link is a 404.)

---

## 1. What we started with

- **Goal:** a no-Google map that looks like Google Maps, gives accurate GPS and has its own router that picks quiet, straight routes. Self-hosted, simple, no account, no tracking.
- **First version (v0.1):**
  - **Map:** a website on GitHub Pages using free OpenStreetMap maps from OpenFreeMap. No Google.
  - **Location:** your phone's GPS chip only. No Google location service.
  - **Directions:** the whole Chicago road network (about 5 MB) downloads into the browser, and routes are calculated on your phone. Three modes:
    - **Quiet & straight:** avoids big roads, traffic lights and extra turns.
    - **Fastest.**
    - **Bike.**
  - **Search:** went to Photon, a free search service run by Komoot that uses OpenStreetMap data. OpenStreetMap's own search (Nominatim) was the backup.
  - **Android app (APK):** wraps the same website, with a home-screen GPS widget.
  - **Testing:** automatic browser tests, plus an Android 9 emulator for the app.

## 2. What you found when testing

| # | What you found | Cause |
|---|---|---|
| 1 | "GitHub Pages doesn't work" | The link I gave you was lowercase (`/claude-duet/`). GitHub needs the exact repo name, `/Claude-Duet/`. The site itself was working and had passed every test. |
| 2 | Search suggested random places, not Chicago | Search used your location only as a hint, not a limit, so places worldwide could show up. |
| 3 | Searching a store didn't show the closest one first | Results weren't sorted by distance from you. |
| 4 | After pressing Directions and walking, the map stayed on the route line and didn't follow you | There was no real navigation mode, just a route drawn on the map. Your blue dot moved fine. |
| 5 | You wanted a very fast location fix after turning the screen back on | The site didn't do anything special when you returned. It waited for normal GPS updates. |
| 6 | You wanted good battery use | GPS kept running while the page was hidden. |
| 7 | You wanted a PWA install button under Settings, and iPhone support | There was no install button and no iPhone-specific setup. |
| 8 | You asked what Photon is and whether it gets your data | Every search, including full addresses, went to Photon with your location (accurate to about 10 m). Directions never went there. |

## 3. What we learned about privacy

- **Directions:** calculated on your phone. Nobody gets your start, destination or route.
- **GPS position:** stays on your phone.
- **OpenFreeMap (map pictures):** sees which map squares you load, so your rough area, plus your IP address.
- **GitHub Pages:** sees your IP when you open the site, like any website.
- **Photon (the old way):** got your search words, including addresses, plus your exact location.
  - I can't check what Komoot logs. Assume every request is logged with your IP.
  - As far as I know, Komoot was bought by Bending Spoons in 2025.
  - No evidence they sell the data, but we don't trust it.
- **Your decision:** don't rely on Photon. Keep it only as a backup, ideally used with a VPN, and it should never get your address or location.

## 4. What we're doing now (v0.2, being built and tested)

**Fixes for what you found**
- **Search:** limited to Chicago, sorted by distance from you, with suggestions as you type. Store names like "Walgreens" show the closest branches first, with distances.
- **Navigation:**
  - The map follows you and the current turn moves forward as you pass it.
  - Remaining time and distance update, and the part already travelled greys out.
  - If you go off route, it plans a new one automatically, and it tells you when you've arrived.
  - Works at walking and driving speeds. A recenter button appears if you pan away.
- **Screen back on:** your last position shows instantly, then a fresh GPS fix is requested right away. The map isn't reloaded.
- **Battery:** GPS stops while the screen or page is hidden, and map updates are reduced.
- **PWA:** an "Install app / Add to Home Screen" item in the top-left menu, under Settings.
  - **Android:** one tap.
  - **iPhone:** shows the Share → Add to Home Screen steps, because Apple doesn't let websites show an install button.
  - The site loads offline after the first visit.
- **iPhone support:** home-screen icon, safe-area layout for notched screens, and testing in Safari's engine.

**Privacy changes for search**
- **Search on your phone:**
  - A small Chicago search file (a few MB) holds every address, street, store, restaurant, park and station.
  - It downloads once, and searching happens in your browser.
- **Addresses never go online.** If one isn't found on your phone, the site says "not found" instead of asking Photon.
- **Photon only as a last resort:** you typed a word, it isn't an address, and your phone found nothing.
  - Then Photon gets only the words plus the fixed Chicago area, which is the same for everyone.
  - No location goes out, not even rounded. Your phone sorts the results by distance.
- **Never sent to Photon:** nothing on opening the site, moving the map, directions, navigation, or an empty search box.
- **Off switch in Settings:** "Online search" can be turned off, so Photon gets zero requests ever.
- **Privacy note in Settings** listing exactly what's sent where.

**Testing before you try it**
- **Browsers:** desktop, an Android phone simulation, an iPhone simulation (Safari's engine) and the older-browser version.
- **Navigation:** simulated walks and drives along a route check that the map follows, turns advance, rerouting works and arrival is detected.
- **Other checks:**
  - Screen off and back on: location updates quickly, and GPS stops while hidden.
  - The install button.
  - Offline loading.
  - No errors.
- **Network watch:** every request the site makes is recorded, to prove the privacy rules above hold. For example, an address search must send nothing.
- **Search comparison:** about 60 real Chicago searches run through both our phone search and Photon: addresses, stores near different spots, landmarks and intersections, including typos. It measures how often each finds the right place and whether "closest" is really closest. We keep improving ours until it holds up against Photon.
- **Live site:** after it goes live, the tests run again on the real site. The Android app gets the same fixes.

## 5. Known limits

- **Chicago only** for now, both directions and phone search.
- **No tracking with the screen off:** no website can do it, on Android or iPhone. It picks up again the moment the screen comes on.
- **No live traffic data.**
- **First GPS fix outdoors** can take 30 seconds to 2 minutes without Google's help. After that it's fast.

## 6. Later options

- **Run your own Photon on your VPS,** so online search never leaves your server.
- **Run your own map server on your VPS** (the setup already exists in `router/`), so OpenFreeMap doesn't see your area either.
- **Add more cities.**
