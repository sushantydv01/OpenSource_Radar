import { PlaceholderPage } from "@/components/PlaceholderPage";

export default function RepositoryExplorerPage() {
  return (
    <PlaceholderPage
      title="Repository Explorer"
      routePath="/repositories"
      summary="Search, filter, and inspect each validated package alongside its mapped GitHub repository, release cadence, license provenance, and T0+ forward trajectories."
      plannedEndpoint="/data/v1/packages/index.json (Static) · /api/v1/packages (FastAPI)"
      plannedTables={[
        "dim_package",
        "dim_repository",
        "fact_package_snapshot",
        "fact_repository_snapshot",
        "fact_package_release",
      ]}
    />
  );
}
