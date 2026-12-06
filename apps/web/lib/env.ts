/**
 * Public runtime configuration. All values can be overridden in .env.local.
 */

/** FastAPI base URL (services/sim, `make dev`). */
export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

/**
 * Dark vector basemap style. Default: OpenFreeMap "dark" (OpenMapTiles schema,
 * no API key). Any MapLibre style with an OpenMapTiles `building` layer works.
 */
export const MAP_STYLE_URL =
  process.env.NEXT_PUBLIC_MAP_STYLE_URL ?? "https://tiles.openfreemap.org/styles/dark";

/**
 * Extra style-provider credit, only needed when the style does not declare its
 * own attribution (OpenFreeMap's does: "OpenFreeMap © OpenMapTiles Data from
 * OpenStreetMap"). OpenStreetMap is always ensured separately.
 */
export const MAP_STYLE_ATTRIBUTION = process.env.NEXT_PUBLIC_MAP_STYLE_ATTRIBUTION ?? "";

export const OSM_ATTRIBUTION =
  '<a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">© OpenStreetMap contributors</a>';
