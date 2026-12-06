/**
 * Keeps the cameras of maps in the same group identical. A user gesture on
 * one map (pan, zoom, rotate, tilt) is mirrored to the others with jumpTo;
 * mirrored moves are not re-broadcast.
 */
import type { Map as MlMap, MapLibreEvent } from "maplibre-gl";

const groups = new Map<string, Set<MlMap>>();
let syncing = false;

export function joinCameraGroup(group: string, map: MlMap): () => void {
  const set = groups.get(group) ?? new Set<MlMap>();
  groups.set(group, set);
  // A late joiner adopts the group's current view.
  const first = [...set][0];
  if (first) map.jumpTo({ center: first.getCenter(), zoom: first.getZoom(), bearing: first.getBearing(), pitch: first.getPitch() });
  set.add(map);
  const onMove = (e: MapLibreEvent & { originalEvent?: unknown }) => {
    if (syncing || !e.originalEvent) return; // only user gestures lead
    syncing = true;
    const view = { center: map.getCenter(), zoom: map.getZoom(), bearing: map.getBearing(), pitch: map.getPitch() };
    for (const other of set) if (other !== map) other.jumpTo(view);
    syncing = false;
  };
  map.on("move", onMove);
  return () => {
    map.off("move", onMove);
    set.delete(map);
    if (!set.size) groups.delete(group);
  };
}
