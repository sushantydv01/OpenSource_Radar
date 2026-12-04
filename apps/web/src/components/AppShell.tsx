import Link from "next/link";
import type { ReactNode } from "react";
import { SCHEMA_VERSION } from "@opensource-radar/contracts";
import { NAV_ROUTES } from "@/lib/routes";

interface AppShellProps {
  children: ReactNode;
}

export function AppShell({ children }: AppShellProps) {
  return (
    <div className="flex min-h-screen flex-col">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-7xl flex-col gap-3 px-4 py-4 sm:px-6 lg:flex-row lg:items-center lg:justify-between">
          <div className="flex items-baseline gap-3">
            <Link href="/" className="text-lg font-semibold tracking-tight text-slate-900">
              OpenSource Radar
            </Link>
            <span className="rounded border border-slate-200 bg-slate-50 px-2 py-0.5 text-xs font-medium text-slate-600">
              Schema v{SCHEMA_VERSION}
            </span>
          </div>

          <nav aria-label="Primary navigation" className="flex flex-wrap gap-1.5">
            {NAV_ROUTES.map((route) => (
              <Link
                key={route.href}
                href={route.href}
                className="rounded-md px-2.5 py-1.5 text-sm font-medium text-slate-700 transition-colors hover:bg-slate-100 hover:text-slate-950 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-slate-900"
              >
                {route.shortLabel}
              </Link>
            ))}
          </nav>
        </div>
      </header>

      <main className="mx-auto w-full max-w-7xl flex-1 px-4 py-8 sm:px-6">{children}</main>

      <footer className="border-t border-slate-200 bg-white">
        <div className="mx-auto flex max-w-7xl flex-col gap-2 px-4 py-4 text-xs text-slate-600 sm:flex-row sm:items-center sm:justify-between sm:px-6">
          <p>
            OpenSource Radar — Phase 3.0 Foundation Scaffold (Zero AI/LLM, Read-Only Public
            Architecture).
          </p>
          <p>Data attribution: deps.dev (CC-BY 4.0) · OSV.dev (CC-BY 4.0 / Apache-2.0) · npm · PyPI · GitHub</p>
        </div>
      </footer>
    </div>
  );
}
