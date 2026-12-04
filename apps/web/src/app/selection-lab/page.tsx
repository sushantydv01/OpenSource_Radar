import { PlaceholderPage } from "@/components/PlaceholderPage";

export default function TechnologySelectionLabPage() {
  return (
    <PlaceholderPage
      title="Technology Selection Lab"
      routePath="/selection-lab"
      summary="Deterministic multi-criteria decision analysis (MCDA) with configurable weights, hard gates, and sensitivity curves over Gold evaluation matrices."
      plannedEndpoint="/data/v1/selection/lab.json (Static) · /api/v1/selection/evaluate (FastAPI)"
      plannedTables={[
        "dim_selection_criteria",
        "dim_selection_scenario",
        "fact_selection_evaluation",
      ]}
    />
  );
}
