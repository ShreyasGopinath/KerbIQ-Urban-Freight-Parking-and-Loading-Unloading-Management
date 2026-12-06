/** Hover tooltips for deck.gl layers (plain HTML, styled to match glass panels). */
import type { PickingInfo } from "@deck.gl/core";
import { STOP_MODES, type BayDatum, type PoiDatum, type RoadDatum, type SpeedMatrix, type StopIndex } from "@/lib/map/derive";
import { clock } from "@/lib/time";
import { speedAt } from "@/lib/map/layers";

const style = {
  background: "rgb(9 26 34 / 0.92)",
  color: "#e6f1f3",
  border: "1px solid rgb(148 226 236 / 0.22)",
  borderRadius: "10px",
  padding: "8px 10px",
  font: "12px/1.45 var(--font-space-grotesk), system-ui, sans-serif",
  boxShadow: "0 10px 24px -10px rgb(0 0 0 / 0.7)",
  maxWidth: "260px",
};

const esc = (s: string) => s.replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]!);
const row = (k: string, v: string) =>
  `<div style="display:flex;justify-content:space-between;gap:16px"><span style="color:#a3bcc2">${k}</span><span style="font-family:var(--font-jetbrains-mono);font-variant-numeric:tabular-nums">${v}</span></div>`;

interface Ctx {
  speeds: SpeedMatrix | null;
  bin: number;
  counts: Uint8Array;
  stops: StopIndex | null;
}

const STOP_LABEL = { legal: "Parked in a loading bay", footpath: "Parked on the footpath", double: "Double-parked in the live lane" } as const;

export function tooltipFor(info: PickingInfo, ctx: Ctx) {
  const o = info.object as unknown;
  if ((o === undefined || o === null) || !info.layer) return null;
  const id = info.layer.id;
  let html = "";
  if (id === "roads") {
    const d = o as RoadDatum;
    const r = speedAt(ctx.speeds, d.index, ctx.bin);
    html =
      `<div style="font-weight:600;margin-bottom:4px">${esc(d.highway)} road</div>` +
      row("Speed ratio", r === null ? "no run loaded" : r.toFixed(3)) +
      row("Free-flow speed", `${d.freeFlowKmh.toFixed(0)} km/h`) +
      (r === null ? "" : row("Modelled speed", `${(d.freeFlowKmh * r).toFixed(1)} km/h`)) +
      row("Length", `${d.lengthM.toFixed(0)} m`);
  } else if (id === "bays") {
    const d = o as BayDatum;
    const n = ctx.counts[d.index] ?? 0;
    const caps = Object.entries(d.caps).filter(([, c]) => c > 0).map(([k, c]) => `${k} ${c}`).join(", ");
    html =
      `<div style="font-weight:600;margin-bottom:4px">${d.legal ? "Loading bay" : "No-stopping kerb"}</div>` +
      (d.legal ? row("Parked now", `${n} vehicle${n === 1 ? "" : "s"}`) : "") +
      row("Length", `${d.lengthM.toFixed(1)} m`) +
      (d.legal ? `<div style="color:#a3bcc2;margin-top:4px">Capacity by class: ${esc(caps)}</div>` : "") +
      `<div style="color:#88a3aa;margin-top:4px;font-size:11px">${esc(d.id)}</div>`;
  } else if (id === "stops" && ctx.stops) {
    const i = o as number;
    const st = ctx.stops;
    html =
      `<div style="font-weight:600;margin-bottom:4px">${STOP_LABEL[STOP_MODES[st.mode[i]]]}</div>` +
      row("Vehicle", `${esc(st.vehicleClass[i])} #${st.vehicleId[i]}`) +
      row("Stopped", `${clock(st.start[i])}–${clock(st.end[i])}`);
  } else if (id === "pois") {
    const d = o as PoiDatum;
    html =
      `<div style="font-weight:600;margin-bottom:4px">${esc(d.name)}</div>` +
      row("Category", esc(d.category)) +
      row("Modelled demand", `${d.ratePerDay.toFixed(1)} deliveries/day`);
  } else return null;
  return { html, style };
}
