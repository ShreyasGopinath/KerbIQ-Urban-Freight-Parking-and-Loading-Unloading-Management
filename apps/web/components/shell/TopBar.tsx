"use client";
import { SignOutButton } from "@/components/auth/SignOutButton";
import { CopilotButton } from "@/components/copilot/CopilotDock";
import type { ReactNode } from "react";
import { Glass } from "@/components/panels/Glass";
import { Logo } from "./Logo";
import { NavTabs } from "./NavTabs";

/** Floating top bar: logo, section tabs, then page-specific controls. */
export function TopBar({ children, right }: { children?: ReactNode; right?: ReactNode }) {
  return (
    <Glass
      from="top"
      role="banner"
      className="absolute top-gutter right-gutter left-gutter z-20 flex h-topbar items-center justify-between gap-3 px-3 sm:px-4"
    >
      <div className="flex min-w-0 items-center gap-3 lg:gap-5">
        <Logo />
        <NavTabs />
      </div>
      {children ? <div className="flex min-w-0 items-center gap-2">{children}</div> : null}
      <div className="flex shrink-0 items-center gap-2">
        <CopilotButton />
        <SignOutButton />
        {right ?? null}
      </div>
    </Glass>
  );
}
