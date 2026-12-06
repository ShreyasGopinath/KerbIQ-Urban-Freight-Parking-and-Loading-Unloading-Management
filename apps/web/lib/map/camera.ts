/**
 * Camera presets for the study area (Commercial Street, Shivajinagar).
 * Centres are taken from the processed network extent (services/sim
 * network_edges.geojson bbox 77.6037–77.6163 E, 12.9790–12.9913 N).
 */
export type CameraPresetId = "overview" | "street" | "ground";

export interface CameraPreset {
  id: CameraPresetId;
  label: string;
  center: [number, number];
  zoom: number;
  pitch: number;
  bearing: number;
}

export const CAMERA_PRESETS: readonly CameraPreset[] = [
  { id: "overview", label: "Area", center: [77.6099, 12.9852], zoom: 15.55, pitch: 50, bearing: -17 },
  { id: "street", label: "Street", center: [77.6079, 12.9823], zoom: 17.35, pitch: 62, bearing: -76 },
  { id: "ground", label: "Kerb", center: [77.6075, 12.9824], zoom: 18.6, pitch: 76, bearing: -84 },
];

export const presetById = (id: CameraPresetId): CameraPreset =>
  CAMERA_PRESETS.find((p) => p.id === id) ?? CAMERA_PRESETS[0];

/** Narrow screens see less, so pull the camera back to keep the same framing. */
export const zoomForWidth = (zoom: number, width: number) => (width < 640 ? zoom - 0.85 : zoom);
