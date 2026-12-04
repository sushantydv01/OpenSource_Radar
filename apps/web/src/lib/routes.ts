export interface NavRoute {
  href: string;
  label: string;
  shortLabel: string;
}

export const NAV_ROUTES: readonly NavRoute[] = [
  { href: "/", label: "Technology Market Overview", shortLabel: "Overview" },
  { href: "/repositories", label: "Repository Explorer", shortLabel: "Repositories" },
  { href: "/ecosystems", label: "Ecosystem Health", shortLabel: "Ecosystems" },
  { href: "/dependencies", label: "Dependency Intelligence", shortLabel: "Dependencies" },
  { href: "/benchmarks", label: "Technology Benchmarking", shortLabel: "Benchmarks" },
  { href: "/selection-lab", label: "Technology Selection Lab", shortLabel: "Selection Lab" },
  { href: "/research", label: "Data & Research", shortLabel: "Data & Research" },
] as const;
