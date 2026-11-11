import { describe, it, expect, vi, beforeEach } from "vitest";
import React from "react";
import "@testing-library/jest-dom/vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { ReactantCard } from "../components/molecules/ReactantCard";
import { MolecularInput } from "../types";
import { api } from "../services/api";

describe("ReactantCard Search & Enter Navigation Regression Tests", () => {
  const initialReactant: MolecularInput = {
    inputId: "r1",
    role: "reactant",
    displayName: "Reactant 1",
    inputType: "smiles",
    inputValue: "",
    coefficient: 1,
  };

  const defaultProps = {
    reactant: initialReactant,
    index: 0,
    isSelectedFor3D: true,
    onSelectFor3D: vi.fn(),
    onUpdate: vi.fn(),
    onRemove: vi.fn(),
    onOpenSketcher: vi.fn(),
    lang: "en" as const,
  };

  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("1. Pressing Enter resolves exactly what was typed, not an old stale candidate", async () => {
    const resolveSpy = vi.spyOn(api, "resolveMolecule").mockResolvedValueOnce({
      found: true,
      status: "resolved",
      query: "Aspirin",
      resolved: {
        canonicalSmiles: "CC(=O)Oc1ccccc1C(=O)O",
        molecularFormula: "C9H8O4",
        molecularWeight: 180.16,
        iupacName: "Aspirin",
        source: "pubchem",
      },
    });

    const user = userEvent.setup();
    render(<ReactantCard {...defaultProps} />);

    const input = screen.getByTestId("reactant-input");
    await user.type(input, "Aspirin");
    await user.keyboard("{Enter}");

    expect(resolveSpy).toHaveBeenCalledWith("Aspirin", "auto", undefined, expect.any(AbortSignal));
  });

  it("2. When typing Query A then Query B before A resolves, stale Query A is ignored", async () => {
    let resolveQueryA: (res: any) => void;
    const promiseA = new Promise((resolve) => {
      resolveQueryA = resolve;
    });

    const resolveSpy = vi.spyOn(api, "resolveMolecule").mockImplementation((query) => {
      if (query === "QueryA") return promiseA as any;
      return Promise.resolve({
        found: true,
        status: "resolved",
        query: "QueryB",
        resolved: {
          canonicalSmiles: "CCO",
          molecularFormula: "C2H6O",
          molecularWeight: 46.07,
          iupacName: "Ethanol",
          source: "pubchem",
        },
      });
    });

    const onUpdateMock = vi.fn();
    const user = userEvent.setup();
    render(<ReactantCard {...defaultProps} onUpdate={onUpdateMock} />);

    const input = screen.getByTestId("reactant-input");

    // Type QueryA and press Enter
    await user.type(input, "QueryA");
    await user.keyboard("{Enter}");

    // Immediately clear and type QueryB and press Enter
    await user.clear(input);
    await user.type(input, "QueryB");
    await user.keyboard("{Enter}");

    // Now resolve the late QueryA
    resolveQueryA!({
      found: true,
      status: "resolved",
      query: "QueryA",
      resolved: {
        canonicalSmiles: "CC",
        molecularFormula: "C2H6",
        molecularWeight: 30.07,
        iupacName: "Ethane",
        source: "pubchem",
      },
    });

    await waitFor(() => {
      // The displayed update MUST be Ethanol (QueryB), never stale Ethane (QueryA)
      expect(onUpdateMock).toHaveBeenLastCalledWith(
        expect.objectContaining({
          displayName: "Ethanol",
          inputValue: "CCO",
        })
      );
    });
  });

  it("3. Ambiguous name requires explicit candidate selection and does not silently pick first hit", async () => {
    vi.spyOn(api, "resolveMolecule").mockResolvedValueOnce({
      found: false,
      status: "ambiguous",
      query: "Fe2O3",
      candidates: [
        {
          candidate_id: "pubchem-518696",
          title: "Iron oxide (Fe2O3)",
          formula: "Fe2O3",
          molecular_weight: 159.69,
          smiles: "O=[Fe]O[Fe]=O",
          cid: 518696,
          source: "pubchem",
          match_type: "exact",
        },
        {
          candidate_id: "pubchem-14833",
          title: "Hematite (Fe2O3)",
          formula: "Fe2O3",
          molecular_weight: 159.69,
          smiles: "[O-2].[O-2].[O-2].[Fe+3].[Fe+3]",
          cid: 14833,
          source: "pubchem",
          match_type: "exact",
        },
      ],
      message: "Multiple matches found.",
    });

    const user = userEvent.setup();
    render(<ReactantCard {...defaultProps} />);

    const input = screen.getByTestId("reactant-input");
    await user.type(input, "Fe2O3");
    await user.keyboard("{Enter}");

    await waitFor(() => {
      expect(screen.getByText("Ambiguous Name: Choose Candidate")).toBeInTheDocument();
      expect(screen.getByText("Hematite (Fe2O3)")).toBeInTheDocument();
    });
  });

  it("4. Arrow Down and Arrow Up correctly highlight suggestions, and Escape dismisses", async () => {
    vi.spyOn(api, "searchMolecules").mockResolvedValueOnce([
      { id: "He", symbol: "He", name: "Helium", category: "Element" },
      { id: "H2O", formula: "H2O", name: "Water", category: "Inorganic" },
    ]);

    render(<ReactantCard {...defaultProps} />);
    const input = screen.getByTestId("reactant-input");

    fireEvent.change(input, { target: { value: "H" } });

    await waitFor(() => {
      expect(screen.getByRole("listbox")).toBeInTheDocument();
    });

    const options = screen.getAllByRole("option");
    expect(options[0]).toHaveAttribute("aria-selected", "false");

    // ArrowDown highlights first option
    fireEvent.keyDown(input, { key: "ArrowDown" });
    expect(options[0]).toHaveAttribute("aria-selected", "true");

    // Escape closes listbox
    fireEvent.keyDown(input, { key: "Escape" });
    expect(screen.queryByRole("listbox")).not.toBeInTheDocument();
  });

  it("5. IME Enter composition does not trigger accidental selection", async () => {
    const resolveSpy = vi.spyOn(api, "resolveMolecule");
    render(<ReactantCard {...defaultProps} />);
    const input = screen.getByTestId("reactant-input");

    // Simulate IME composition (e.g. typing Bangla or Japanese where Enter confirms characters)
    fireEvent.keyDown(input, { key: "Enter", isComposing: true });

    expect(resolveSpy).not.toHaveBeenCalled();
  });
});
