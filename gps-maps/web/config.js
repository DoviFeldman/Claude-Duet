// Default configuration for the web app.
// Values here can be overridden by the Settings dialog (stored in localStorage)
// and, inside the Android app, by the native settings screen.
window.GPSMAPS_CONFIG = {
  // GraphHopper base URL. "/api" = proxied by the bundled nginx (router/nginx.conf).
  routerUrl: "/api",
  // GraphHopper profile defined in router/graphhopper/config.yml
  profile: "quiet",
  // Geocoder. Photon-compatible (public komoot instance, or your self-hosted Photon)
  // or Nominatim-compatible ("https://nominatim.openstreetmap.org").
  searchUrl: "https://photon.komoot.io/api",
  searchType: "photon",
  // auto | pmtiles | online
  mapSource: "auto",
  // Self-hosted PMTiles extract produced by router/setup.sh (served by nginx with Range support)
  pmtilesUrl: "tiles/region.pmtiles",
  // Online fallback: OpenFreeMap vector tiles (OpenStreetMap data, no API key, no Google)
  onlineStyle: "https://tiles.openfreemap.org/styles/liberty",
  // Initial view before the first GPS fix
  center: [-98.58, 39.83],
  zoom: 3.5,
  units: "auto"
};
