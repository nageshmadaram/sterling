# Explore globe assets

The globe renders locally. It does not connect to Google Earth or require a map key. The imagery is historical, not live satellite coverage.

## Imagery

- Source: [NASA WorldWind Blue Marble](https://github.com/NASAWorldWind/WebWorldWind/blob/develop/images/BMNG_world.topo.bathy.200405.3.2048x1024.jpg).
- Original: `BMNG_world.topo.bathy.200405.3.2048x1024.jpg`, 2048 × 1024, 312383 bytes. May 2004 composite with topography and bathymetry; bundled without image changes.
- SHA-256: `7405c39a220bc37519474eba54625a0d1a02b6ad954895147c103a1bc8dd61fb`.
- Displayed credit: NASA Earth Observatory.
- Context and usage: [Blue Marble](https://science.nasa.gov/earth/earth-observatory/blue-marble-next-generation/), [NASA media guidance](https://www.nasa.gov/nasa-brand-center/images-and-media/).

## Country picking

- Source: [Natural Earth 1:110m admin-0 countries](https://github.com/nvkelso/natural-earth-vector/blob/master/geojson/ne_110m_admin_0_countries.geojson).
- Original SHA-256: `6866c877d39cba9c357620878839b336d569f8c662d3cfab4cb1dbe2d39c977f`.
- Polygon holes and dateline crossings are retained. Coordinates are rounded to two decimals and consecutive duplicates removed. Only features with two-letter ISO fields are included. These are coarse picking areas, not precise or authoritative boundaries.
- [Natural Earth terms](https://www.naturalearthdata.com/about/terms-of-use/): public-domain data.
- Search keeps the complete country reference list, including places absent from the coarse polygons. State/city metadata and station availability come from the catalogue, not from the imagery.

## Packaging

The JPEG data URI and compact geometry live in the existing shared `discovery-data.js`. This preserves self-contained standalone exports, existing private backend templates and exact immutable asset-copy verification. No CDN, credentials, subscription or runtime dependency is introduced. Image decoding waits until Explore opens. Rendering pauses when hidden and has a software fallback when WebGL is unavailable.

## Map workbench upgrade

Earth remains local and offline-capable. The optional flat layers request only current visible tiles after a short gesture delay, with six requests at a time, a 96-tile memory cache, browser HTTP caching, no prefetch/offline downloader and an explicit retry on failure. Country outlines and place search remain usable without tiles.

- Map: OpenStreetMap standard raster tiles, zoom 1–18, [usage policy](https://operations.osmfoundation.org/policies/tiles/) and [attribution](https://osmfoundation.org/wiki/Licence/Attribution_Guidelines). Required credit is legible in a small footer adjacent to the map, not an overlay. OSM tiles require an origin Referer; an opaque player cannot supply it. The outer app therefore fetches only validated z/x/y PNG tiles with credentials omitted and origin-only referrer, then transfers bounded image bytes to its own frame. It cannot proxy arbitrary URLs or Sterling APIs. The bridge checks the mounted frame, null sandbox origin, coordinates, response type/size, concurrency and rate. Standalone HTTP pages use normal browser image requests; file URLs retain offline outlines instead of unidentified OSM requests.
- Satellite: NASA GIBS BlueMarble_NextGeneration, GoogleMapsCompatible_Level8, historical composite imagery, zoom capped at 8. This is not live imagery or street-level satellite detail.
- Terrain: NASA/METI ASTER_GDEM_Greyscale_Shaded_Relief, GoogleMapsCompatible_Level12, zoom capped at 12. ASTER GDEM is a product of METI and NASA, with incomplete polar coverage. This is shaded terrain, not measured 3D heights in the UI.
- [NASA GIBS access](https://nasa-gibs.github.io/gibs-api-docs/access-basics/) and [ASTER attribution](https://science.nasa.gov/resource/asters-global-digital-elevation-model/). Provider tiles were verified from a real sandboxed browser with HTTP 200 and the OSM origin Referer before release.

Country boundaries remain the bundled coarse Natural Earth geometry and are not authoritative. Country names thin by projected area and collision detection. Selected country uses a separate highlight. State/city groups use supplied channel/station metadata only; missing data remains under Location not supplied. The current iptv-org channels metadata does not supply state/city fields; language is never silently treated as a state.

TV visibility: embedded host mode hides .tm-top, which contained the mobile Explore tab. The section navigation now stays visible in host mode at all widths, and a bounded Explore command also exposes the view from the outer Radio/TV header. Mini-player and bottom-nav geometry define the available map height; result grips support pointer/touch and keyboard resizing.
