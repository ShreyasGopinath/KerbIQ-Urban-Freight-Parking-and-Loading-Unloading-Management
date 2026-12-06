"use client";
/** Mobile bottom sheet: tabs for Layers and Results, expands over the map. */
import { AnimatePresence, motion } from "framer-motion";
import { ChevronUp } from "lucide-react";
import { panelSpring } from "@/lib/motion";
import { useUi, type SheetTab } from "@/lib/store/ui";
import { cn } from "@/lib/utils";
import { KpiContent } from "./KpiContent";
import { LayersContent } from "./LayersContent";

const TABS: { id: SheetTab; label: string }[] = [
  { id: "kpis", label: "Results" },
  { id: "layers", label: "Layers" },
];

export function MobileSheet() {
  const open = useUi((s) => s.sheetOpen);
  const tab = useUi((s) => s.sheetTab);
  const setSheet = useUi((s) => s.setSheet);
  return (
    <div className="glass glass-strong pointer-events-auto overflow-hidden" data-testid="mobile-sheet">
      <div role="tablist" aria-label="Panels" className="flex items-center gap-1 p-1.5">
        {TABS.map((t) => (
          <button
            key={t.id}
            role="tab"
            type="button"
            id={`tab-${t.id}`}
            aria-selected={open && tab === t.id}
            aria-controls="sheet-panel"
            onClick={() => setSheet(!(open && tab === t.id), t.id)}
            className={cn(
              "h-9 flex-1 rounded-control text-ui font-medium transition-colors",
              open && tab === t.id ? "bg-flow/20 text-ink" : "text-ink-2 hover:text-ink",
            )}
          >
            {t.label}
          </button>
        ))}
        <button
          type="button"
          aria-label={open ? "Collapse panel" : "Expand panel"}
          onClick={() => setSheet(!open)}
          className="grid size-9 place-items-center rounded-control text-ink-2 hover:text-ink"
        >
          <ChevronUp className={cn("size-4 transition-transform", open && "rotate-180")} aria-hidden />
        </button>
      </div>
      <AnimatePresence initial={false}>
        {open ? (
          <motion.div
            key="sheet"
            id="sheet-panel"
            role="tabpanel"
            aria-labelledby={`tab-${tab}`}
            initial={{ height: 0, opacity: 0 }}
            animate={{ height: "auto", opacity: 1 }}
            exit={{ height: 0, opacity: 0 }}
            transition={panelSpring}
            className="max-h-[38vh] overflow-y-auto overscroll-contain border-t border-line pt-2"
          >
            {tab === "kpis" ? <KpiContent compact /> : <LayersContent />}
          </motion.div>
        ) : null}
      </AnimatePresence>
    </div>
  );
}
