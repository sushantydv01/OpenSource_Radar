import { describe, expect, it } from "vitest";
import {
  API_VERSION,
  CANONICAL_SELECTION_CRITERIA,
  CANONICAL_SELECTION_SCENARIOS,
  SCHEMA_VERSION,
  makePackageSlug,
} from "@opensource-radar/contracts";
import { getWebConfig } from "@/lib/env";

describe("Shared contracts & env config", () => {
  it("matches canonical schema and API versions", () => {
    expect(API_VERSION).toBe("1.0.0");
    expect(SCHEMA_VERSION).toBe("1.0.0");
    expect(CANONICAL_SELECTION_CRITERIA).toEqual([
      "adoption_momentum",
      "maintenance_health",
      "security_posture",
      "dependency_hygiene",
      "license_clarity",
    ]);
    expect(CANONICAL_SELECTION_SCENARIOS).toEqual([
      "BALANCED",
      "SECURITY_FIRST",
      "ADOPTION_FIRST",
      "MAINTENANCE_FIRST",
      "ENTERPRISE_COMPLIANCE",
    ]);
  });

  it("canonicalizes scoped and PyPI package slugs identically to Python", () => {
    expect(makePackageSlug("@angular/core")).toBe("at-angular--core");
    expect(makePackageSlug("@nestjs/core")).toBe("at-nestjs--core");
    expect(makePackageSlug("SQLAlchemy")).toBe("sqlalchemy");
    expect(makePackageSlug("scikit-learn")).toBe("scikit-learn");
  });

  it("validates default static runtime configuration", () => {
    const cfg = getWebConfig();
    expect(cfg.apiMode).toBe("static");
    expect(cfg.apiBaseUrl).toBe("http://127.0.0.1:8000");
  });
});
