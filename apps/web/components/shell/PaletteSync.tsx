"use client";
/** Applies the persisted palette choice to CSS (html[data-palette]) and map colours. */
import { useEffect } from "react";
import { setPalette } from "@/lib/map/visual";
import { useUi } from "@/lib/store/ui";

export function PaletteSync() {
  const cvd = useUi((s) => s.cvdPalette);
  useEffect(() => {
    document.documentElement.dataset.palette = cvd ? "cvd" : "standard";
    setPalette(cvd ? "cvd" : "standard");
  }, [cvd]);
  return null;
}
