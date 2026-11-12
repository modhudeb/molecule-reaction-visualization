"""Conformer Provider Registry and Routing Engine.

Manages capabilities, health checks, and intelligent provider routing:
1. PubChem 3D remote retrieval (for CIDs with existing OMEGA conformer models)
2. Open Babel local generation (OBBuilder + MMFF94/UFF)
3. RDKit local distance-geometry (ETKDGv3 + UFF/MMFF94)
4. ASE calculator provider (capability-gated EMT potential for FCC metals Al, Cu, Ag, Au, Ni, Pd, Pt)
5. AI conformer provider boundary (future ML model)
"""

from typing import List, Dict, Any, Optional
from app.schemas.molecular import ConformerRequest, MolecularStructurePayload
from app.services.conformer_providers.base import ConformerProvider, ConformerResult
from app.services.conformer_providers.pubchem_provider import PubChem3DProvider
from app.services.conformer_providers.openbabel_provider import OpenBabelConformerProvider
from app.services.conformer_providers.rdkit_provider import RDKitConformerProvider
from app.services.conformer_providers.ase_provider import ASECalculatorProvider
from app.services.conformer_providers.ai_provider import AIConformerProvider


class ConformerProviderRegistry:
    def __init__(self):
        self.pubchem = PubChem3DProvider()
        self.openbabel = OpenBabelConformerProvider()
        self.rdkit = RDKitConformerProvider()
        self.ase = ASECalculatorProvider()
        self.ai = AIConformerProvider()

    def get_all_providers(self) -> List[ConformerProvider]:
        return [self.pubchem, self.openbabel, self.rdkit, self.ase, self.ai]

    async def get_capabilities(self) -> Dict[str, Any]:
        return {
            "pubchem3d": {
                "available": await self.pubchem.is_available(),
                "description": "Remote retrieval of PubChem3D computed OMEGA/MMFF94s conformer records via PUG REST",
                "recordType": "3d",
            },
            "openbabel": {
                "available": await self.openbabel.is_available(),
                "description": "Local 3D builder with MMFF94 and UFF force-field optimization",
                "supportedForceFields": ["MMFF94", "UFF"],
            },
            "rdkit": {
                "available": await self.rdkit.is_available(),
                "description": "Cheminformatics distance-geometry (ETKDGv3) with MMFF94/UFF minimization",
            },
            "ase": {
                "available": await self.ase.is_available(),
                "description": "Atomic Simulation Environment with capability-gated EMT potential for FCC metals (Al, Cu, Ag, Au, Ni, Pd, Pt)",
                "calculator": "EMT",
                "supportedElements": ["Al", "Cu", "Ag", "Au", "Ni", "Pd", "Pt"],
            },
            "ai_conformer": {
                "available": await self.ai.is_available(),
                "description": "Pluggable deep-learning 3D conformer prediction boundary (Uni-Mol / GeoMol)",
                "status": "ready_for_adapter",
            },
        }

    async def generate_conformer(self, request: ConformerRequest) -> ConformerResult:
        """Route to preferred provider or execute intelligent capability-driven fallback."""
        preferred = request.preferredProvider or "auto"

        if preferred == "pubchem" and await self.pubchem.can_handle(request):
            res = await self.pubchem.generate_conformer(request)
            if res.success and res.structure:
                self._attach_2d_svg_if_missing(res.structure, request.smiles)
                return res

        elif preferred == "openbabel" and await self.openbabel.can_handle(request):
            res = await self.openbabel.generate_conformer(request)
            if res.success and res.structure:
                self._attach_2d_svg_if_missing(res.structure, request.smiles)
                return res

        elif preferred == "rdkit" and await self.rdkit.can_handle(request):
            res = await self.rdkit.generate_conformer(request)
            if res.success and res.structure:
                self._attach_2d_svg_if_missing(res.structure, request.smiles)
                return res

        elif preferred == "ase" and await self.ase.can_handle(request):
            res = await self.ase.generate_conformer(request)
            if res.success and res.structure:
                return res

        # -------------------------------------------------------------
        # Automatic capability-driven routing pipeline:
        # 1. PubChem 3D remote retrieval (PUG REST SDF record_type=3d)
        # 2. RDKit ETKDG conformer generation (MMFF94 / UFF optimization)
        # 3. Open Babel --gen3d with suitable force-field optimization
        # 4. ASE workflow for supported inorganic / metal-containing systems
        # 5. RDKit 2D chemical structure fallback
        # -------------------------------------------------------------

        # Priority 1: PubChem 3D remote retrieval if CID is known
        if request.cid and await self.pubchem.can_handle(request):
            pubchem_res = await self.pubchem.generate_conformer(request)
            if pubchem_res.success and pubchem_res.structure:
                self._attach_2d_svg_if_missing(pubchem_res.structure, request.smiles)
                return pubchem_res

        # Priority 2: RDKit ETKDG conformer generation with MMFF94/UFF optimization
        if await self.rdkit.can_handle(request):
            rd_res = await self.rdkit.generate_conformer(request)
            if rd_res.success and rd_res.structure:
                self._attach_2d_svg_if_missing(rd_res.structure, request.smiles)
                return rd_res

        # Priority 3: Open Babel local generation (--gen3d + MMFF94/UFF)
        if await self.openbabel.can_handle(request):
            ob_res = await self.openbabel.generate_conformer(request)
            if ob_res.success and ob_res.structure:
                self._attach_2d_svg_if_missing(ob_res.structure, request.smiles)
                return ob_res

        # Priority 4: ASE for supported inorganic, periodic, and metal-containing systems
        if await self.ase.can_handle(request):
            ase_res = await self.ase.generate_conformer(request)
            if ase_res.success and ase_res.structure:
                return ase_res

        # Priority 5: RDKit 2D chemical structure fallback
        if request.smiles and request.smiles.strip():
            from app.services.chemistry.rdkit_engine import generate_2d_structure_from_smiles
            try:
                struct_2d = generate_2d_structure_from_smiles(request.smiles)
                return ConformerResult(
                    success=True,
                    structure=struct_2d,
                    provider="rdkit",
                    method="RDKit 2D Depiction (2D Fallback)",
                    optimization_status="2d_depicted",
                )
            except Exception:
                pass

        return ConformerResult(
            success=False,
            provider="registry",
            method="conformer_routing",
            error="No eligible 3D conformer provider succeeded for this request.",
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
