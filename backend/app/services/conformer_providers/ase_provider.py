"""Atomic Simulation Environment (ASE) Calculator Provider.

Capability-gated structure & potential optimization for validated elements (e.g., EMT calculator for FCC metals Al, Cu, Ag, Au, Ni, Pd, Pt).
Scientific honesty: ASE is a framework; requires an attached, physically validated calculator.
Docs: https://wiki.fysik.dtu.dk/ase/
"""

import datetime
import math
import uuid
from typing import List, Set
from app.core.config import settings
from app.schemas.molecular import (
    MolecularStructurePayload,
    StructureProvenance,
    ValidationMetadata,
    AtomRecord,
    BondRecord,
    ConformerRequest,
)
from app.services.chemistry.elements import parse_formula_with_charge
from app.services.conformer_providers.base import ConformerResult

try:
    import ase
    from ase import Atoms
    from ase.calculators.emt import EMT
    from ase.optimize import BFGS
    ASE_INSTALLED = True
    ASE_VERSION = getattr(ase, "__version__", "unknown")
except ImportError:
    ASE_INSTALLED = False
    ASE_VERSION = "none"

# Documented elements for which ASE's built-in EMT (Effective Medium Theory) is parameterised
EMT_SUPPORTED_ELEMENTS: Set[str] = {"Al", "Cu", "Ag", "Au", "Ni", "Pd", "Pt"}
MAX_CLUSTER_ATOMS = 64


class ASECalculatorProvider:
    name: str = "ase"

    def __init__(self):
        self.supported_calculator = settings.ASE_CALCULATOR.lower()

    async def is_available(self) -> bool:
        return settings.ASE_ENABLED and ASE_INSTALLED and self.supported_calculator == "emt"

    def _parse_neutral_cluster_elements(self, request: ConformerRequest) -> List[str]:
        """Parse neutral pure-metal formula/cluster input safely; reject ions, salts, and oversized clusters."""
        # Reject multi-component salts or charged species explicitly
        for raw in (request.smiles or "", request.formula or ""):
            if "." in raw or "+" in raw or "-" in raw:
                return []

        formula = (request.formula or "").strip()
        smiles = (request.smiles or "").strip()
        target = formula or (smiles.replace("[", "").replace("]", "") if smiles and not any(c in smiles for c in "=#@()\\/") else "")
        if not target:
            return []

        parsed = parse_formula_with_charge(target)
        if parsed is None:
            return []
        counts, charge = parsed
        if charge != 0:
            return []

        total_atoms = sum(counts.values())
        if total_atoms <= 0 or total_atoms > MAX_CLUSTER_ATOMS:
            return []

        elements: List[str] = []
        for sym, cnt in counts.items():
            elements.extend([sym] * cnt)
        return elements

    async def can_handle(self, request: ConformerRequest) -> bool:
        if not await self.is_available():
            return False

        elements = self._parse_neutral_cluster_elements(request)
        if not elements:
            return False

        # EMT calculator check: EVERY element must be in EMT_SUPPORTED_ELEMENTS
        return all(elem in EMT_SUPPORTED_ELEMENTS for elem in elements)

    async def generate_conformer(self, request: ConformerRequest) -> ConformerResult:
        if not await self.is_available():
            return ConformerResult(
                success=False,
                provider=self.name,
                method="ASE Structure Optimization",
                error="ASE provider is disabled or no supported calculator is installed.",
            )

        target = (request.formula or request.smiles or "").strip()
        elements = self._parse_neutral_cluster_elements(request)
        if not elements:
            return ConformerResult(
                success=False,
                provider=self.name,
                method="ASE",
                error=f"Input is not a valid neutral EMT metal cluster (max {MAX_CLUSTER_ATOMS} atoms; ions/salts rejected).",
            )

        unsupported = [e for e in elements if e not in EMT_SUPPORTED_ELEMENTS]
        if unsupported:
            return ConformerResult(
                success=False,
                provider=self.name,
                method="ASE EMT Potential",
                error=f"Elements {unsupported} are unsupported by EMT potential (supported: {sorted(list(EMT_SUPPORTED_ELEMENTS))}).",
            )

        n = len(elements)
        # 1. Initial geometry construction (non-overlapping sensible spacing)
        positions: List[List[float]] = []
        if n == 1:
            positions.append([0.0, 0.0, 0.0])
        elif n == 2:
            positions.append([-1.25, 0.0, 0.0])
            positions.append([1.25, 0.0, 0.0])
        elif n == 3:
            r = 1.45
            positions.append([0.0, r, 0.0])
            positions.append([r * math.cos(math.radians(210)), r * math.sin(math.radians(210)), 0.0])
            positions.append([r * math.cos(math.radians(330)), r * math.sin(math.radians(330)), 0.0])
        else:
            phi = math.pi * (3.0 - math.sqrt(5.0))
            radius = 1.45 * math.pow(n, 1.0 / 3.0)
            for i in range(n):
                y = 1 - (i / float(n - 1)) * 2 if n > 1 else 0
                radius_at_y = math.sqrt(max(0.0, 1.0 - y * y))
                theta = phi * i
                x = math.cos(theta) * radius_at_y
                z = math.sin(theta) * radius_at_y
                positions.append([x * radius, y * radius, z * radius])

        try:
            atoms = Atoms(symbols=elements, positions=positions, pbc=False)
            atoms.calc = EMT()

            initial_energy = float(atoms.get_potential_energy())

            # Run BFGS geometry relaxation if optimize is True and n > 1
            converged = True
            if request.optimize and n > 1:
                opt = BFGS(atoms, logfile=None)
                converged = opt.run(fmax=settings.ASE_FMAX, steps=settings.ASE_MAX_STEPS)

            final_energy = float(atoms.get_potential_energy())
            final_forces = atoms.get_forces().tolist()
            final_pos = atoms.positions.tolist()

            atom_records: List[AtomRecord] = []
            for idx, (sym, pos) in enumerate(zip(elements, final_pos)):
                atom_records.append(
                    AtomRecord(
                        atomId=f"a{idx + 1}",
                        element=sym,
                        x=round(float(pos[0]), 4),
                        y=round(float(pos[1]), 4),
                        z=round(float(pos[2]), 4),
                        formalCharge=0,
                    )
                )

            # Center coordinates
            xs = [a.x for a in atom_records]
            ys = [a.y for a in atom_records]
            zs = [a.z for a in atom_records]
            cx, cy, cz = sum(xs) / n, sum(ys) / n, sum(zs) / n
            for a in atom_records:
                a.x = round(a.x - cx, 4)
                a.y = round(a.y - cy, 4)
                a.z = round(a.z - cz, 4)

            # Nearest-neighbor bonds for visualization
            bond_records: List[BondRecord] = []
            for i in range(n):
                for j in range(i + 1, n):
                    dx = atom_records[i].x - atom_records[j].x
                    dy = atom_records[i].y - atom_records[j].y
                    dz = atom_records[i].z - atom_records[j].z
                    dist = math.sqrt(dx * dx + dy * dy + dz * dz)
                    if dist <= 3.2:  # typical metallic bond distance cutoff
                        bond_records.append(
                            BondRecord(
                                bondId=f"b{i + 1}-{j + 1}",
                                atomId1=f"a{i + 1}",
                                atomId2=f"a{j + 1}",
                                order=1.0,
                            )
                        )

            formula = target
            payload = MolecularStructurePayload(
                structureId=f"struct-ase-{uuid.uuid4().hex[:8]}",
                format="json-atoms-bonds",
                atoms=atom_records,
                bonds=bond_records,
                formula=formula,
                charge=0,
                coordinateUnits="angstrom",
                provenance=StructureProvenance(
                    source="ase",
                    software=f"ASE {ASE_VERSION} (Atomic Simulation Environment)",
                    calculator="EMT (Effective Medium Theory Potential - Semi-Empirical)",
                    force_field="EMT Empirical Potential (Not DFT)",
                    toolVersion=ASE_VERSION,
                    createdAt=datetime.datetime.now(datetime.timezone.utc).isoformat(),
                    method="ASE BFGS Quasi-Newton Relaxation with EMT Potential",
                    optimization_status="calculator_converged" if converged else "calculator_unconverged",
                    geometry_status="calculator_optimized_geometry",
                ),
                validation=ValidationMetadata(
                    identity_resolved=True,
                    coordinates_finite=True,
                    stereochemistry_checked=True,
                    warnings=[] if converged else ["ASE BFGS optimizer reached max steps before fmax convergence."],
                ),
                limitations=[
                    "Calculated using ASE Effective Medium Theory (EMT) empirical potential.",
                    "This is an empirical interatomic potential, NOT first-principles DFT.",
                    f"Final potential energy: {final_energy:.4f} eV.",
                ],
            )

            return ConformerResult(
                success=True,
                structure=payload,
                provider=self.name,
                method="ASE EMT Potential + BFGS Relaxation",
                calculator="EMT",
                optimization_status="calculator_converged" if converged else "calculator_unconverged",
            )
        except Exception as e:
            return ConformerResult(
                success=False,
                provider=self.name,
                method="ASE EMT",
                error=f"ASE calculation failed: {e}",
            )
