"""Conformer Provider Registry and Routing Engine.

Manages capabilities, health checks, and intelligent capability-driven routing:
1. PubChem 3D remote retrieval (single covalent molecules with database conformers)
2. Experimental & DFT crystal structures (COD CIF -> Materials Project OPTIMADE)
   for inorganic salts, oxides, minerals, and metal-containing solids
3. RDKit local distance-geometry (ETKDGv3 + MMFF94/UFF, clash-checked)
4. Open Babel local generation (OBBuilder + L-BFGS/CG, clash-checked)
5. ASE calculator provider (capability-gated EMT potential for FCC metals)
6. Automatic RDKit 2D chemical structure fallback with explicit honest reason
7. AI conformer provider boundary (future ML model)
"""

from typing import List, Dict, Any, Optional
from app.schemas.molecular import ConformerRequest, MolecularStructurePayload
from app.services.chemistry.rdkit_engine import (
    check_atom_clashes,
    generate_2d_structure_from_smiles,
    is_multi_component_smiles,
)
from app.services.conformer_providers.base import ConformerProvider, ConformerResult
from app.services.conformer_providers.pubchem_provider import PubChem3DProvider
from app.services.conformer_providers.crystal_provider import CrystalStructureProvider
from app.services.conformer_providers.openbabel_provider import OpenBabelConformerProvider
from app.services.conformer_providers.rdkit_provider import RDKitConformerProvider
from app.services.conformer_providers.ase_provider import ASECalculatorProvider, EMT_SUPPORTED_ELEMENTS
from app.services.conformer_providers.ai_provider import AIConformerProvider


class ConformerProviderRegistry:
    def __init__(self):
        self.pubchem = PubChem3DProvider()
        self.crystal = CrystalStructureProvider()
        self.openbabel = OpenBabelConformerProvider()
        self.rdkit = RDKitConformerProvider()
        self.ase = ASECalculatorProvider()
        self.ai = AIConformerProvider()

    def get_all_providers(self) -> List[ConformerProvider]:
        return [self.pubchem, self.crystal, self.openbabel, self.rdkit, self.ase, self.ai]

    async def get_capabilities(self) -> Dict[str, Any]:
        return {
            "pubchem3d": {
                "available": await self.pubchem.is_available(),
                "description": "Remote retrieval of PubChem3D computed OMEGA/MMFF94s conformer records via PUG REST",
                "recordType": "3d",
            },
            "crystal": {
                "available": await self.crystal.is_available(),
                "description": "Experimental CIF crystal unit cells (Crystallography Open Database) with Materials Project OPTIMADE fallback for inorganic/ionic solids",
                "sources": ["cod", "materials_project"],
            },
            "openbabel": {
                "available": await self.openbabel.is_available(),
                "description": "Local 3D builder with MMFF94 and UFF force-field optimization (clash-checked)",
                "supportedForceFields": ["MMFF94", "UFF"],
            },
            "rdkit": {
                "available": await self.rdkit.is_available(),
                "description": "Cheminformatics distance-geometry (ETKDGv3) with MMFF94/UFF minimization (clash-checked)",
            },
            "ase": {
                "available": await self.ase.is_available(),
                "description": "Atomic Simulation Environment with capability-gated EMT potential for FCC metals (Al, Cu, Ag, Au, Ni, Pd, Pt)",
                "calculator": "EMT",
                "supportedElements": sorted(EMT_SUPPORTED_ELEMENTS),
            },
            "ai_conformer": {
                "available": await self.ai.is_available(),
                "description": "Pluggable deep-learning 3D conformer prediction boundary (Uni-Mol / GeoMol)",
                "status": "ready_for_adapter",
            },
        }

    def _is_valid_3d(self, res: ConformerResult) -> bool:
        """Gate every locally generated 3D structure against overlapping/non-finite atoms."""
        if not (res.success and res.structure and res.structure.atoms):
            return False
        if check_atom_clashes(res.structure.atoms, min_dist=0.5) is not None:
            return False
        return True

    async def generate_conformer(self, request: ConformerRequest) -> ConformerResult:
        """Route to preferred provider or execute intelligent capability-driven fallback."""
        preferred = request.preferredProvider or "auto"

        if preferred == "ai":
            ai_res = await self.ai.generate_conformer(request)
            if ai_res.success and self._is_valid_3d(ai_res) and ai_res.structure:
                self._attach_2d_svg_if_missing(ai_res.structure, request.smiles)
                return ai_res
            return ai_res

        preferred_note: Optional[str] = None
        if preferred == "pubchem" and await self.pubchem.can_handle(request):
            res = await self.pubchem.generate_conformer(request)
            if self._is_valid_3d(res) and res.structure:
                self._attach_2d_svg_if_missing(res.structure, request.smiles)
                return res
            preferred_note = res.error or "Preferred provider 'pubchem' did not return a valid 3D structure."

        elif preferred == "crystal" and await self.crystal.can_handle(request):
            res = await self.crystal.generate_conformer(request)
            if self._is_valid_3d(res) and res.structure:
                self._attach_2d_svg_if_missing(res.structure, request.smiles)
                return res
            preferred_note = res.error or "Preferred provider 'crystal' did not return a valid 3D structure."

        elif preferred == "openbabel" and await self.openbabel.can_handle(request):
            res = await self.openbabel.generate_conformer(request)
            if self._is_valid_3d(res) and res.structure:
                self._attach_2d_svg_if_missing(res.structure, request.smiles)
                return res
            preferred_note = res.error or "Preferred provider 'openbabel' did not return a valid 3D structure."

        elif preferred == "rdkit" and await self.rdkit.can_handle(request):
            res = await self.rdkit.generate_conformer(request)
            if self._is_valid_3d(res) and res.structure:
                self._attach_2d_svg_if_missing(res.structure, request.smiles)
                return res
            preferred_note = res.error or "Preferred provider 'rdkit' did not return a valid 3D structure."

        elif preferred == "ase" and await self.ase.can_handle(request):
            res = await self.ase.generate_conformer(request)
            if self._is_valid_3d(res) and res.structure:
                return res
            preferred_note = res.error or "Preferred provider 'ase' did not return a valid 3D structure."

        # -------------------------------------------------------------
        # Automatic capability-driven routing pipeline:
        # 1. PubChem 3D remote retrieval (PUG REST SDF record_type=3d)
        # 2. Experimental / DFT crystal unit cell (COD CIF -> MP OPTIMADE)
        # 3. RDKit ETKDGv3 conformer generation (validated, clash-free)
        # 4. Open Babel local 3D generation (validated, clash-free)
        # 5. ASE EMT potential for supported pure metals / alloys
        # 6. Automatic RDKit 2D chemical structure fallback with reason
        # -------------------------------------------------------------
        fallback_reasons: List[str] = [preferred_note] if preferred_note else []
        is_salt = bool(request.smiles and is_multi_component_smiles(request.smiles))

        def _attach_fallback_note(struct: MolecularStructurePayload) -> MolecularStructurePayload:
            if preferred_note and struct.validation is not None:
                if preferred_note not in struct.validation.warnings:
                    struct.validation.warnings.append(f"Fell back from '{preferred}': {preferred_note}")
            return struct

        # Priority 1: PubChem 3D remote retrieval if CID is known
        if request.cid and await self.pubchem.can_handle(request):
            pubchem_res = await self.pubchem.generate_conformer(request)
            if self._is_valid_3d(pubchem_res) and pubchem_res.structure:
                self._attach_2d_svg_if_missing(pubchem_res.structure, request.smiles)
                _attach_fallback_note(pubchem_res.structure)
                return pubchem_res
            if pubchem_res.error:
                fallback_reasons.append(pubchem_res.error)

        # Priority 2: Real 3D crystal structure for inorganic/ionic/metal-containing solids
        if await self.crystal.can_handle(request):
            crystal_res = await self.crystal.generate_conformer(request)
            if self._is_valid_3d(crystal_res) and crystal_res.structure:
                self._attach_2d_svg_if_missing(crystal_res.structure, request.smiles)
                _attach_fallback_note(crystal_res.structure)
                return crystal_res
            if crystal_res.error:
                fallback_reasons.append(crystal_res.error)

        # Priority 3: RDKit ETKDG conformer generation (single covalent molecules only, clash-checked)
        if not is_salt and await self.rdkit.can_handle(request):
            rd_res = await self.rdkit.generate_conformer(request)
            if self._is_valid_3d(rd_res) and rd_res.structure:
                self._attach_2d_svg_if_missing(rd_res.structure, request.smiles)
                _attach_fallback_note(rd_res.structure)
                return rd_res
            if rd_res.error:
                fallback_reasons.append(rd_res.error)

        # Priority 4: Open Babel local generation (single covalent molecules only, clash-checked)
        if not is_salt and await self.openbabel.can_handle(request):
            ob_res = await self.openbabel.generate_conformer(request)
            if self._is_valid_3d(ob_res) and ob_res.structure:
                self._attach_2d_svg_if_missing(ob_res.structure, request.smiles)
                _attach_fallback_note(ob_res.structure)
                return ob_res
            if ob_res.error:
                fallback_reasons.append(ob_res.error)

        # Priority 5: ASE for supported pure metals / alloys
        if await self.ase.can_handle(request):
            ase_res = await self.ase.generate_conformer(request)
            if self._is_valid_3d(ase_res) and ase_res.structure:
                _attach_fallback_note(ase_res.structure)
                return ase_res
            if ase_res.error:
                fallback_reasons.append(ase_res.error)

        # Priority 6: Automatic RDKit 2D chemical structure fallback with honest reason message
        if request.smiles and request.smiles.strip():
            try:
                struct_2d = generate_2d_structure_from_smiles(request.smiles)
                if is_salt:
                    notice = (
                        "Ionic / multi-component structure — no experimental crystal or valid "
                        "single-molecule 3D geometry available; displaying 2D chemical structure."
                    )
                else:
                    detail = fallback_reasons[0] if fallback_reasons else "3D structure unavailable"
                    notice = f"{detail} — displaying 2D chemical structure."

                if struct_2d.validation:
                    struct_2d.validation.warnings = [notice]
                if fallback_reasons:
                    struct_2d.limitations = list(fallback_reasons[:2])

                return ConformerResult(
                    success=True,
                    structure=struct_2d,
                    provider="rdkit",
                    method="RDKit 2D Depiction (2D Fallback)",
                    optimization_status="2d_depicted",
                    warnings=[notice],
                )
            except Exception:
                pass

        return ConformerResult(
            success=False,
            provider="registry",
            method="conformer_routing",
            error="No eligible 3D conformer or 2D fallback provider succeeded for this request.",
        )

    def _attach_2d_svg_if_missing(self, structure: MolecularStructurePayload, smiles: Optional[str]) -> None:
        """Ensure 2D chemical structure depiction SVG is available for Chemical Structure view mode."""
        if not structure.svg2d:
            smi = structure.canonicalSmiles or smiles
            from app.services.chemistry.rdkit_engine import generate_2d_depiction_svg
            try:
                if smi:
                    structure.svg2d = generate_2d_depiction_svg(smiles=smi)
                elif structure.content:
                    structure.svg2d = generate_2d_depiction_svg(mol_block=structure.content)
            except Exception:
                pass


conformer_registry = ConformerProviderRegistry()
