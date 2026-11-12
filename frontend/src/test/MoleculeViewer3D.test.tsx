import { describe, it, expect, vi, beforeEach } from "vitest";
import React from "react";
import "@testing-library/jest-dom/vitest";
import { render, screen, fireEvent } from "@testing-library/react";
import { MoleculeViewer3D } from "../components/molecules/MoleculeViewer3D";
import { MolecularStructurePayload } from "../types";

describe("MoleculeViewer3D Enhancements & Pan Controls Tests", () => {
  const sample3DStructure: MolecularStructurePayload = {
    structureId: "struct-1",
    format: "json-atoms-bonds",
    atoms: [
      { atomId: "a1", element: "C", x: 0.0, y: 0.0, z: 0.0 },
      { atomId: "a2", element: "H", x: 1.09, y: 0.0, z: 0.0 },
      { atomId: "a3", element: "H", x: -0.36, y: 1.02, z: 0.0 },
      { atomId: "a4", element: "H", x: -0.36, y: -0.51, z: 0.89 },
      { atomId: "a5", element: "H", x: -0.36, y: -0.51, z: -0.89 },
    ],
    bonds: [
      { bondId: "b1-2", atomId1: "a1", atomId2: "a2", order: 1.0 },
      { bondId: "b1-3", atomId1: "a1", atomId2: "a3", order: 1.0 },
      { bondId: "b1-4", atomId1: "a1", atomId2: "a4", order: 1.0 },
      { bondId: "b1-5", atomId1: "a1", atomId2: "a5", order: 1.0 },
    ],
    canonicalSmiles: "C",
    formula: "CH4",
    molecularWeight: 16.04,
    coordinateUnits: "angstrom",
    provenance: {
      source: "pubchem",
      createdAt: "2026-11-11T00:00:00Z",
      geometry_status: "database_computed_3d",
    },
  };

  const sample2DOnlyStructure: MolecularStructurePayload = {
    structureId: "struct-2d",
    format: "json-atoms-bonds",
    atoms: [
      { atomId: "a1", element: "C", x: -1.2, y: -0.2, z: 0.0 },
      { atomId: "a2", element: "C", x: 0.0, y: 0.5, z: 0.0 },
      { atomId: "a3", element: "O", x: 1.2, y: -0.2, z: 0.0 },
    ],
    bonds: [
      { bondId: "b1-2", atomId1: "a1", atomId2: "a2", order: 1.0 },
      { bondId: "b2-3", atomId1: "a2", atomId2: "a3", order: 1.0 },
    ],
    canonicalSmiles: "CCO",
    formula: "C2H6O",
    molecularWeight: 46.07,
    coordinateUnits: "angstrom",
    is2dOnly: true,
    svg2d: '<svg viewBox="0 0 400 300"><circle cx="100" cy="100" r="10"/></svg>',
    provenance: {
      source: "rdkit",
      createdAt: "2026-11-11T00:00:00Z",
      geometry_status: "2d_depicted",
    },
    validation: {
      identity_resolved: true,
      coordinates_finite: true,
      stereochemistry_checked: true,
      warnings: ["3D structure unavailable — displaying 2D chemical structure."],
    },
  };

  it("1. SpaceFill view is removed and Chemical Structure view option is present", () => {
    render(<MoleculeViewer3D structure={sample3DStructure} />);

    // Spacefill option must NOT exist in the view selector
    expect(screen.queryByText("Spacefill")).not.toBeInTheDocument();
    expect(screen.queryByTestId("representation-mode-spacefill")).not.toBeInTheDocument();

    // Chemical Structure option must be present
    expect(screen.getByTestId("representation-mode-2d-structure")).toBeInTheDocument();
    expect(screen.getByText("Chemical Structure")).toBeInTheDocument();
  });

  it("2. Clicking Chemical Structure displays the 2D chemical structure view", () => {
    render(<MoleculeViewer3D structure={sample3DStructure} />);

    const chemStructureBtn = screen.getByTestId("representation-mode-2d-structure");
    fireEvent.click(chemStructureBtn);

    expect(screen.getByTestId("chemical-structure-2d-view")).toBeInTheDocument();
    expect(screen.getAllByText("CH4").length).toBeGreaterThanOrEqual(1);
  });

  it("3. When is2dOnly is true, status indicator shows '2D Chemical Structure' and displays notice banner with Retry button", () => {
    const onRetryMock = vi.fn();
    render(
      <MoleculeViewer3D
        structure={sample2DOnlyStructure}
        onRetry3D={onRetryMock}
      />
    );

    // Automatic 2D structure view is activated
    expect(screen.getByTestId("chemical-structure-2d-view")).toBeInTheDocument();

    // 2D Notice Banner is displayed
    expect(screen.getByTestId("notice-2d-only")).toBeInTheDocument();
    expect(
      screen.getByText("3D structure unavailable — displaying 2D chemical structure.")
    ).toBeInTheDocument();

    // Status indicator shows 2D Chemical Structure
    expect(screen.getByTestId("status-indicator-2d-available")).toBeInTheDocument();

    // Clicking Retry 3D triggers onRetry3D
    const retryBtn = screen.getByText("Retry 3D");
    fireEvent.click(retryBtn);
    expect(onRetryMock).toHaveBeenCalledTimes(1);
  });

  it("4. Status indicator displays '3D: Database (PubChem)' for PubChem 3D structures", () => {
    render(<MoleculeViewer3D structure={sample3DStructure} />);

    expect(screen.getByTestId("status-indicator-3d-available")).toBeInTheDocument();
    expect(screen.getByText("3D: Database (PubChem)")).toBeInTheDocument();
  });

  it("5. Status indicator displays locally generated source for RDKit/OpenBabel 3D structures", () => {
    const generatedStruct: MolecularStructurePayload = {
      ...sample3DStructure,
      provenance: {
        source: "rdkit",
        createdAt: "2026-11-11T00:00:00Z",
        geometry_status: "locally_generated_conformer",
      },
    };
    render(<MoleculeViewer3D structure={generatedStruct} />);

    expect(screen.getByTestId("status-indicator-3d-generated")).toBeInTheDocument();
    expect(screen.getByText("3D: RDKIT")).toBeInTheDocument();
  });

  it("6. Status indicator displays 'Identity Unresolved' when no structure is loaded", () => {
    render(<MoleculeViewer3D structure={null} />);

    expect(screen.getByTestId("status-indicator-identity-unresolved")).toBeInTheDocument();
    expect(screen.getByText("Identity Unresolved")).toBeInTheDocument();
  });

  it("7. Floating pan control widget is rendered with directional buttons and interactive puck", () => {
    render(<MoleculeViewer3D structure={sample3DStructure} />);

    const panWidget = screen.getByTestId("floating-pan-control");
    expect(panWidget).toBeInTheDocument();

    const upBtn = screen.getByTestId("pan-up-button");
    const downBtn = screen.getByTestId("pan-down-button");
    const leftBtn = screen.getByTestId("pan-left-button");
    const rightBtn = screen.getByTestId("pan-right-button");
    const dragPuck = screen.getByTestId("pan-drag-puck");

    expect(upBtn).toBeInTheDocument();
    expect(downBtn).toBeInTheDocument();
    expect(leftBtn).toBeInTheDocument();
    expect(rightBtn).toBeInTheDocument();
    expect(dragPuck).toBeInTheDocument();

    // Clicking directional buttons executes pan actions without errors
    fireEvent.click(upBtn);
    fireEvent.click(downBtn);
    fireEvent.click(leftBtn);
    fireEvent.click(rightBtn);

    // Pointer events on pan puck
    fireEvent.pointerDown(dragPuck, { clientX: 100, clientY: 100 });
    fireEvent.pointerMove(dragPuck, { clientX: 110, clientY: 120 });
    fireEvent.pointerUp(dragPuck);
  });

  it("8. 2D Chemical Structure mode includes interactive zoom in/out controls and responds to reset", () => {
    render(<MoleculeViewer3D structure={sample2DOnlyStructure} />);

    // In 2D mode, zoom buttons and level indicator should be visible
    const zoomInBtn = screen.getByTestId("zoom-in-2d-button");
    const zoomOutBtn = screen.getByTestId("zoom-out-2d-button");
    const zoomIndicator = screen.getByTestId("zoom-level-2d-indicator");

    expect(zoomInBtn).toBeInTheDocument();
    expect(zoomOutBtn).toBeInTheDocument();
    expect(zoomIndicator).toHaveTextContent("100%");

    // Click Zoom In
    fireEvent.click(zoomInBtn);
    expect(zoomIndicator).toHaveTextContent("120%");

    // Click Zoom Out twice
    fireEvent.click(zoomOutBtn);
    expect(zoomIndicator).toHaveTextContent("100%");
    fireEvent.click(zoomOutBtn);
    expect(zoomIndicator).toHaveTextContent("80%");

    // Reset camera resets 2D zoom to 100%
    const resetBtn = screen.getByTestId("reset-view-button");
    fireEvent.click(resetBtn);
    expect(zoomIndicator).toHaveTextContent("100%");
  });
});
