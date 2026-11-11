"""Provider base interfaces and protocols for 3D conformer generation and structure computation."""

from typing import Protocol, runtime_checkable, Optional, Dict, Any, List
from pydantic import BaseModel
from app.schemas.molecular import MolecularStructurePayload, ConformerRequest


class ConformerResult(BaseModel):
    success: bool
    structure: Optional[MolecularStructurePayload] = None
    provider: str
    method: str
    force_field: Optional[str] = None
    calculator: Optional[str] = None
    optimization_status: str = "not_asserted"
    warnings: List[str] = []
    error: Optional[str] = None


@runtime_checkable
class ConformerProvider(Protocol):
    """Protocol for all 3D conformer & structure calculation providers."""

    name: str

    async def is_available(self) -> bool:
        """Check if provider and required libraries/calculators are available."""
        ...

    async def can_handle(self, request: ConformerRequest) -> bool:
        """Capability check: can this provider physically/computationally handle this request?"""
        ...

    async def generate_conformer(self, request: ConformerRequest) -> ConformerResult:
        """Generate or retrieve a 3D conformer."""
        ...
