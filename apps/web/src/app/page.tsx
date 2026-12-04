import { PlaceholderPage } from "@/components/PlaceholderPage";

export default function MarketOverviewPage() {
  return (
    <PlaceholderPage
      title="Technology Market Overview"
      routePath="/"
      summary="Portfolio-wide health, ecosystem adoption leaders, active advisory exposure, and pipeline freshness across the 48 validated npm and PyPI packages."
      plannedEndpoint="/data/v1/overview.json (Static) · /api/v1/overview (FastAPI)"
      plannedTables={[
        "dim_package",
        "fact_package_snapshot",
        "fact_ecosystem_health_snapshot",
        "fact_dependency_risk_snapshot",
      ]}
    />
  );
}
