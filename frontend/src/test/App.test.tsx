import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { ParticleBackground } from "../components/ParticleBackground";
import { WriteBlockerIndicator } from "../components/WriteBlockerIndicator";
import { NAV_ITEMS } from "../layouts/AppShell";
import { AuthPage } from "../pages/AuthPage";
import { AuthProvider } from "../contexts/AuthContext";

describe("DFIR-NEXUS Frontend Components", () => {
  beforeEach(() => {
    globalThis.fetch = vi.fn().mockResolvedValue({
      ok: true,
      headers: new Headers({ "content-type": "application/json" }),
      json: async () => ({ needs_bootstrap: true, total_users: 0 }),
    }) as unknown as typeof fetch;
  });

  it("renders ParticleBackground canvas behind content without blocking interaction", () => {
    const { container } = render(<ParticleBackground />);
    const canvas = container.querySelector("canvas");
    expect(canvas).toBeInTheDocument();
    expect(canvas).toHaveClass("pointer-events-none");
  });

  it("exposes all 16 required navigation sections", () => {
    expect(NAV_ITEMS.length).toBe(16);
    const labels = NAV_ITEMS.map((i) => i.label);
    expect(labels).toContain("Overview Dashboard");
    expect(labels).toContain("Bulk Case Processing");
    expect(labels).toContain("Chain of Custody");
    expect(labels).toContain("Case Certificates");
    expect(labels).toContain("Learn & Simulation");
  });

  it("renders WriteBlockerIndicator states accurately", () => {
    const { rerender } = render(
      <WriteBlockerIndicator status="Green" label="Active" details="Read-only verified" />
    );
    expect(screen.getByText(/Write-Blocker: Green/i)).toBeInTheDocument();

    rerender(<WriteBlockerIndicator status="Red" label="Inactive" details="RW mount" />);
    expect(screen.getByText(/Write-Blocker: Red/i)).toBeInTheDocument();

    rerender(<WriteBlockerIndicator status="Unknown" label="Unverified" details="No probe" />);
    expect(screen.getByText(/Write-Blocker: Unknown/i)).toBeInTheDocument();
  });

  it("renders AuthPage bootstrap setup and certificate verifier", async () => {
    render(
      <MemoryRouter>
        <AuthProvider>
          <AuthPage />
        </AuthProvider>
      </MemoryRouter>
    );
    expect(await screen.findByText(/Initialize Platform Administrator/i)).toBeInTheDocument();
    expect(screen.getByText(/Case Certificate Verification/i)).toBeInTheDocument();
  });
});
