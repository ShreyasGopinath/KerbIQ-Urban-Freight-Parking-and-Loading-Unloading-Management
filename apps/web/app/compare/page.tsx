import { Suspense } from "react";
import { CompareScreen } from "@/components/compare/CompareScreen";

export default function ComparePage() {
  // useSearchParams needs a Suspense boundary (Cache Components).
  return (
    <Suspense fallback={<main className="h-dvh bg-ground" />}>
      <CompareScreen />
    </Suspense>
  );
}
