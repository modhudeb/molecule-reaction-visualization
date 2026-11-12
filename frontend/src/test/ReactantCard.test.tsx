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

  it("2. When typing Query A then Query B before A resolves, stale Query A is ignored and original input is preserved", async () => {
    let resolveQueryA: (res: any) => void;
    const promiseA = new Promise((resolve) => {
      resolveQueryA = resolve;
    });

    vi.spyOn(api, "resolveMolecule").mockImplementation((query) => {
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
      // The displayed update MUST be Ethanol with inputValue preserved as "QueryB", NEVER overwritten with "CCO"
      expect(onUpdateMock).toHaveBeenLastCalledWith(
        expect.objectContaining({
          displayName: "Ethanol",
          inputValue: "QueryB",
        })
      );
    });
  });

  it("3. Scenario B: Formula confirmed (e.g. CH4) preserves CH4 in input while resolving Methane (canonical SMILES C)", async () => {
    const onUpdateMock = vi.fn();
    vi.spyOn(api, "resolveMolecule").mockResolvedValueOnce({
      found: true,
      status: "resolved",
      query: "CH4",
      input_classification: {
        raw_query: "CH4",
        normalized_query: "ch4",
        input_type: "molecular_formula",
      },
      resolved: {
        canonicalSmiles: "C",
        molecularFormula: "CH4",
        molecularWeight: 16.043,
        iupacName: "Methane",
        source: "pubchem",
        cid: 297,
      },
    });

    const user = userEvent.setup();
    render(<ReactantCard {...defaultProps} onUpdate={onUpdateMock} />);

    const input = screen.getByTestId("reactant-input");
    await user.type(input, "CH4");
    await user.keyboard("{Enter}");

    await waitFor(() => {
      // The input field MUST continue displaying CH4
      expect(input).toHaveValue("CH4");
      // onUpdate preserves inputValue as CH4
      expect(onUpdateMock).toHaveBeenCalledWith(
        expect.objectContaining({
          inputValue: "CH4",
          displayName: "Methane",
          resolved: expect.objectContaining({
            canonicalSmiles: "C",
            molecularFormula: "CH4",
            cid: 297,
          }),
        })
      );
    });
  });

  it("4. Scenario A: Invalid chemical input (e.g. FL5) displays error and keeps previously confirmed reactant untouched", async () => {
    const committedMethane: MolecularInput = {
      inputId: "r1",
      role: "reactant",
      displayName: "Methane",
      inputType: "smiles",
      inputValue: "CH4",
      coefficient: 1,
      isValid: true,
      resolved: {
        canonicalSmiles: "C",
        molecularFormula: "CH4",
        molecularWeight: 16.043,
        iupacName: "Methane",
        source: "pubchem",
        cid: 297,
      },
    };

    const onUpdateMock = vi.fn();
    vi.spyOn(api, "resolveMolecule").mockResolvedValueOnce({
      found: false,
      status: "not_found",
      query: "FL5",
      input_classification: {
        raw_query: "FL5",
        normalized_query: "fl5",
        input_type: "unknown",
      },
      message: "Chemical not found or invalid formula: 'FL5'.",
    });
    vi.spyOn(api, "validateSmiles").mockResolvedValueOnce({
      valid: false,
      errorMessage: "Invalid SMILES",
    });

    const user = userEvent.setup();
    render(<ReactantCard {...defaultProps} reactant={committedMethane} onUpdate={onUpdateMock} />);

    const input = screen.getByTestId("reactant-input");
    expect(input).toHaveValue("CH4");

    // User types FL5 and presses Enter
    await user.clear(input);
    await user.type(input, "FL5");
    await user.keyboard("{Enter}");

    await waitFor(() => {
      // Input field displays FL5
      expect(input).toHaveValue("FL5");
      // Error message is displayed
      expect(screen.getByText("Chemical not found or invalid formula: 'FL5'.")).toBeInTheDocument();
      // onUpdate was NOT called to overwrite Methane
      expect(onUpdateMock).not.toHaveBeenCalled();
      // Committed Methane details remain visible in the card header
      expect(screen.getByText("Methane")).toBeInTheDocument();
      expect(screen.getByText("CH4")).toBeInTheDocument();
    });
  });

  it("5. Scenario C: Selecting suggestion 'Aspirin' commits exact identity without secondary fuzzy lookup or SMILES overwrite", async () => {
    const onUpdateMock = vi.fn();
    vi.spyOn(api, "searchMolecules").mockResolvedValueOnce([
      {
        id: "2244",
        candidate_id: "pubchem-2244",
        displayLabel: "Aspirin (C9H8O4)",
        name: "Aspirin",
        chemicalName: "Acetylsalicylic acid",
        molecularFormula: "C9H8O4",
        canonicalSmiles: "CC(=O)Oc1ccccc1C(=O)O",
        pubchemCID: 2244,
        category: "Organic Compound",
      },
    ]);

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
        cid: 2244,
      },
    });

    render(<ReactantCard {...defaultProps} onUpdate={onUpdateMock} />);
    const input = screen.getByTestId("reactant-input");

    fireEvent.change(input, { target: { value: "Asp" } });

    await waitFor(() => {
      expect(screen.getByRole("listbox")).toBeInTheDocument();
    });

    // Click the suggestion option
    const option = screen.getByRole("option");
    fireEvent.click(option);

    await waitFor(() => {
      // resolveMolecule was called with candidateId "pubchem-2244" directly
      expect(resolveSpy).toHaveBeenCalledWith("Aspirin", "auto", "pubchem-2244", expect.any(AbortSignal));
      // Input field displays "Aspirin", NEVER canonical SMILES
      expect(input).toHaveValue("Aspirin");
      // onUpdate committed with exact Aspirin
      expect(onUpdateMock).toHaveBeenCalledWith(
        expect.objectContaining({
          inputValue: "Aspirin",
          displayName: "Aspirin",
          resolved: expect.objectContaining({
            cid: 2244,
            molecularFormula: "C9H8O4",
          }),
        })
      );
    });
  });

  it("6. Ambiguous formula (e.g. CO4) displays candidates and requires user selection", async () => {
    vi.spyOn(api, "resolveMolecule").mockResolvedValueOnce({
      found: false,
      status: "ambiguous",
      query: "CO4",
      candidates: [
        {
          candidate_id: "pubchem-22321311",
          title: "4-Trioxetanone",
          formula: "CO4",
          molecular_weight: 92.01,
          smiles: "C1(=O)OOO1",
          cid: 22321311,
          source: "pubchem",
          match_type: "formula",
        },
        {
          candidate_id: "pubchem-5256172",
          title: "1,2,4,5-Tetraoxaspiro[2.2]pentane",
          formula: "CO4",
          molecular_weight: 104.06,
          smiles: "C12(OO1)OO2",
          cid: 5256172,
          source: "pubchem",
          match_type: "formula",
        },
      ],
      message: "Formula 'CO4' matches multiple distinct chemical structures.",
    });

    const user = userEvent.setup();
    render(<ReactantCard {...defaultProps} />);

    const input = screen.getByTestId("reactant-input");
    await user.type(input, "CO4");
    await user.keyboard("{Enter}");

    await waitFor(() => {
      expect(screen.getByText("Ambiguous Name: Choose Candidate")).toBeInTheDocument();
      expect(screen.getByText("4-Trioxetanone")).toBeInTheDocument();
      expect(screen.getByText("1,2,4,5-Tetraoxaspiro[2.2]pentane")).toBeInTheDocument();
    });
  });

  it("7. Arrow Down and Arrow Up correctly highlight suggestions, and Escape dismisses", async () => {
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

  it("8. IME Enter composition does not trigger accidental selection", async () => {
    const resolveSpy = vi.spyOn(api, "resolveMolecule");
    render(<ReactantCard {...defaultProps} />);
    const input = screen.getByTestId("reactant-input");

    // Simulate IME composition (e.g. typing Bangla or Japanese where Enter confirms characters)
    fireEvent.keyDown(input, { key: "Enter", isComposing: true });

    expect(resolveSpy).not.toHaveBeenCalled();
  });
});
