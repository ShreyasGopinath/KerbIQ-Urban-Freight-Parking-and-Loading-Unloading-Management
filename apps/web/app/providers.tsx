"use client";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MotionConfig } from "framer-motion";
import { useState, type ReactNode } from "react";
import { DemoController } from "@/components/demo/DemoController";
import { AuthGate } from "@/components/auth/AuthGate";
import { PaletteSync } from "@/components/shell/PaletteSync";
import { CopilotDock } from "@/components/copilot/CopilotDock";

export function Providers({ children }: { children: ReactNode }) {
  const [client] = useState(
    () =>
      new QueryClient({
        defaultOptions: {
          queries: { retry: 1, refetchOnWindowFocus: false },
        },
      }),
  );
  return (
    <QueryClientProvider client={client}>
      <MotionConfig reducedMotion="user">
        <PaletteSync />
        <AuthGate>
          {children}
          <DemoController />
          <CopilotDock />
        </AuthGate>
      </MotionConfig>
    </QueryClientProvider>
  );
}
