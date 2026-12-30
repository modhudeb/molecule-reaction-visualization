import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import React from "react";
import { PresetSelector, PRESET_REACTIONS } from "../components/reaction/PresetSelector";
import { api } from "../services/api";

describe("Benchmark Demo Reactions Audit & Integrity Tests", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("1. Verifies that all 3 benchmark demo reactions are defined with authentic metadata", () => {
    expect(PRESET_REACTIONS).toHaveLength(3);

    const [dielsAlder, fischer, sn2] = PRESET_REACTIONS;

    // Diels-Alder Addition
    expect(dielsAlder.id).toBe("diels-alder");
    expect(dielsAlder.reactants).toHaveLength(2);
    expect(dielsAlder.reactants[0].name).toBe("Cyclopentadiene");
    expect(dielsAlder.reactants[0].smiles).toBe("C1=CCC=C1");
    expect(dielsAlder.reactants[0].formula).toBe("C5H6");
    expect(dielsAlder.reactants[0].cid).toBe(7612);
    expect(dielsAlder.reactants[1].name).toBe("Maleic Anhydride");
    expect(dielsAlder.reactants[1].smiles).toBe("O=C1C=CC(=O)O1");
    expect(dielsAlder.reactants[1].formula).toBe("C4H2O3");
    expect(dielsAlder.reactants[1].cid).toBe(7923);

    // Fischer Esterification
    expect(fischer.id).toBe("fischer-esterification");
    expect(fischer.reactants).toHaveLength(2);
    expect(fischer.reactants[0].name).toBe("Acetic Acid");
    expect(fischer.reactants[0].smiles).toBe("CC(=O)O");
    expect(fischer.reactants[0].formula).toBe("C2H4O2");
    expect(fischer.reactants[0].cid).toBe(176);
    expect(fischer.reactants[1].name).toBe("Ethanol");
    expect(fischer.reactants[1].smiles).toBe("CCO");
    expect(fischer.reactants[1].formula).toBe("C2H6O");
    expect(fischer.reactants[1].cid).toBe(702);

    // SN2 Substitution
    expect(sn2.id).toBe("sn2-substitution");
    expect(sn2.reactants).toHaveLength(2);
    expect(sn2.reactants[0].name).toBe("Bromomethane");
    expect(sn2.reactants[0].smiles).toBe("CBr");
    expect(sn2.reactants[0].formula).toBe("CH3Br");
    expect(sn2.reactants[0].cid).toBe(6323);
    expect(sn2.reactants[1].name).toBe("Hydroxide");
    expect(sn2.reactants[1].smiles).toBe("[OH-]");
    expect(sn2.reactants[1].formula).toBe("HO-");
    expect(sn2.reactants[1].cid).toBe(961);
  });

  it("2. PresetSelector renders all 3 benchmarks and handles click selection", () => {
    const onSelectMock = vi.fn();
    const onSelectCustomMock = vi.fn();
    render(
      <PresetSelector
        onSelectPreset={onSelectMock}
        onSelectCustom={onSelectCustomMock}
        activePresetId="diels-alder"
        lang="en"
      />
    );

    expect(screen.getByText("Custom")).toBeInTheDocument();
    expect(screen.getByText("Diels-Alder Addition")).toBeInTheDocument();
    expect(screen.getByText("Fischer Esterification")).toBeInTheDocument();
    expect(screen.getByText("SN2 Substitution")).toBeInTheDocument();

    // Click Fischer Esterification
    const fischerBtn = screen.getByText("Fischer Esterification");
    fireEvent.click(fischerBtn);
    expect(onSelectMock).toHaveBeenCalledWith(PRESET_REACTIONS[1]);

    // Click SN2 Substitution
    const sn2Btn = screen.getByText("SN2 Substitution");
    fireEvent.click(sn2Btn);
    expect(onSelectMock).toHaveBeenCalledWith(PRESET_REACTIONS[2]);
  });
});
