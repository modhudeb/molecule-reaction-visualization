export interface AtomRecord {
  atomId: string;
  element: string;
  x: number;
  y: number;
  z: number;
  formalCharge?: number;
  isotope?: number;
  aromatic?: boolean;
  mapNumber?: number;
}

export interface BondRecord {
  bondId: string;
  atomId1: string;
  atomId2: string;
  order: number;
  aromatic?: boolean;
  stereo?: string;
}

export interface StructureProvenance {
  source: "rdkit" | "pubchem" | "model_api" | "user_upload" | "demo";
  toolVersion?: string;
  createdAt: string;
  method?: string;
}

export interface MolecularStructurePayload {
  structureId: string;
  format: "json-atoms-bonds" | "sdf" | "mol" | "xyz" | "pdb";
  atoms: AtomRecord[];
  bonds: BondRecord[];
  content?: string;
  canonicalSmiles?: string;
  formula?: string;
  charge?: number;
  molecularWeight?: number;
  coordinateUnits?: "angstrom";
  provenance: StructureProvenance;
}

export interface ResolvedMolecule {
  canonicalSmiles?: string;
  isomericSmiles?: string;
  inchi?: string;
  inchikey?: string;
  molecularFormula?: string;
  molecularWeight?: number;
  iupacName?: string;
  source?: string;
  sourceId?: string;
}

export interface MolecularInput {
  inputId: string;
  role: "reactant" | "catalyst" | "solvent" | "reagent";
  displayName?: string;
  inputType: "smiles" | "name" | "molfile" | "sdf" | "inchi";
  inputValue: string;
  coefficient: number;
  resolved?: ResolvedMolecule;
  structure?: MolecularStructurePayload;
  isValid?: boolean;
}

export interface ReactionConditions {
  temperature?: { value: number; unit: "K" | "C" };
  pressure?: { value: number; unit: "Pa" | "bar" | "atm" };
  solventIds: string[];
  catalystIds: string[];
  ph?: number;
  duration?: { value: number; unit: "s" | "min" | "h" };
  additional?: Record<string, any>;
}

export type ReactionJobStatus =
  | "queued"
  | "preparing"
  | "predicting"
  | "simulating"
  | "assembling"
  | "completed"
  | "failed"
  | "cancelled";

export interface JobEvent {
  eventId: string;
  jobId: string;
  timestamp: string;
  stage: ReactionJobStatus;
  progressPct?: number;
  message: string;
  details?: Record<string, any>;
}

export interface ProductCandidate {
  productId: string;
  name?: string;
  formula?: string;
  smiles?: string;
  structure: MolecularStructurePayload;
  coefficient: number;
  yieldPercent?: number;
}

export interface AtomMappingItem {
  reactantAtomId: string;
  productAtomId?: string;
  reactantMoleculeIndex: number;
  status: "retained" | "transformed" | "removed" | "unknown";
}

export interface BondChangeItem {
  atomId1: string;
  atomId2: string;
  change: "formed" | "broken" | "order_changed";
  beforeOrder?: number;
  afterOrder?: number;
  description?: string;
}

export interface ReactionFrame {
  frameIndex: number;
  time?: number;
  timeUnit: "fs" | "ps" | "ns";
  atoms: AtomRecord[];
  energyRelKcal?: number;
  description?: string;
}

export interface TrajectoryData {
  kind: "computed_trajectory";
  frames: ReactionFrame[];
  timeStep?: number;
  timeUnit: "fs" | "ps" | "ns";
  provenance: string;
}

export interface IllustrativeStage {
  label: string;
  description?: string;
  structures: MolecularStructurePayload[];
}

export interface ReactionMetric {
  name: string;
  value: number;
  unit: string;
  method?: string;
  provenance?: string;
  interpretation?: string;
}

export interface ReactionResult {
  resultId: string;
  sourceJobId: string;
  status: "completed" | "failed";
  reactionEquation?: string;
  mechanismName?: string;
  isIllustrative: boolean;
  products: ProductCandidate[];
  atomMapping: AtomMappingItem[];
  bondChanges: BondChangeItem[];
  trajectory?: TrajectoryData;
  illustrativeStages?: IllustrativeStage[];
  metrics: ReactionMetric[];
  appliedConditions?: Record<string, any>;
  warnings: string[];
  provenance: {
    provider: string;
    modelName?: string;
    modelVersion?: string;
    generatedAt: string;
    sourceJobId: string;
  };
}

export interface JobStatusResponse {
  jobId: string;
  status: ReactionJobStatus;
  createdAt: string;
  updatedAt: string;
  progressPct?: number;
  currentStageMessage?: string;
  events: JobEvent[];
  result?: ReactionResult;
  errorMessage?: string;
}

export interface CapabilitiesResponse {
  version: string;
  modelProvider: string;
  modelProviderStatus: "healthy" | "degraded" | "unavailable";
  features: Record<string, boolean>;
  supportedFormats: string[];
  demoReactionsAvailable: string[];
}

export interface ConformerResponse {
  smiles: string;
  canonicalSmiles: string;
  formula: string;
  molecularWeight: number;
  structure: MolecularStructurePayload;
}

export interface ResolveResponse {
  found: boolean;
  query: string;
  resolved?: ResolvedMolecule;
  structure?: MolecularStructurePayload;
  message?: string;
}

export interface ValidateResponse {
  valid: boolean;
  canonicalSmiles?: string;
  formula?: string;
  molecularWeight?: number;
  heavyAtomCount?: number;
  errorMessage?: string;
}

export interface LegalCombination {
  formula: string;
  name: string;
  smiles: string;
  bn?: string;
  description?: string;
}

export interface SavedCompoundItem {
  id: string;
  name: string;
  formula: string;
  smiles: string;
  equation?: string;
  notes?: string;
  structure: MolecularStructurePayload;
}

