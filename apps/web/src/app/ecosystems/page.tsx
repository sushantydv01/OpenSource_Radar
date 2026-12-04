import { PlaceholderPage } from "@/components/PlaceholderPage";

export default function EcosystemHealthPage() {
  return (
    <PlaceholderPage
      title="Ecosystem Health"
      routePath="/ecosystems"
      summary="Side-by-side structural health, release hygiene, license normalization, OpenSSF Scorecard coverage, and download distributions across npm and PyPI."
      plannedEndpoint="/data/v1/ecosystems/health.json (Static) · /api/v1/ecosystems/health (FastAPI)"
      plannedTables={[
        "dim_ecosystem",
        "fact_ecosystem_health_snapshot",
        "fact_package_snapshot",
        "fact_repository_snapshot",
      ]}
    />
  );
}
