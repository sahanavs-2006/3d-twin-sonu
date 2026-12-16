import {
  CorridorItem,
  DatasetItem,
  UtilityRecord,
  SimulationResponse,
  RiskPredictionRequest,
  RiskPredictionResult,
  DashboardStats,
  UtilityUncertaintyResponse,
  QlSpecsResponse,
  MonteCarloRequest,
  MonteCarloResult,
  UncertaintySummaryResponse,
  ModelBenchmarksResponse,
  DecisionSupportResponse,
} from '../types/infrastructure';

const API_BASE = '/api';

async function handleJson<T>(res: Response, label: string): Promise<T> {
  if (!res.ok) {
    const body = await res.json().catch(() => null);
    throw new Error(body?.detail || `${label} failed (${res.status} ${res.statusText})`);
  }
  return res.json();
}

export async function fetchDashboardStats(): Promise<DashboardStats> {
  const res = await fetch(`${API_BASE}/dashboard-stats`);
  return handleJson<DashboardStats>(res, 'Dashboard stats fetch');
}

export async function fetchCorridors(): Promise<CorridorItem[]> {
  const res = await fetch(`${API_BASE}/corridors`);
  return handleJson<CorridorItem[]>(res, 'Corridors fetch');
}

export async function fetchDatasets(): Promise<DatasetItem[]> {
  const res = await fetch(`${API_BASE}/datasets`);
  return handleJson<DatasetItem[]>(res, 'Datasets fetch');
}

export async function fetchUtilities(corridorId?: string, includeDemo = true): Promise<UtilityRecord[]> {
  const params = new URLSearchParams();
  if (corridorId) params.append('corridor_id', corridorId);
  params.append('include_demo', includeDemo.toString());

  const res = await fetch(`${API_BASE}/utilities?${params.toString()}`);
  return handleJson<UtilityRecord[]>(res, 'Utilities fetch');
}

export interface SimulateConflictParams {
  corridor_id: string;
  center_x: number;
  center_y: number;
  length_m: number;
  width_m: number;
  depth_m: number;
  rotation_deg: number;
  trench_purpose?: string;
  custom_utilities?: UtilityRecord[];
}

export async function simulateConflict(params: SimulateConflictParams): Promise<SimulationResponse> {
  const res = await fetch(`${API_BASE}/simulate-conflict`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(params),
  });
  return handleJson<SimulationResponse>(res, 'Simulation');
}

export async function predictRisk(params: RiskPredictionRequest): Promise<RiskPredictionResult> {
  const res = await fetch(`${API_BASE}/predict-risk`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(params),
  });
  return handleJson<RiskPredictionResult>(res, 'Risk prediction');
}

export async function uploadDatasetFile(formData: FormData): Promise<any> {
  const res = await fetch(`${API_BASE}/datasets/upload`, {
    method: 'POST',
    body: formData,
  });
  return handleJson<any>(res, 'Upload');
}

export async function fetchAllExperiments(seed?: number, corridorId?: string): Promise<any> {
  const params = new URLSearchParams();
  if (seed !== undefined) params.append('seed', String(seed));
  if (corridorId) params.append('corridor_id', corridorId);
  const qs = params.toString();
  const res = await fetch(`${API_BASE}/experiments/all${qs ? `?${qs}` : ''}`);
  return handleJson<any>(res, 'Experiments fetch');
}

export async function fetchSingleExperiment(
  expId: number,
  seed?: number,
  corridorId?: string
): Promise<any> {
  const params = new URLSearchParams();
  if (seed !== undefined) params.append('seed', String(seed));
  if (corridorId) params.append('corridor_id', corridorId);
  const qs = params.toString();
  const res = await fetch(`${API_BASE}/experiments/${expId}${qs ? `?${qs}` : ''}`);
  return handleJson<any>(res, `Experiment ${expId} fetch`);
}

export async function fetchModelBenchmarks(): Promise<ModelBenchmarksResponse> {
  const res = await fetch(`${API_BASE}/model-benchmarks`);
  return handleJson<ModelBenchmarksResponse>(res, 'Model benchmarks fetch');
}

export async function fetchUncertaintyForUtility(
  utilityId: string
): Promise<UtilityUncertaintyResponse> {
  const res = await fetch(`${API_BASE}/uncertainty/utility/${encodeURIComponent(utilityId)}`);
  return handleJson<UtilityUncertaintyResponse>(res, 'Utility uncertainty fetch');
}

export async function fetchQlSpecs(): Promise<QlSpecsResponse> {
  const res = await fetch(`${API_BASE}/uncertainty/ql-specs`);
  return handleJson<QlSpecsResponse>(res, 'ASCE QL specs fetch');
}

export async function runMonteCarlo(params: MonteCarloRequest): Promise<MonteCarloResult> {
  const res = await fetch(`${API_BASE}/uncertainty/monte-carlo`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(params),
  });
  return handleJson<MonteCarloResult>(res, 'Monte Carlo simulation');
}

export async function fetchUncertaintySummary(
  corridorId?: string
): Promise<UncertaintySummaryResponse> {
  const params = new URLSearchParams();
  if (corridorId) params.append('corridor_id', corridorId);
  const qs = params.toString();
  const res = await fetch(`${API_BASE}/uncertainty/summary${qs ? `?${qs}` : ''}`);
  return handleJson<UncertaintySummaryResponse>(res, 'Uncertainty summary fetch');
}

export async function fetchDecisionSupport(
  params: SimulateConflictParams
): Promise<DecisionSupportResponse> {
  const res = await fetch(`${API_BASE}/decision-support`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(params),
  });
  return handleJson<DecisionSupportResponse>(res, 'Decision support fetch');
}
