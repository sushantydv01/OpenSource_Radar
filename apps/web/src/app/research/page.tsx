import { PlaceholderPage } from "@/components/PlaceholderPage";

export default function DataAndResearchPage() {
  return (
    <PlaceholderPage
      title="Data & Research"
      routePath="/research"
      summary="Data quality checks, Category 1–4 historical lineage boundaries, source licensing attribution, 48-package cohort audit, and downloadable Gold/Excel artifacts."
      plannedEndpoint="/data/v1/research/quality.json (Static) · /api/v1/research/quality (FastAPI)"
      plannedTables={[
        "dim_data_source",
        "dim_ingestion_run",
        "fact_data_quality_result",
        "dim_package",
      ]}
    />
  );
}
