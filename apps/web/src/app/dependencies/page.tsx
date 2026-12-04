import { PlaceholderPage } from "@/components/PlaceholderPage";

export default function DependencyIntelligencePage() {
  return (
    <PlaceholderPage
      title="Dependency Intelligence"
      routePath="/dependencies"
      summary="Bounded depth-2 dependency blast radius, declared vs. resolved lag tracking, and alias-clustered OSV.dev active vs. historical security exposure."
      plannedEndpoint="/data/v1/dependencies/index.json (Static) · /api/v1/dependencies (FastAPI)"
      plannedTables={[
        "fact_dependency_graph_snapshot",
        "fact_resolved_dependency_edge",
        "fact_dependency_declaration",
        "bridge_package_advisory",
        "dim_vulnerability",
      ]}
    />
  );
}
