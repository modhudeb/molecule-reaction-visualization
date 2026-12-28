"""Reaction schema definitions."""

from typing import List, Optional, Literal, Dict, Any
from pydantic import BaseModel, Field
from .molecular import MolecularInput, MolecularStructurePayload, AtomRecord


class TemperatureUnit(BaseModel):
    value: float
    unit: Literal["K", "C"] = "C"


class PressureUnit(BaseModel):
    value: float
    unit: Literal["Pa", "bar", "atm"] = "atm"


class DurationUnit(BaseModel):
    value: float
    unit: Literal["s", "min", "h"] = "min"


class ReactionConditions(BaseModel):
    temperature: Optional[TemperatureUnit] = None
    pressure: Optional[PressureUnit] = None
    solventIds: List[str] = Field(default_factory=list)
    catalystIds: List[str] = Field(default_factory=list)
    ph: Optional[float] = None
    duration: Optional[DurationUnit] = None
    additional: Dict[str, Any] = Field(default_factory=dict)


ReactionJobStatus = Literal[
    "queued",
    "preparing",
    "predicting",
    "simulating",
    "assembling",
    "completed",
    "failed",
    "cancelled",
]


class ReactionSubmissionRequest(BaseModel):
    jobId: Optional[str] = Field(default=None, pattern=r"^[A-Za-z0-9_-]{1,64}$")  # Client idempotency key
    reactants: List[MolecularInput] = Field(min_length=1, max_length=20)
    conditions: ReactionConditions = Field(default_factory=ReactionConditions)
    requestedOutputs: List[str] = Field(
        default_factory=lambda: [
            "products",
            "atom_mapping",
            "bond_changes",
            "trajectory",
            "metrics",
        ]
    )


class JobSubmissionResponse(BaseModel):
    jobId: str
    status: ReactionJobStatus
    message: str
    createdAt: str


class JobEvent(BaseModel):
    eventId: str
    jobId: str
    timestamp: str
    stage: ReactionJobStatus
    progressPct: Optional[int] = None
    message: str
    details: Optional[Dict[str, Any]] = None


class ProductCandidate(BaseModel):
    productId: str
    name: Optional[str] = None
    formula: Optional[str] = None
    smiles: Optional[str] = None
    structure: MolecularStructurePayload
    coefficient: int = 1
    yieldPercent: Optional[float] = None


class AtomMappingItem(BaseModel):
    reactantAtomId: str
    productAtomId: Optional[str] = None
    reactantMoleculeIndex: int = 0
    status: Literal["retained", "transformed", "removed", "unknown"] = "retained"


class BondChangeItem(BaseModel):
    atomId1: str
    atomId2: str
    change: Literal["formed", "broken", "order_changed"]
    beforeOrder: Optional[float] = None
    afterOrder: Optional[float] = None
    description: Optional[str] = None


class ReactionFrame(BaseModel):
    frameIndex: int
    time: Optional[float] = None
    timeUnit: Literal["fs", "ps", "ns"] = "fs"
    atoms: List[AtomRecord]
    energyRelKcal: Optional[float] = None
    description: Optional[str] = None


class TrajectoryData(BaseModel):
    kind: Literal["computed_trajectory", "illustrative_animation"] = "illustrative_animation"
    frames: List[ReactionFrame]
    timeStep: Optional[float] = 10.0
    timeUnit: Literal["fs", "ps", "ns"] = "fs"
    provenance: str = "Illustrative animation (not a DFT/IRC calculation)"


class IllustrativeStage(BaseModel):
    label: str
    description: Optional[str] = None
    structures: List[MolecularStructurePayload]


class ReactionMetric(BaseModel):
    name: str
    value: float
    unit: str
    method: Optional[str] = None
    provenance: Optional[str] = None
    interpretation: Optional[str] = None


class ReactionResultProvenance(BaseModel):
    provider: str  # "mock", "owner-model-api", etc.
    modelName: Optional[str] = "Molecular-Dynamics-Predictor-v1"
    modelVersion: Optional[str] = "1.0.0"
    generatedAt: str
    sourceJobId: str


class ReactionResult(BaseModel):
    resultId: str
    sourceJobId: str
    status: Literal["completed", "failed"] = "completed"
    reactionEquation: Optional[str] = None
    mechanismName: Optional[str] = None
    isIllustrative: bool = False  # True if illustrative bond changes, False if physical trajectory
    products: List[ProductCandidate] = Field(default_factory=list)
    atomMapping: List[AtomMappingItem] = Field(default_factory=list)
    bondChanges: List[BondChangeItem] = Field(default_factory=list)
    trajectory: Optional[TrajectoryData] = None
    illustrativeStages: Optional[List[IllustrativeStage]] = None
    metrics: List[ReactionMetric] = Field(default_factory=list)
    appliedConditions: Optional[Dict[str, Any]] = None
    warnings: List[str] = Field(default_factory=list)
    provenance: ReactionResultProvenance


class JobStatusResponse(BaseModel):
    jobId: str
    status: ReactionJobStatus
    createdAt: str
    updatedAt: str
    progressPct: Optional[int] = None
    currentStageMessage: Optional[str] = None
    events: List[JobEvent] = Field(default_factory=list)
    result: Optional[ReactionResult] = None
    errorMessage: Optional[str] = None


class ProviderHealth(BaseModel):
    provider: str
    status: Literal["healthy", "degraded", "unavailable"]
    modelName: Optional[str] = None
    version: Optional[str] = None
    latencyMs: Optional[float] = None
    message: Optional[str] = None


class CapabilitiesResponse(BaseModel):
    version: str
    modelProvider: str
    modelProviderStatus: Literal["healthy", "degraded", "unavailable"]
    features: Dict[str, bool]
    supportedFormats: List[str]
    demoReactionsAvailable: List[str]
