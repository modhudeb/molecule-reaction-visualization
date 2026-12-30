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

export interface CandidateMatch {
  candidate_id: string;
  title: string;
  formula?: string;
  molecular_weight?: number;
  smiles?: string;
  cid?: number;
  inchikey?: string;
  source: string;
  match_type: "exact" | "synonym" | "formula" | "radical" | "cluster" | "saved";
  description?: string;
  bn?: string;
}

export interface InputClassification {
  raw_query: string;
  normalized_query: string;
  input_type:
    | "chemical_name"
    | "molecular_formula"
    | "smiles"
    | "inchi"
    | "pubchem_cid"
    | "structure_file"
    | "unknown";
}

export interface ValidationMetadata {
  identity_resolved: boolean;
  coordinates_finite: boolean;
  stereochemistry_checked: boolean;
  warnings: string[];
}

export interface StructureProvenance {
  source:
    | "pubchem"
    | "cod"
    | "materials_project"
    | "openbabel"
    | "rdkit"
    | "ase"
    | "ai_conformer"
    | "model_api"
    | "saved_store"
    | "user_upload"
    | "element_reference"
    | "demo";
  toolVersion?: string;
  createdAt: string;
  method?: string;
  software?: string;
  force_field?: string;
  calculator?: string;
  optimization_status?: string;
  geometry_status?:
    | "database_computed_3d"
    | "experimental_crystal_3d"
    | "crystal_dft_3d"
    | "locally_generated_conformer"
    | "calculator_optimized_geometry"
    | "unoptimized_initial_geometry"
    | "illustrative_only"
    | "2d_depicted";
  source_record_url?: string;
  source_record_id?: string;
}

export type StructureAvailabilityStatus =
  | "loading"
  | "3d_available"
  | "3d_generated"
  | "2d_available"
  | "generation_failed"
  | "identity_unresolved"
  | "unsupported";

export type RepresentationMode = "ball-and-stick" | "stick" | "wireframe" | "2d-structure";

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
  is2dOnly?: boolean;
  svg2d?: string;
  latticeVectors?: number[][];
  provenance: StructureProvenance;
  validation?: ValidationMetadata;
  limitations?: string[];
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
  cid?: number;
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
  preparedPh?: number;
  protomerSource?: "dimorphite_dl" | "rdkit_rdMolStandardize" | "input";
}

export interface ProtomerCandidate {
  candidateId: string;
  smiles: string;
  formula: string;
  molecularWeight: number;
  formalCharge: number;
  phMin: number;
  phMax: number;
  isCanonicalTautomer: boolean;
  isInput: boolean;
  method: string;
  source: "dimorphite_dl" | "rdkit_rdMolStandardize" | "input";
}

export interface PrepareSpeciesResponse {
  inputSmiles: string;
  canonicalTautomerSmiles: string;
  tautomerChanged: boolean;
  targetPh: number;
  phMin: number;
  phMax: number;
  dimorphiteAvailable: boolean;
  dimorphiteVersion?: string;
  selectedSmiles: string;
  protomers: ProtomerCandidate[];
  warnings: string[];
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
  kind: "computed_trajectory" | "illustrative_animation";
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
  status:
    | "resolved"
    | "ambiguous"
    | "not_found"
    | "unsupported_chemistry"
    | "provider_unavailable"
    | "invalid_input";
  query: string;
  input_classification?: InputClassification;
  resolved?: ResolvedMolecule;
  structure?: MolecularStructurePayload;
  candidates?: CandidateMatch[];
  message?: string;
  warnings?: string[];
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

