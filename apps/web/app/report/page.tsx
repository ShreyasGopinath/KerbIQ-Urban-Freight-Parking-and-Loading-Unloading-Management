import { Suspense } from "react";
import { ImpactReport } from "@/components/report/ImpactReport";

export default function ReportPage() {
  return (
    <Suspense fallback={<main className="h-dvh bg-ground" />}>
      <ImpactReport />
    </Suspense>
  );
}
