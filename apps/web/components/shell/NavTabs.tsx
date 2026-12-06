"use client";
/**
 * Section navigation. Leaving the Policy Lab with unsaved builder edits does
 * not navigate immediately: an inline banner asks to leave or stay (never a
 * blocking dialog).
 */
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useLab } from "@/lib/store/lab";
import { cn } from "@/lib/utils";

export const SECTIONS = [
  { href: "/", label: "Replay" },
  { href: "/lab", label: "Policy Lab" },
  { href: "/compare", label: "Compare" },
  { href: "/pareto", label: "Pareto" },
  { href: "/report", label: "Report" },
  { href: "/demo", label: "Demo" },
  { href: "/about", label: "About" },
] as const;

export function useGuardedNav() {
  const router = useRouter();
  const pathname = usePathname();
  const dirty = useLab((s) => s.dirty);
  const hold = useLab((s) => s.hold);
  return (href: string, e?: { preventDefault: () => void }) => {
    if (pathname === "/lab" && dirty && href !== "/lab") {
      e?.preventDefault();
      hold(href);
      return;
    }
    if (!e) router.push(href);
  };
}

export function NavTabs() {
  const pathname = usePathname();
  const go = useGuardedNav();
  const router = useRouter();
  return (
    <nav aria-label="Sections" className="min-w-0">
      <ul className="hidden items-center gap-0.5 rounded-control bg-white/[0.04] p-0.5 md:flex">
        {SECTIONS.map((s) => {
          const active = s.href === "/" ? pathname === "/" : pathname.startsWith(s.href);
          return (
            <li key={s.href}>
              <Link
                href={s.href}
                aria-current={active ? "page" : undefined}
                onClick={(e) => go(s.href, e)}
                data-testid={`nav-${s.label.toLowerCase().replace(" ", "-")}`}
                className={cn(
                  "block rounded-[6px] px-2.5 py-1.5 text-ui whitespace-nowrap transition-colors",
                  active ? "bg-flow/20 text-ink shadow-[inset_0_0_0_1px_rgb(45_212_191_/_0.4)]" : "text-ink-2 hover:text-ink",
                )}
              >
                {s.label}
              </Link>
            </li>
          );
        })}
      </ul>
      <label className="md:hidden">
        <span className="sr-only">Section</span>
        <select
          value={SECTIONS.find((s) => (s.href === "/" ? pathname === "/" : pathname.startsWith(s.href)))?.href ?? "/"}
          onChange={(e) => {
            const href = e.target.value;
            if (pathname === "/lab" && useLab.getState().dirty) useLab.getState().hold(href);
            else router.push(href);
          }}
          className="h-9 rounded-control border border-line bg-white/[0.04] px-2 text-ui text-ink"
        >
          {SECTIONS.map((s) => (
            <option key={s.href} value={s.href} className="bg-ground-2">
              {s.label}
            </option>
          ))}
        </select>
      </label>
    </nav>
  );
}
