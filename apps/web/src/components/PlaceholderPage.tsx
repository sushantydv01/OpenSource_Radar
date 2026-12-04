interface PlaceholderPageProps {
  title: string;
  routePath: string;
  summary: string;
  plannedEndpoint: string;
  plannedTables: readonly string[];
}

export function PlaceholderPage({
  title,
  routePath,
  summary,
  plannedEndpoint,
  plannedTables,
}: PlaceholderPageProps) {
  return (
    <section aria-labelledby="page-heading" className="space-y-6">
      <div className="space-y-2">
        <p className="font-mono text-xs font-medium uppercase tracking-wider text-slate-500">
          {routePath} · Phase 3.0 Structural Placeholder
        </p>
        <h1 id="page-heading" className="text-2xl font-semibold tracking-tight text-slate-900">
          {title}
        </h1>
        <p className="max-w-3xl text-sm leading-relaxed text-slate-600">{summary}</p>
      </div>

      <div className="rounded-lg border border-slate-200 bg-white p-5">
        <h2 className="text-sm font-semibold text-slate-900">Contract & Data Wiring Status</h2>
        <p className="mt-1 text-sm text-slate-600">
          Awaiting Phase 3.2–3.5 ingestion and Gold mart generation. No synthetic or hardcoded
          metrics are rendered.
        </p>
        <dl className="mt-4 grid gap-4 border-t border-slate-100 pt-4 text-sm sm:grid-cols-2">
          <div>
            <dt className="font-medium text-slate-700">Planned Data Endpoint</dt>
            <dd className="mt-1 font-mono text-xs text-slate-600">{plannedEndpoint}</dd>
          </div>
          <div>
            <dt className="font-medium text-slate-700">Canonical Gold/Silver Tables</dt>
            <dd className="mt-1 font-mono text-xs text-slate-600">{plannedTables.join(", ")}</dd>
          </div>
        </dl>
      </div>
    </section>
  );
}
