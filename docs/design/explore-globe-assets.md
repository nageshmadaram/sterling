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
