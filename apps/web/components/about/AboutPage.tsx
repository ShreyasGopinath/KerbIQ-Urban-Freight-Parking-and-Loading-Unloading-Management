/**
 * About, data attribution and open-source licences. Library rows come from
 * lib/about/licenses.json, generated from installed package metadata by
 * scripts/gen_licenses.py (never typed by hand).
 */
import Link from "next/link";
import { TopBar } from "@/components/shell/TopBar";
import LICENSES from "@/lib/about/licenses.json";

type Pkg = { name: string; version: string; license: string; url: string };

function PkgTable({ title, rows }: { title: string; rows: Pkg[] }) {
  return (
    <section aria-labelledby={`h-${title}`}>
      <h3 id={`h-${title}`} className="mb-1 font-medium text-ink">{title}</h3>
      <table className="w-full text-micro">
        <thead>
          <tr className="text-left text-ink-2"><th className="py-1 font-normal">Package</th><th className="font-normal">Version</th><th className="font-normal">Licence</th></tr>
        </thead>
        <tbody>
          {rows.map((p) => (
            <tr key={p.name} className="border-t border-line">
              <td className="py-1 pr-2">{p.url.startsWith("http") ? <a href={p.url} className="text-ink underline decoration-line-strong hover:decoration-flow" rel="noreferrer" target="_blank">{p.name}</a> : <span className="text-ink">{p.name}</span>}</td>
              <td className="num pr-2 text-ink-2">{p.version}</td>
              <td className="text-ink-2">{p.license}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}

export function AboutPage() {
  return (
    <main id="main" tabIndex={-1} className="relative h-dvh overflow-y-auto bg-ground" data-testid="about">
      <TopBar />
      <article className="mx-auto max-w-[880px] space-y-8 px-gutter pt-[calc(var(--spacing-topbar)+var(--spacing-gutter)*2.5)] pb-6 text-ui text-ink-2">
        <header>
          <h1 className="text-xl font-semibold tracking-tight text-ink">About KerbIQ</h1>
          <p className="mt-1">
            A digital twin and policy lab for urban freight kerb management on Commercial Street, Shivajinagar,
            Bengaluru: a mesoscopic agent-based simulation of delivery vehicles, parking choice, lane blockage,
            congestion and emissions, with a policy optimiser and an AI Copilot that explains only computed results.
            Results compare policies in a simulated weekday; they are not forecasts (see the Impact Report&apos;s limitations).
          </p>
        </header>

        <section aria-labelledby="h-data" className="space-y-2" data-testid="attribution">
          <h2 id="h-data" className="text-base font-semibold text-ink">Data and map attribution</h2>
          <ul className="list-disc space-y-1 pl-5">
            <li>
              Street network, buildings and points of interest: © <a className="text-ink underline" href="https://www.openstreetmap.org/copyright" target="_blank" rel="noreferrer">OpenStreetMap contributors</a>,
              available under the Open Database License (ODbL 1.0).
            </li>
            <li>
              Basemap: <a className="text-ink underline" href="https://openfreemap.org" target="_blank" rel="noreferrer">OpenFreeMap</a> vector tiles
              using the <a className="text-ink underline" href="https://openmaptiles.org" target="_blank" rel="noreferrer">OpenMapTiles</a> schema (© OpenMapTiles), built from OpenStreetMap data.
              The offline study-area tiles bundled with the demo come from the same source.
            </li>
            <li>Network extraction with OSMnx (Boeing, 2017+). Demand, dwell and cost parameters are documented, with sources or ASSUMPTION flags, in config/params.yaml and docs/parameters.md.</li>
            <li>AI Copilot answers come from a third-party language model chosen by the operator (shown in the Copilot header); every number it writes is checked against simulation output.</li>
          </ul>
        </section>

        <section aria-labelledby="h-libs" className="space-y-4" data-testid="licences">
          <h2 id="h-libs" className="text-base font-semibold text-ink">Open-source software</h2>
          <p>Direct dependencies with their licences, generated from installed package metadata. Their own dependencies carry further licences listed in each project.</p>
          <div className="grid gap-6 md:grid-cols-2">
            <PkgTable title="Simulation and API (Python)" rows={LICENSES.python} />
            <PkgTable title="Web app (TypeScript)" rows={LICENSES.web} />
          </div>
        </section>

        <footer className="border-t border-line pt-3 text-micro">
          KerbIQ · map data © OpenStreetMap contributors (ODbL) · basemap © OpenMapTiles, OpenFreeMap ·{" "}
          <Link href="/" className="underline hover:text-ink">Back to the map</Link>
        </footer>
      </article>
    </main>
  );
}
