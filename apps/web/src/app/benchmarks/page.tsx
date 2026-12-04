import { PlaceholderPage } from "@/components/PlaceholderPage";

export default function TechnologyBenchmarkingPage() {
  return (
    <PlaceholderPage
      title="Technology Benchmarking"
      routePath="/benchmarks"
      summary="Within-category peer comparisons across 11 ecosystem-pure benchmark groups with mid-rank percentiles and explicit data-completeness confidence."
      plannedEndpoint="/data/v1/benchmarks.json (Static) · /api/v1/benchmarks (FastAPI)"
      plannedTables={[
        "dim_benchmark_group",
        "fact_benchmark_ranking_snapshot",
        "fact_package_snapshot",
        "fact_dependency_risk_snapshot",
      ]}
    />
  );
}
