"""RDKit Conformer Provider.

Local distance-geometry (ETKDGv3) and force field (UFF / MMFF94) optimization for supported chemistry.
"""

import datetime
from app.schemas.molecular import ConformerRequest
from app.services.chemistry.rdkit_engine import generate_3d_structure_from_smiles
from app.services.conformer_providers.base import ConformerResult


class RDKitConformerProvider:
    name: str = "rdkit"

    async def is_available(self) -> bool:
        return True

    async def can_handle(self, request: ConformerRequest) -> bool:
        return bool(request.smiles and request.smiles.strip())

    async def generate_conformer(self, request: ConformerRequest) -> ConformerResult:
        if not request.smiles:
            return ConformerResult(
                success=False,
                provider=self.name,
                method="RDKit ETKDGv3",
                error="No SMILES string provided.",
            )

        try:
            payload = generate_3d_structure_from_smiles(
                smiles=request.smiles,
                add_hs=request.addHs,
                optimize=request.optimize,
                seed=request.randomSeed,
            )
            return ConformerResult(
                success=True,
                structure=payload,
                provider=self.name,
                method=payload.provenance.method or "RDKit ETKDGv3",
                force_field=payload.provenance.force_field,
                optimization_status=payload.provenance.optimization_status or "not_asserted",
                warnings=list(payload.validation.warnings) if payload.validation else [],
            )
        except Exception as e:
            return ConformerResult(
                success=False,
                provider=self.name,
                method="RDKit ETKDGv3",
                error=f"RDKit conformer generation failed: {e}",
            )
