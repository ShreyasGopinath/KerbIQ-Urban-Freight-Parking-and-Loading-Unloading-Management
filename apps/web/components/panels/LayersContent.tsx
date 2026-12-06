"use client";
import { useQuery } from "@tanstack/react-query";
import { useMemo } from "react";
import { useProfileRun } from "@/components/inspector/KerbInspector";
import { api } from "@/lib/api/client";
import { speedRange } from "@/lib/map/derive";
import { CAMERA_PRESETS } from "@/lib/map/camera";
import { BAY_COLOR, CLASS_COLOR, CLASS_LABEL, CLASS_WIDTH_PX, POI_COLOR, SPEED_STOPS, STOP_COLOR, TRAFFIC_DOT } from "@/lib/map/visual";
import { CLASS_GROUPS } from "@/lib/replay/decode";
import { useActiveStops } from "@/lib/replay/live";
import { useReplay } from "@/lib/replay/ReplayProvider";
import { useUi, type LayerId } from "@/lib/store/ui";
import { cn } from "@/lib/utils";

const rgba = (c: readonly number[]) => `rgba(${c[0]},${c[1]},${c[2]},${(c[3] ?? 255) / 255})`;

function Toggle({ id, label, children, loading }: { id: LayerId; label: string; children: React.ReactNode; loading: boolean }) {
  const on = useUi((s) => s.layers[id]);
  const toggle = useUi((s) => s.toggleLayer);
  return (
    <div className="border-t border-line px-4 py-3 first:border-t-0">
      <button
        type="button"
        role="switch"
        aria-checked={on}
        onClick={() => toggle(id)}
        data-testid={`toggle-${id}`}
        className="flex w-full items-center justify-between gap-3 text-left"
      >
        <span className="font-medium text-ink">{label}</span>
        <span
          aria-hidden
          className={cn(
            "relative h-5 w-9 rounded-full border transition-colors",
            on ? "border-flow/60 bg-flow/30" : "border-line-strong bg-white/5",
          )}
        >
          <span
            className={cn(
              "absolute top-0.5 size-3.5 rounded-full transition-[left,background-color] duration-200",
              on ? "left-[18px] bg-flow" : "left-0.5 bg-ink-3",
            )}
          />
        </span>
      </button>
      <div className={cn("mt-2 transition-opacity", on ? "opacity-100" : "opacity-45")}>
        {loading ? <div className="skeleton h-3 w-40" role="status" aria-label={`Loading ${label}`} /> : children}
      </div>
    </div>
  );
}

function SpeedLegend() {
  const { speeds, speedsError, runId } = useReplay();
  const range = useMemo(() => (speeds ? speedRange(speeds) : null), [speeds]);
  const gradient = `linear-gradient(90deg, ${SPEED_STOPS.map((s, i) => `${rgba(s.rgb)} ${(i / (SPEED_STOPS.length - 1)) * 100}%`).join(", ")})`;
  return (
    <div>
      <div className="h-1.5 rounded-full" style={{ background: gradient }} aria-hidden />
      <div className="num mt-1 flex justify-between text-micro text-ink-2">
        {SPEED_STOPS.map((s) => (
          <span key={s.at}>{s.label}</span>
        ))}
      </div>
      <p className="mt-1.5 text-micro text-ink-2">
        {runId === null
          ? "Load a run to colour roads by speed."
          : speedsError
            ? "Speeds weren't recorded for this run. Run it again to see them."
            : speeds
              ? "Free-flow ÷ modelled travel time, 5-min mean."
              : "Loading speeds…"}
      </p>
      {range ? (
        <p className="mt-1 text-micro text-ink-2" data-testid="speed-range">
          This run ranges <span className="num text-ink">{range[0].toFixed(2)}–{range[1].toFixed(2)}</span>
          {range[0] >= 0.95 ? ": free-flowing all day." : "."}
        </p>
      ) : null}
    </div>
  );
}

function Chip({ color, raised, children }: { color: string; raised?: boolean; children: React.ReactNode }) {
  return (
    <li className="flex items-center gap-2 text-micro text-ink-2">
      <span aria-hidden className={cn("w-4 shrink-0 rounded-[2px]", raised ? "h-3" : "h-1.5")} style={{ background: color }} />
      {children}
    </li>
  );
}

function StopsLegend() {
  const { stops, runId, searches } = useReplay();
  const searchCount = searches?.start.length ?? null;
  const { counts } = useActiveStops(stops);
  if (runId === null) return <p className="text-micro text-ink-2">Load a run to see stopped vehicles.</p>;
  const rows = [
    { key: "legal", label: "In a loading bay", n: counts[0] },
    { key: "footpath", label: "On the footpath", n: counts[1] },
    { key: "double", label: "Double-parked", n: counts[2] },
  ] as const;
  return (
    <>
    <ul className="space-y-1" aria-label="Vehicles stopped at the playhead">
      {rows.map((r) => (
        <li key={r.key} className="flex items-center gap-2 text-micro text-ink-2">
          <span aria-hidden className="size-2.5 shrink-0 rounded-full ring-1 ring-ground" style={{ background: rgba(STOP_COLOR[r.key]) }} />
          <span className="flex-1">{r.label}</span>
          <span className="num text-ink" data-testid={`stops-${r.key}`}>{stops ? r.n : "–"}</span>
        </li>
      ))}
    </ul>
    <p className="mt-1.5 text-micro text-ink-2">
      Red rings pulse on double-parked vehicles. An amber ring marks a vehicle searching for a bay
      {searchCount === 0 ? " (none in this run: a bay was always free on arrival)." : "."}
    </p>
    </>
  );
}

function BusiestBays() {
  const runId = useProfileRun();
  const inspect = useUi((s) => s.inspect);
  const q = useQuery({ queryKey: ["busiest", runId], queryFn: () => api.busiest(runId!, 5), enabled: !!runId, staleTime: Infinity });
  if (!runId || !q.data?.bays.length) return null;
  return (
    <div className="mt-2">
      <div className="text-micro text-ink-2">Busiest bays (click a bay on the map, or pick one):</div>
      <ul className="mt-1 space-y-0.5" data-testid="busiest-bays">
        {q.data.bays.map((b, i) => (
          <li key={b.bay_id}>
            <button type="button" onClick={() => inspect(b.bay_id)} className="flex w-full items-baseline justify-between gap-2 rounded-[6px] px-1.5 py-0.5 text-left text-micro text-ink-2 hover:bg-white/5 hover:text-ink">
              <span>Bay {i + 1}</span>
              <span className="num text-ink">{b.stops_per_day.toFixed(1)} stops/day</span>
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}

function TripsLegend() {
  const { trips, tripsError, runId } = useReplay();
  if (runId === null) return <p className="text-micro text-ink-2">Load a run to see vehicle movements.</p>;
  if (tripsError) return <p className="text-micro text-block-ink">Trajectories failed to load: {tripsError}</p>;
  return (
    <ul className="space-y-1" aria-label="Trail colours by vehicle class">
      {CLASS_GROUPS.map((g) => (
        <li key={g} className="flex items-center gap-2 text-micro text-ink-2">
          <span aria-hidden className="w-5 shrink-0 rounded-full" style={{ height: CLASS_WIDTH_PX[g], background: rgba(CLASS_COLOR[g]) }} />
          {CLASS_LABEL[g]}
        </li>
      ))}
      <li className="pt-0.5 text-micro text-ink-2">Width shows vehicle size. {trips ? null : "Loading trajectories…"}</li>
    </ul>
  );
}

function TrafficLegend() {
  const { speeds, runId } = useReplay();
  if (runId === null) return <p className="text-micro text-ink-2">Load a run to see background traffic.</p>;
  if (speeds && !speeds.flows) return <p className="text-micro text-ink-2">Flow was not recorded for this run. Run it again to see background traffic.</p>;
  return (
    <p className="flex items-start gap-2 text-micro text-ink-2">
      <span aria-hidden className="mt-1 size-1.5 shrink-0 rounded-full" style={{ background: rgba(TRAFFIC_DOT) }} />
      <span>Number and speed of dots per street follow the modelled flow. Dot positions are illustrative.</span>
    </p>
  );
}

function PrefSwitch({ on, onChange, label, hint, testId }: { on: boolean; onChange: (v: boolean) => void; label: string; hint: string; testId: string }) {
  return (
    <button type="button" role="switch" aria-checked={on} onClick={() => onChange(!on)} data-testid={testId} className="flex w-full items-center justify-between gap-3 text-left">
      <span>
        <span className="block font-medium text-ink">{label}</span>
        <span className="block text-micro text-ink-2">{hint}</span>
      </span>
      <span aria-hidden className={cn("relative h-5 w-9 shrink-0 rounded-full border transition-colors", on ? "border-flow/60 bg-flow/30" : "border-line-strong bg-white/5")}>
        <span className={cn("absolute top-0.5 size-3.5 rounded-full transition-[left,background-color] duration-200", on ? "left-[18px] bg-flow" : "left-0.5 bg-ink-3")} />
      </span>
    </button>
  );
}

function LowPowerSwitch() {
  const on = useUi((s) => s.lowPower);
  const set = useUi((s) => s.setLowPower);
  const cvd = useUi((s) => s.cvdPalette);
  const setCvd = useUi((s) => s.setCvdPalette);
  return (
    <div className="space-y-3 border-t border-line px-4 py-3">
      <PrefSwitch on={cvd} onChange={setCvd} label="Colour-blind-safe colours" hint="Blue, yellow and vermillion status colours" testId="toggle-cvd" />
      <button
        type="button"
        role="switch"
        aria-checked={on}
        onClick={() => set(!on)}
        data-testid="toggle-lowpower"
        className="flex w-full items-center justify-between gap-3 text-left"
      >
        <span>
          <span className="block font-medium text-ink">Low-power mode</span>
          <span className="block text-micro text-ink-2">Fewer traffic dots, shorter trails, rings stop pulsing</span>
        </span>
        <span aria-hidden className={cn("relative h-5 w-9 shrink-0 rounded-full border transition-colors", on ? "border-flow/60 bg-flow/30" : "border-line-strong bg-white/5")}>
          <span className={cn("absolute top-0.5 size-3.5 rounded-full transition-[left,background-color] duration-200", on ? "left-[18px] bg-flow" : "left-0.5 bg-ink-3")} />
        </span>
      </button>
    </div>
  );
}

function PoiLegend() {
  const { pois } = useReplay();
  const range = useMemo(() => {
    if (!pois?.length) return null;
    const r = pois.map((p) => p.ratePerDay);
    return [Math.min(...r), Math.max(...r)] as const;
  }, [pois]);
  return (
    <div className="flex items-center gap-3 text-micro text-ink-2">
      <span aria-hidden className="size-1.5 rounded-full" style={{ background: rgba(POI_COLOR) }} />
      <span aria-hidden className="size-3 rounded-full" style={{ background: rgba(POI_COLOR) }} />
      <span>
        Area ∝ modelled deliveries/day
        {range ? (
          <span className="num whitespace-nowrap">
            {" "}
            ({range[0].toFixed(0)}–{range[1].toFixed(0)})
          </span>
        ) : null}
      </span>
    </div>
  );
}

export function LayersContent() {
  const { roads, bays, pois } = useReplay();
  const camera = useUi((s) => s.camera);
  const setCamera = useUi((s) => s.setCamera);
  return (
    <div>
      <Toggle id="roads" label="Road speed" loading={!roads}>
        <SpeedLegend />
      </Toggle>
      <Toggle id="bays" label="Kerb bays" loading={!bays}>
        <ul className="space-y-1">
          <Chip color={rgba(BAY_COLOR.legalEmpty)}>Loading bay, free</Chip>
          <Chip color={rgba(BAY_COLOR.legalOccupied)} raised>
            Loading bay in use (taller = more vehicles)
          </Chip>
          <Chip color={rgba(BAY_COLOR.noStopping)}>No-stopping kerb</Chip>
        </ul>
        <BusiestBays />
      </Toggle>
      <Toggle id="stops" label="Stopped vehicles now" loading={false}>
        <StopsLegend />
      </Toggle>
      <Toggle id="trips" label="Vehicle trails" loading={false}>
        <TripsLegend />
      </Toggle>
      <Toggle id="traffic" label="Background traffic" loading={false}>
        <TrafficLegend />
      </Toggle>
      <Toggle id="pois" label="Shops and businesses" loading={!pois}>
        <PoiLegend />
      </Toggle>
      <div className="border-t border-line px-4 py-3">
        <div className="mb-2 font-medium text-ink" id="camera-label">
          View
        </div>
        <div role="radiogroup" aria-labelledby="camera-label" className="grid grid-cols-3 gap-1 rounded-control bg-white/[0.04] p-1">
          {CAMERA_PRESETS.map((p) => (
            <button
              key={p.id}
              type="button"
              role="radio"
              aria-checked={camera === p.id}
              onClick={() => setCamera(p.id)}
              className={cn(
                "h-7 rounded-[6px] text-micro transition-colors",
                camera === p.id ? "bg-flow/20 text-ink shadow-[inset_0_0_0_1px_rgb(45_212_191_/_0.45)]" : "text-ink-2 hover:text-ink",
              )}
            >
              {p.label}
            </button>
          ))}
        </div>
        <p className="mt-2 text-micro text-ink-2">Building heights from OpenStreetMap tags; many are estimated. Basemap shading follows the simulated time of day.</p>
      </div>
      <LowPowerSwitch />
    </div>
  );
}
