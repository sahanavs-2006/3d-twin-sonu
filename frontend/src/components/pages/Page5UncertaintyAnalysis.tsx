import React, { useEffect, useMemo, useState, useCallback } from 'react';
import {
  Activity,
  ShieldAlert,
  ShieldCheck,
  Sliders,
  Box,
  AlertTriangle,
  Info,
  BarChart3,
} from 'lucide-react';
import {
  MonteCarloResult,
  QlSpecsResponse,
  UTILITY_CATEGORIES,
  UncertaintySummaryResponse,
  UtilityRecord,
  UtilityUncertaintyResponse,
} from '../../types/infrastructure';
import {
  fetchQlSpecs,
  fetchUncertaintyForUtility,
  fetchUncertaintySummary,
  runMonteCarlo,
} from '../../services/api';
import { ErrorBanner } from '../common/ErrorBanner';
import { LoadingBlock } from '../common/LoadingBlock';

interface Page5UncertaintyAnalysisProps {
  utilities: UtilityRecord[];
  corridorId: string;
  onNavigateToTwin: () => void;
  onNavigateToConflict: () => void;
}

export const Page5UncertaintyAnalysis: React.FC<Page5UncertaintyAnalysisProps> = ({
  utilities,
  corridorId,
  onNavigateToTwin,
  onNavigateToConflict,
}) => {
  const [selectedUtilId, setSelectedUtilId] = useState<string>(utilities[0]?.id || '');
  const [simHorizUnc, setSimHorizUnc] = useState<number>(
    utilities[0]?.horizontal_uncertainty_m ?? 0.45
  );
  const [simVertUnc, setSimVertUnc] = useState<number>(
    utilities[0]?.vertical_uncertainty_m ?? 0.25
  );
  const [simNominalDist, setSimNominalDist] = useState<number>(1.2);

  const [utilExplain, setUtilExplain] = useState<UtilityUncertaintyResponse | null>(null);
  const [qlSpecsData, setQlSpecsData] = useState<QlSpecsResponse | null>(null);
  const [summaryData, setSummaryData] = useState<UncertaintySummaryResponse | null>(null);
  const [mcResult, setMcResult] = useState<MonteCarloResult | null>(null);

  const [loadingInit, setLoadingInit] = useState<boolean>(true);
  const [loadingMc, setLoadingMc] = useState<boolean>(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  // Sync selected utility when corridor/utilities change
  useEffect(() => {
    if (utilities.length === 0) {
      setSelectedUtilId('');
      setUtilExplain(null);
      return;
    }
    const existing = utilities.find((u) => u.id === selectedUtilId);
    const target = existing || utilities[0];
    if (target.id !== selectedUtilId) {
      setSelectedUtilId(target.id);
    }
    setSimHorizUnc(target.horizontal_uncertainty_m);
    setSimVertUnc(target.vertical_uncertainty_m);
  }, [utilities]);

  const selectedUtil = useMemo(
    () => utilities.find((u) => u.id === selectedUtilId) || utilities[0] || null,
    [utilities, selectedUtilId]
  );

  // Update sliders when user picks a different utility
  const handleSelectUtil = (id: string) => {
    setSelectedUtilId(id);
    const found = utilities.find((u) => u.id === id);
    if (found) {
      setSimHorizUnc(found.horizontal_uncertainty_m);
      setSimVertUnc(found.vertical_uncertainty_m);
    }
  };

  const loadStaticAndSummary = useCallback(async () => {
    setLoadingInit(true);
    setErrorMsg(null);
    try {
      const [qlRes, sumRes] = await Promise.all([
        fetchQlSpecs(),
        fetchUncertaintySummary(corridorId),
      ]);
      setQlSpecsData(qlRes);
      setSummaryData(sumRes);
    } catch (err: any) {
      setErrorMsg(err.message || 'Failed to load uncertainty specifications');
    } finally {
      setLoadingInit(false);
    }
  }, [corridorId]);

  useEffect(() => {
    loadStaticAndSummary();
  }, [loadStaticAndSummary]);

  // Fetch backend confidence explanation for selected utility
  const loadUtilityExplain = useCallback(async () => {
    if (!selectedUtilId) return;
    setErrorMsg(null);
    try {
      const data = await fetchUncertaintyForUtility(selectedUtilId);
      setUtilExplain(data);
    } catch (err: any) {
      setErrorMsg(err.message || 'Failed to load utility confidence explanation');
    }
  }, [selectedUtilId]);

  useEffect(() => {
    loadUtilityExplain();
  }, [loadUtilityExplain]);

  // Debounced (250ms) Monte Carlo API call
  useEffect(() => {
    if (!selectedUtil) return;
    const catMeta =
      UTILITY_CATEGORIES[selectedUtil.category] || UTILITY_CATEGORIES.water;
    const pipeRadius = Math.max(0.025, (selectedUtil.diameter_mm || 200) / 2000);

    const timer = setTimeout(() => {
      setLoadingMc(true);
      runMonteCarlo({
        nominal_distance_m: simNominalDist,
        pipe_radius_m: pipeRadius,
        clearance_threshold_m: catMeta.clearanceThresholdM,
        horizontal_unc_m: Math.max(0.01, simHorizUnc),
        vertical_unc_m: Math.max(0.01, simVertUnc),
        iterations: 1000,
        seed: 42,
      })
        .then((res) => setMcResult(res))
        .catch((err) => setErrorMsg(err.message || 'Monte Carlo simulation failed'))
        .finally(() => setLoadingMc(false));
    }, 250);

    return () => clearTimeout(timer);
  }, [selectedUtil, simHorizUnc, simVertUnc, simNominalDist]);

  const maxHistCount = useMemo(() => {
    if (!mcResult?.distance_histogram?.length) return 1;
    return Math.max(1, ...mcResult.distance_histogram.map((b) => b.count));
  }, [mcResult]);

  if (loadingInit && !qlSpecsData) {
    return (
      <div className="p-8 max-w-[1640px] mx-auto">
        <LoadingBlock message="Loading ASCE 38-22 uncertainty model and corridor statistics..." />
      </div>
    );
  }

  return (
    <div className="p-6 lg:p-8 max-w-[1640px] mx-auto space-y-6 bg-[#f8fafc] text-slate-800 min-h-[calc(100vh-64px)]">
      {/* Header */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 pb-4 border-b border-slate-200">
        <div>
          <div className="flex flex-wrap items-center gap-2.5">
            <h1 className="text-xl lg:text-2xl font-bold text-slate-900 tracking-tight">
              5. Mathematically Explainable Uncertainty &amp; Confidence Model
            </h1>
            <span className="px-2.5 py-0.5 rounded-full text-xs font-semibold bg-purple-100 text-purple-700 border border-purple-200 whitespace-nowrap">
              ASCE 38-22 Standard
            </span>
          </div>
          <p className="text-sm text-slate-500 mt-1">
            Multi-factor confidence decomposition, corridor dispersion summary, and live Monte Carlo spatial simulation.
          </p>
        </div>

        <div className="flex items-center gap-2.5 shrink-0">
          <button
            onClick={onNavigateToTwin}
            className="px-3.5 py-2 rounded-xl bg-white hover:bg-slate-50 border border-slate-300 text-slate-700 font-semibold text-xs flex items-center gap-2 shadow-sm transition-all whitespace-nowrap"
          >
            <Box className="w-3.5 h-3.5 text-blue-600" />
            <span>View 3D Ellipsoids</span>
          </button>
          <button
            onClick={onNavigateToConflict}
            className="px-4 py-2 rounded-xl bg-amber-600 hover:bg-amber-700 text-white font-semibold text-xs flex items-center gap-2 shadow-sm transition-all whitespace-nowrap"
          >
            <AlertTriangle className="w-3.5 h-3.5" />
            <span>Excavation Simulator</span>
          </button>
        </div>
      </div>

      {errorMsg && (
        <ErrorBanner
          message={errorMsg}
          onRetry={() => {
            loadStaticAndSummary();
            loadUtilityExplain();
          }}
        />
      )}

      {/* Corridor Summary Strip */}
      {summaryData && summaryData.overall.count > 0 && (
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
          <div className="bg-white rounded-2xl p-4 border border-slate-200 shadow-sm">
            <p className="text-[11px] font-semibold text-slate-500 uppercase tracking-wider">
              Corridor Utilities
            </p>
            <p className="text-2xl font-extrabold text-slate-900 mt-1 font-mono">
              {summaryData.overall.count}
            </p>
            <p className="text-[11px] text-slate-400 mt-0.5">
              Mean confidence {(summaryData.overall.mean_confidence * 100).toFixed(1)}%
            </p>
          </div>
          <div className="bg-white rounded-2xl p-4 border border-slate-200 shadow-sm">
            <p className="text-[11px] font-semibold text-slate-500 uppercase tracking-wider">
              Mean Horizontal σ_h
            </p>
            <p className="text-2xl font-extrabold text-blue-700 mt-1 font-mono">
              ±{summaryData.overall.mean_horiz_unc_m.toFixed(2)} m
            </p>
            <p className="text-[11px] text-slate-400 mt-0.5 font-mono">
              Range {summaryData.overall.min_horiz_unc_m.toFixed(2)}–{summaryData.overall.max_horiz_unc_m.toFixed(2)} m
            </p>
          </div>
          <div className="bg-white rounded-2xl p-4 border border-slate-200 shadow-sm">
            <p className="text-[11px] font-semibold text-slate-500 uppercase tracking-wider">
              Mean Vertical σ_z
            </p>
            <p className="text-2xl font-extrabold text-indigo-700 mt-1 font-mono">
              ±{summaryData.overall.mean_vert_unc_m.toFixed(2)} m
            </p>
            <p className="text-[11px] text-slate-400 mt-0.5 font-mono">
              Range {summaryData.overall.min_vert_unc_m.toFixed(2)}–{summaryData.overall.max_vert_unc_m.toFixed(2)} m
            </p>
          </div>
          <div className="bg-white rounded-2xl p-4 border border-slate-200 shadow-sm">
            <p className="text-[11px] font-semibold text-slate-500 uppercase tracking-wider">
              Quality Level Split
            </p>
            <div className="flex flex-wrap gap-1.5 mt-2">
              {Object.entries(summaryData.by_ql).map(([ql, stat]) => (
                <span
                  key={ql}
                  className="text-[11px] font-mono px-2 py-0.5 rounded bg-slate-100 border border-slate-200 text-slate-800"
                >
                  {ql}: {stat.count}
                </span>
              ))}
            </div>
          </div>
        </div>
      )}

      {/* Mathematical Formula Card */}
      <div className="bg-slate-900 rounded-2xl p-6 text-white border border-slate-800 shadow-md">
        <div className="flex items-start justify-between gap-4">
          <div className="space-y-2">
            <span className="text-xs font-mono text-indigo-400 uppercase tracking-widest font-semibold">
              Multi-Factor Composite Confidence Index
            </span>
            <div className="text-base md:text-lg font-mono text-slate-100 bg-slate-800/80 p-3.5 rounded-xl border border-slate-700/80 leading-relaxed overflow-x-auto">
              S<sub>conf</sub> = 0.25·R<sub>s</sub> + 0.15·C<sub>attr</sub> + 0.15·e<sup>−0.015·Δt</sup> + 0.25·(1 − σ<sub>h</sub> / 2.0) + 0.20·(1 − σ<sub>z</sub> / 1.0)
            </div>
            <p className="text-xs text-slate-400 pt-1">
              Where <code className="text-slate-200">R_s</code> = dataset reliability weight,{' '}
              <code className="text-slate-200">C_attr</code> = attribute completeness,{' '}
              <code className="text-slate-200">Δt</code> = asset age in years, and{' '}
              <code className="text-slate-200">σ_h, σ_z</code> = horizontal/vertical positional standard deviations (m).
            </p>
          </div>
          <div className="hidden lg:flex w-12 h-12 rounded-2xl bg-indigo-500/20 text-indigo-400 items-center justify-center border border-indigo-500/30 shrink-0">
            <Activity className="w-6 h-6" />
          </div>
        </div>
      </div>

      {/* Empty State if no utilities */}
      {utilities.length === 0 ? (
        <div className="bg-white rounded-2xl p-10 border border-slate-200 text-center space-y-2 shadow-sm">
          <Info className="w-8 h-8 text-slate-400 mx-auto" />
          <h3 className="text-sm font-bold text-slate-900">
            No Utilities Found in Active Corridor
          </h3>
          <p className="text-xs text-slate-500 max-w-md mx-auto">
            Select another corridor in the header or enable demonstration data to inspect per-utility confidence decompositions and run Monte Carlo simulations.
          </p>
        </div>
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
          {/* Left: Real Utility Confidence Breakdown */}
          <div className="lg:col-span-6 bg-white rounded-2xl p-6 border border-slate-200/90 shadow-sm space-y-5">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 pb-3 border-b border-slate-100">
              <h3 className="font-bold text-slate-900 text-sm">
                Utility Confidence Factor Breakdown
              </h3>
              <select
                value={selectedUtilId}
                onChange={(e) => handleSelectUtil(e.target.value)}
                className="text-xs bg-slate-50 border border-slate-200 rounded-lg px-2.5 py-1.5 font-medium text-slate-700"
              >
                {utilities.map((u) => (
                  <option key={u.id} value={u.id}>
                    {u.utility_code} ({u.asce_quality_level})
                  </option>
                ))}
              </select>
            </div>

            {utilExplain ? (
              <div className="space-y-4">
                <div className="flex items-center justify-between bg-slate-50 p-4 rounded-xl border border-slate-200">
                  <div>
                    <div className="text-xs text-slate-500 font-semibold">
                      Computed Composite Score
                    </div>
                    <div className="text-3xl font-extrabold font-mono text-slate-900 mt-0.5">
                      {(utilExplain.computed_score * 100).toFixed(1)}%
                    </div>
                    <div className="text-[11px] text-slate-500 mt-1 font-mono">
                      Stored: {(utilExplain.stored_score * 100).toFixed(1)}% • Δ ={' '}
                      {utilExplain.delta >= 0 ? '+' : ''}
                      {(utilExplain.delta * 100).toFixed(2)} pp
                    </div>
                  </div>
                  <div className="text-right space-y-1">
                    <span
                      className={`inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-bold border ${
                        utilExplain.confidence_class === 'High'
                          ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
                          : utilExplain.confidence_class === 'Medium'
                          ? 'bg-amber-50 text-amber-700 border-amber-200'
                          : 'bg-rose-50 text-rose-700 border-rose-200'
                      }`}
                    >
                      {utilExplain.confidence_class === 'High' ? (
                        <ShieldCheck className="w-3.5 h-3.5" />
                      ) : (
                        <ShieldAlert className="w-3.5 h-3.5" />
                      )}
                      {utilExplain.confidence_class} Confidence
                    </span>
                    <div className="text-[11px] text-slate-500 font-mono">
                      {utilExplain.asce_quality_level} • 95% Envelope: ±
                      {utilExplain.envelope_semi_axes_95.dx}m H / ±
                      {utilExplain.envelope_semi_axes_95.dz}m Z
                    </div>
                  </div>
                </div>

                {/* Live Term-by-Term Mathematical Breakdown */}
                <div className="space-y-2.5 text-xs">
                  {utilExplain.terms.map((t) => (
                    <div
                      key={t.symbol}
                      className="flex items-center justify-between p-2.5 rounded-xl bg-slate-50 border border-slate-100"
                    >
                      <div>
                        <span className="text-slate-700 font-semibold">{t.name}</span>
                        <span className="ml-2 text-[11px] font-mono text-slate-400">
                          ({t.symbol} = {t.raw_value.toFixed(3)})
                        </span>
                      </div>
                      <span className="font-mono font-bold text-slate-900">
                        {t.weight.toFixed(2)} × {t.raw_value.toFixed(2)} = +
                        {t.contribution.toFixed(3)}
                      </span>
                    </div>
                  ))}
                  <div className="flex items-center justify-between pt-2 border-t border-slate-200 text-xs font-mono">
                    <span className="text-slate-500 font-semibold">Sum of Contributions</span>
                    <span className="font-bold text-blue-700">
                      {utilExplain.raw_sum.toFixed(4)} → Clamped {utilExplain.computed_score.toFixed(3)}
                    </span>
                  </div>
                </div>
              </div>
            ) : (
              <LoadingBlock message="Loading utility breakdown..." />
            )}
          </div>

          {/* Right: Interactive Monte Carlo Dispersion Simulator */}
          <div className="lg:col-span-6 bg-white rounded-2xl p-6 border border-slate-200/90 shadow-sm space-y-5">
            <div className="flex items-center justify-between pb-3 border-b border-slate-100">
              <div className="flex items-center gap-2">
                <Sliders className="w-4 h-4 text-blue-600" />
                <h3 className="font-bold text-slate-900 text-sm">
                  Monte Carlo Spatial Dispersion Simulator (N = 1,000)
                </h3>
              </div>
              {loadingMc && (
                <span className="text-[11px] font-mono text-blue-600 animate-pulse">
                  Simulating...
                </span>
              )}
            </div>

            <div className="space-y-4">
              <div>
                <div className="flex justify-between text-xs font-semibold mb-1">
                  <span>Nominal Trench Separation</span>
                  <span className="font-mono text-slate-900">{simNominalDist.toFixed(2)} m</span>
                </div>
                <input
                  type="range"
                  min={0.2}
                  max={4.0}
                  step={0.05}
                  value={simNominalDist}
                  onChange={(e) => setSimNominalDist(parseFloat(e.target.value))}
                  className="w-full accent-slate-800 cursor-pointer"
                />
              </div>

              <div>
                <div className="flex justify-between text-xs font-semibold mb-1">
                  <span>Horizontal Uncertainty (σ_h)</span>
                  <span className="font-mono text-blue-600">±{simHorizUnc.toFixed(2)} m</span>
                </div>
                <input
                  type="range"
                  min={0.05}
                  max={1.8}
                  step={0.05}
                  value={simHorizUnc}
                  onChange={(e) => setSimHorizUnc(parseFloat(e.target.value))}
                  className="w-full accent-blue-600 cursor-pointer"
                />
              </div>

              <div>
                <div className="flex justify-between text-xs font-semibold mb-1">
                  <span>Vertical Depth Uncertainty (σ_z)</span>
                  <span className="font-mono text-purple-600">±{simVertUnc.toFixed(2)} m</span>
                </div>
                <input
                  type="range"
                  min={0.04}
                  max={1.0}
                  step={0.02}
                  value={simVertUnc}
                  onChange={(e) => setSimVertUnc(parseFloat(e.target.value))}
                  className="w-full accent-purple-600 cursor-pointer"
                />
              </div>
            </div>

            {mcResult && (
              <>
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 pt-1">
                  <div className="p-3 bg-slate-50 rounded-xl border border-slate-200 text-center">
                    <div className="text-[10px] font-semibold text-slate-500 uppercase">
                      Direct Strike P
                    </div>
                    <div className="text-lg font-extrabold font-mono text-rose-600 mt-0.5">
                      {(mcResult.direct_strike_probability * 100).toFixed(1)}%
                    </div>
                  </div>
                  <div className="p-3 bg-slate-50 rounded-xl border border-slate-200 text-center">
                    <div className="text-[10px] font-semibold text-slate-500 uppercase">
                      Clearance Breach
                    </div>
                    <div className="text-lg font-extrabold font-mono text-amber-600 mt-0.5">
                      {(mcResult.clearance_violation_probability * 100).toFixed(1)}%
                    </div>
                  </div>
                  <div className="p-3 bg-slate-50 rounded-xl border border-slate-200 text-center">
                    <div className="text-[10px] font-semibold text-slate-500 uppercase">
                      Median Dist
                    </div>
                    <div className="text-lg font-extrabold font-mono text-slate-900 mt-0.5">
                      {mcResult.median_simulated_distance_m.toFixed(2)} m
                    </div>
                  </div>
                  <div className="p-3 bg-slate-50 rounded-xl border border-slate-200 text-center">
                    <div className="text-[10px] font-semibold text-slate-500 uppercase">
                      P95 Worst-Case
                    </div>
                    <div className="text-lg font-extrabold font-mono text-indigo-700 mt-0.5">
                      {mcResult.p95_worst_case_distance_m.toFixed(2)} m
                    </div>
                  </div>
                </div>

                {/* Simulated Distance Histogram */}
                <div className="p-3.5 bg-slate-50 rounded-xl border border-slate-200 space-y-2">
                  <div className="flex items-center justify-between text-[11px] font-semibold text-slate-600">
                    <span className="flex items-center gap-1.5">
                      <BarChart3 className="w-3.5 h-3.5 text-blue-600" />
                      Simulated Perturbed Clearance Distribution
                    </span>
                    <span className="font-mono text-slate-400">
                      Min: {mcResult.min_simulated_distance_m.toFixed(2)}m • Seed {mcResult.seed}
                    </span>
                  </div>
                  <div className="flex items-end gap-1.5 h-20 pt-2">
                    {mcResult.distance_histogram.map((b, i) => {
                      const heightPct = Math.max(4, Math.round((b.count / maxHistCount) * 100));
                      return (
                        <div
                          key={i}
                          className="flex-1 flex flex-col items-center justify-end h-full group"
                          title={`${b.bin_label}: ${b.count} trials`}
                        >
                          <div
                            className="w-full rounded-t bg-blue-500/80 group-hover:bg-blue-600 transition-all"
                            style={{ height: `${heightPct}%` }}
                          />
                        </div>
                      );
                    })}
                  </div>
                  <div className="flex justify-between text-[10px] font-mono text-slate-400">
                    <span>{mcResult.distance_histogram[0]?.bin_start.toFixed(2)}m</span>
                    <span>
                      {mcResult.distance_histogram[mcResult.distance_histogram.length - 1]?.bin_end.toFixed(2)}m
                    </span>
                  </div>
                </div>
              </>
            )}
          </div>
        </div>
      )}

      {/* ASCE 38-22 Quality Levels Matrix from Backend */}
      {qlSpecsData && (
        <div className="bg-white rounded-2xl p-6 border border-slate-200/90 shadow-sm space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="font-bold text-slate-900 text-sm">
              ASCE 38-22 Quality Levels &amp; Tolerance Reference (Backend Spec)
            </h3>
            <span className="text-[11px] font-mono text-slate-500">
              Thresholds: High ≥ {(qlSpecsData.confidence_thresholds.High * 100).toFixed(0)}% • Medium ≥{' '}
              {(qlSpecsData.confidence_thresholds.Medium * 100).toFixed(0)}% • Low &lt;{' '}
              {(qlSpecsData.confidence_thresholds.Medium * 100).toFixed(0)}%
            </span>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            {Object.entries(qlSpecsData.ql_specs).map(([ql, spec]) => {
              const colorMap: Record<string, string> = {
                'QL-A': 'bg-emerald-50 border-emerald-200 text-emerald-800',
                'QL-B': 'bg-blue-50 border-blue-200 text-blue-800',
                'QL-C': 'bg-amber-50 border-amber-200 text-amber-800',
                'QL-D': 'bg-rose-50 border-rose-200 text-rose-800',
              };
              const cardCls = colorMap[ql] || 'bg-slate-50 border-slate-200 text-slate-800';
              return (
                <div
                  key={ql}
                  className={`p-4 rounded-xl border ${cardCls} flex flex-col justify-between`}
                >
                  <div>
                    <div className="flex items-center justify-between font-bold text-sm">
                      <span>{ql}</span>
                      <span className="text-xs font-mono">
                        σ_h ≤ ±{spec.max_horizontal_uncertainty_m.toFixed(2)}m
                      </span>
                    </div>
                    <div className="text-xs font-semibold mt-1">{spec.verification_class}</div>
                    <p className="text-[11px] opacity-90 mt-1.5 leading-snug">
                      {spec.description}
                    </p>
                  </div>
                  <div className="mt-3 pt-2 border-t border-current/15 flex items-center justify-between text-[11px] font-mono">
                    <span>σ_z ≤ ±{spec.max_vertical_uncertainty_m.toFixed(2)}m</span>
                    <span>R_s = {(spec.base_reliability * 100).toFixed(0)}%</span>
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      )}
    </div>
  );
};
