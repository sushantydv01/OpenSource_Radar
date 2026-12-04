import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { AppShell } from "@/components/AppShell";
import { NAV_ROUTES } from "@/lib/routes";
import MarketOverviewPage from "@/app/page";

describe("AppShell and 7-route placeholder baseline", () => {
  it("renders navigation links for all 7 required routes", () => {
    render(
      <AppShell>
        <MarketOverviewPage />
      </AppShell>,
    );

    expect(NAV_ROUTES).toHaveLength(7);
    for (const route of NAV_ROUTES) {
      expect(screen.getByRole("link", { name: route.shortLabel })).toHaveAttribute(
        "href",
        route.href,
      );
    }
    expect(screen.getByRole("heading", { name: "Technology Market Overview" })).toBeInTheDocument();
  });
});
