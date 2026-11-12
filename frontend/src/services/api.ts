import {
  CapabilitiesResponse,
  ConformerResponse,
  JobStatusResponse,
  LegalCombination,
  MolecularInput,
  MolecularStructurePayload,
  ReactionConditions,
  ReactionResult,
  ResolveResponse,
  SavedCompoundItem,
  ValidateResponse,
} from "../types";

const API_BASE = "/api/v1";

class ApiService {
  async getCapabilities(): Promise<CapabilitiesResponse> {
    try {
      const res = await fetch(`${API_BASE}/capabilities`);
      if (!res.ok) throw new Error(`Capabilities request failed (${res.status})`);
      return await res.json();
    } catch (err: any) {
      console.warn("API capabilities unreachable, using local fallback mode:", err);
      return {
        version: "1.0.0",
        modelProvider: "mock",
        modelProviderStatus: "healthy",
        features: {
          conformerGeneration3D: true,
          pubchemLookup: true,
          realtimeSSE: true,
          trajectoryPlayback: true,
          illustrativeStages: true,
          sketcherIntegration: true,
          structureExport: true,
        },
        supportedFormats: ["json-atoms-bonds", "sdf", "xyz"],
        demoReactionsAvailable: [
          "Diels-Alder [4+2] Cycloaddition",
          "Fischer Esterification",
          "SN2 Nucleophilic Substitution",
        ],
      };
    }
  }

  async searchMolecules(query: string, signal?: AbortSignal): Promise<any[]> {
    try {
      const res = await fetch(`${API_BASE}/molecules/search?q=${encodeURIComponent(query)}`, {
        signal,
      });
      if (!res.ok) return [];
      return await res.json();
    } catch (err: any) {
      if (err.name === "AbortError") throw err;
      return [];
    }
  }

  async resolveMolecule(
    query: string,
    queryType: string = "auto",
    selectedCandidateId?: string,
    signal?: AbortSignal
  ): Promise<ResolveResponse> {
    const res = await fetch(`${API_BASE}/molecules/resolve`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ query, queryType, selectedCandidateId }),
      signal,
    });
    if (!res.ok) {
      const errorData = await res.json().catch(() => ({}));
      throw new Error(errorData.detail || errorData.error?.message || "Failed to resolve molecule");
    }
    return await res.json();
  }

  async get2DDepiction(smiles: string): Promise<{ svg: string }> {
    const res = await fetch(`${API_BASE}/molecules/depict2d?smiles=${encodeURIComponent(smiles)}`);
    if (!res.ok) {
      throw new Error("Failed to generate 2D depiction");
    }
    return await res.json();
  }

  async validateSmiles(smiles: string): Promise<ValidateResponse> {
    const res = await fetch(`${API_BASE}/molecules/validate`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ smiles }),
    });
    if (!res.ok) {
      throw new Error("Validation service unreachable");
    }
    return await res.json();
  }

  async generateConformer(smiles: string, addHs: boolean = false): Promise<ConformerResponse> {
    const res = await fetch(`${API_BASE}/molecules/conformers`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ smiles, addHs, optimize: true }),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.detail || err.error?.message || "Failed to generate 3D conformer");
    }
    return await res.json();
  }

  async submitReaction(
    reactants: MolecularInput[],
    conditions: ReactionConditions,
    jobId?: string
  ): Promise<{ jobId: string; status: string; message: string }> {
    const payload = {
      jobId,
      reactants: reactants.map((r) => ({
        inputId: r.inputId,
        role: r.role,
        displayName: r.displayName,
        inputType: r.inputType,
        inputValue: r.inputValue,
        coefficient: r.coefficient,
        resolved: r.resolved,
      })),
      conditions,
    };

    const res = await fetch(`${API_BASE}/reactions`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.detail || err.error?.message || "Simulation request failed to submit");
    }
    return await res.json();
  }

  async getJobStatus(jobId: string): Promise<JobStatusResponse> {
    const res = await fetch(`${API_BASE}/reactions/${jobId}`);
    if (!res.ok) {
      throw new Error("Job not found or unreachable");
    }
    return await res.json();
  }

  async getJobResult(jobId: string): Promise<ReactionResult> {
    const res = await fetch(`${API_BASE}/reactions/${jobId}/result`);
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.detail || "Reaction results not ready yet.");
    }
    return await res.json();
  }

  async cancelJob(jobId: string): Promise<void> {
    await fetch(`${API_BASE}/reactions/${jobId}/cancel`, { method: "POST" });
  }

  async retryJob(jobId: string): Promise<any> {
    const res = await fetch(`${API_BASE}/reactions/${jobId}/retry`, { method: "POST" });
    if (!res.ok) throw new Error("Could not retry job");
    return await res.json();
  }

  async exportXyz(payload: MolecularStructurePayload): Promise<string> {
    const res = await fetch(`${API_BASE}/molecules/export/xyz`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (!res.ok) throw new Error("Failed to export XYZ coordinates");
    const data = await res.json();
    return data.content;
  }

  /**
   * SSE Stream connection with automatic polling fallback
   */
  subscribeToJob(
    jobId: string,
    onProgress: (status: JobStatusResponse) => void,
    onComplete: (result: ReactionResult) => void,
    onError: (err: string) => void
  ): () => void {
    let isTerminated = false;
    let eventSource: EventSource | null = null;
    let pollInterval: any = null;

    const startPollingFallback = () => {
      if (pollInterval) return;
      pollInterval = setInterval(async () => {
        if (isTerminated) return;
        try {
          const status = await this.getJobStatus(jobId);
          onProgress(status);

          if (status.status === "completed" && status.result) {
            clearInterval(pollInterval);
            onComplete(status.result);
          } else if (status.status === "failed") {
            clearInterval(pollInterval);
            onError(status.errorMessage || "Simulation calculation encountered an error.");
          } else if (status.status === "cancelled") {
            clearInterval(pollInterval);
            onError("Simulation was cancelled.");
          }
        } catch (e: any) {
          // ignore transient poll error
        }
      }, 600);
    };

    try {
      eventSource = new EventSource(`${API_BASE}/reactions/${jobId}/events`);

      eventSource.addEventListener("job_event", async () => {
        if (isTerminated) return;
        try {
          const status = await this.getJobStatus(jobId);
          onProgress(status);
        } catch {}
      });

      eventSource.addEventListener("close", async () => {
        if (isTerminated) return;
        eventSource?.close();
        try {
          const result = await this.getJobResult(jobId);
          onComplete(result);
        } catch (err: any) {
          // Check final status
          const status = await this.getJobStatus(jobId).catch(() => null);
          if (status?.status === "completed" && status.result) {
            onComplete(status.result);
          } else {
            onError(status?.errorMessage || err.message || "Failed to retrieve completed results.");
          }
        }
      });

      eventSource.onerror = () => {
        if (isTerminated) return;
        eventSource?.close();
        // Fall back to HTTP polling seamlessly
        startPollingFallback();
      };
    } catch {
      startPollingFallback();
    }

    return () => {
      isTerminated = true;
      if (eventSource) eventSource.close();
      if (pollInterval) clearInterval(pollInterval);
    };
  }

  async getLegalCombinations(query: string = "ch3"): Promise<LegalCombination[]> {
    try {
      const res = await fetch(`${API_BASE}/molecules/legal-combinations?query=${encodeURIComponent(query)}`);
      if (!res.ok) return [];
      return await res.json();
    } catch {
      return [];
    }
  }

  async saveCompound(payload: {
    name: string;
    formula: string;
    smiles: string;
    structure: MolecularStructurePayload;
    equation?: string;
    notes?: string;
  }): Promise<{ success: boolean; saved: SavedCompoundItem }> {
    const res = await fetch(`${API_BASE}/molecules/save`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (!res.ok) {
      throw new Error("Failed to save compound structure");
    }
    return await res.json();
  }

  async getSavedCompounds(): Promise<SavedCompoundItem[]> {
    try {
      const res = await fetch(`${API_BASE}/molecules/saved`);
      if (!res.ok) return [];
      return await res.json();
    } catch {
      return [];
    }
  }

  async clearSavedCompounds(): Promise<boolean> {
    try {
      const res = await fetch(`${API_BASE}/molecules/saved`, { method: "DELETE" });
      return res.ok;
    } catch {
      return false;
    }
  }

  async deleteSavedCompound(id: string): Promise<boolean> {
    try {
      const res = await fetch(`${API_BASE}/molecules/saved/${encodeURIComponent(id)}`, { method: "DELETE" });
      return res.ok;
    } catch {
      return false;
    }
  }
}

export const api = new ApiService();
