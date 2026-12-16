import React, { useCallback, useEffect, useMemo, useState } from 'react';
import {
  BrainCircuit,
  BarChart3,
  Sliders,
  Layers,
  CheckCircle2,
  FlaskConical,
  Cpu,
  ArrowRight,
  Info,
} from 'lucide-react';
import {
  fetchModelBenchmarks,
  predictRisk,
} from '../../services/api';
import {
  ModelBenchmarksResponse,
  RiskPredictionResult,
  SimulationResponse,
  UtilityRecord,
  UtilityType,
} from '../../types/infrastructure';
import { ErrorBanner } from '../common/ErrorBanner';
import { LoadingBlock } from '../common/LoadingBlock';

interface Page7AIRiskPredictionProps {
  corridorName: string;
  utilities: UtilityRecord[];
  simulationResult?: SimulationResponse | null;
  onNavigateToRecommendations: () => void;
  onNavigateToExperiments: () => void;
}

export const Page7AIRiskPrediction: React.FC<Page7AIRiskPredictionProps> = ({
  corridorName,
  utilities,
  simulationResult,
  onNavigateToRecommendations,
  onNavigateToExperiments,
}) => {
  const [benchmarks, setBenchmarks] = useState<ModelBenchmarksResponse | null>(null);
  const [selectedModelKey, setSelectedModelKey] = useState<string>('Random Forest (Ensemble)');
  const [loadingBench, setLoadingBench] = useState<boolean>(true);
  const [benchError, setBenchError] = useState<string | null>(null);

  // Single Utility Risk Evaluator form state
  const [selectedPresetUtilId, setSelectedPresetUtilId] = useState<string>('');
  const [simCategory, setSimCategory] = useState<UtilityType>('electrical');
  const [simDistance, setSimDistance] = useState<number>(0.8);
  const [simExcDepth, setSimExcDepth] = useState<number>(1.8);
  const [simUtilDepth, setSimUtilDepth] = useState<number>(1.2);
  const [simHorizUnc, setSimHorizUnc] = useState<number>(0.85);
  const [simVertUnc, setSimVertUnc] = useState<number>(0.40);
  const [simConfidence, setSimConfidence] = useState<number>(0.65);
  const [simDiameterMm, setSimDiameterMm] = useState<number>(110);
  const [simNearbyCount, setSimNearbyCount] = useState<number>(Math.max(1, utilities.length || 3));

  const [prediction, setPrediction] = useState<RiskPredictionResult | null>(null);
  const [loadingPred, setLoadingPred] = useState<boolean>(false);
  const [predError, setPredError] = useState<string | null>(null);

  const loadBenchmarks = useCallback(async () => {
    setLoadingBench(true);
    setBenchError(null);
    try {
      const data = await fetchModelBenchmarks();
      setBenchmarks(data);
      const keys = Object.keys(data.models || {});
      if (keys.length > 0 && !keys.includes(selectedModelKey)) {
        setSelectedModelKey(keys[0]);
      }
    } catch (err: any) {
      setBenchError(err.message || 'Failed to load AI model benchmarks');
    } finally {
      setLoadingBench(false);
    }
  }, []);

  useEffect(() => {
    loadBenchmarks();
  }, [loadBenchmarks]);

  // Pre-fill from a corridor utility
  const handleLoadFromUtility = (utilId: string) => {
    setSelectedPresetUtilId(utilId);
    const u = utilities.find((item) => item.id === utilId);
    if (!u) return;

    setSimCategory(u.category);
    setSimUtilDepth(u.nominal_depth_m);
    setSimHorizUnc(u.horizontal_uncertainty_m);
    setSimVertUnc(u.vertical_uncertainty_m);
    setSimConfidence(u.confidence_score);
    setSimDiameterMm(u.diameter_mm || 200);
    setSimNearbyCount(Math.max(1, utilities.length));

    // Use last simulation's nominal distance & trench depth if available
    const conflictMatch = simulationResult?.conflicts?.find((c) => c.utility_id === u.id);
    if (conflictMatch) {
      setSimDistance(conflictMatch.nominal_distance_m);
    }
    if (simulationResult?.excavation_parameters?.depth_m) {
      setSimExcDepth(simulationResult.excavation_parameters.depth_m);
    }
  };

  // Debounced live call to POST /api/predict-risk
  useEffect(() => {
    const timer = setTimeout(() => {
      setLoadingPred(true);
      setPredError(null);
      predictRisk({
        utility_category: simCategory,
        nominal_distance_m: simDistance,
        excavation_depth_m: simExcDepth,
        utility_depth_m: simUtilDepth,
        horizontal_unc_m: simHorizUnc,
        vertical_unc_m: simVertUnc,
        confidence_score: simConfidence,
        diameter_mm: simDiameterMm,
        nearby_utilities_count: simNearbyCount,
      })
        .then((res) => setPrediction(res))
        .catch((err) => setPredError(err.message || 'Risk prediction failed'))
        .finally(() => setLoadingPred(false));
    }, 250);

    return () => clearTimeout(timer);
  }, [
    simCategory,
    simDistance,
    simExcDepth,
    simUtilDepth,
    simHorizUnc,
    simVertUnc,
    simConfidence,
    simDiameterMm,
    simNearbyCount,
  ]);

  const maxFeaturePct = useMemo(() => {
    if (!benchmarks?.feature_importance?.length) return 1;
    return Math.max(1, ...benchmarks.feature_importance.map((f) => f.percentage));
  }, [benchmarks]);

  const selectedModelMetrics = benchmarks?.models?.[selectedModelKey] || null;
  const classLabels = benchmarks?.labels || ['Low', 'Medium', 'High'];

  const maxExplainAbs = useMemo(() => {
    if (!prediction?.local_explainability?.length) return 1;
    return Math.max(1, ...prediction.local_explainability.map((e) => Math.abs(e.contribution)));
  }, [prediction]);

  return (
    <div className="p-6 lg:p-8 max-w-[1640px] mx-auto space-y-6 bg-[#f8fafc] text-slate-800 min-h-[calc(100vh-64px)]">
      {/* Header */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 pb-4 border-b border-slate-200">
        <div>
          <div className="flex flex-wrap items-center gap-2.5">
            <h1 className="text-xl lg:text-2xl font-bold text-slate-900 tracking-tight">
              7. AI-Based Excavation Risk Prediction &amp; Explainability
            </h1>
            <span className="px-2.5 py-0.5 rounded-full text-xs font-semibold bg-indigo-100 text-indigo-700 border border-indigo-200 whitespace-nowrap">
              Explainable ML Engine
            </span>
          </div>
          <p className="text-sm text-slate-500 mt-1">
            Multi-model classifier benchmarking, 5-fold stratified cross-validation, and live perturbation feature attributions for{' '}
            <span className="font-semibold text-slate-700">{corridorName}</span>.
          </p>
        </div>

        <div className="flex items-center gap-2.5 shrink-0">
          <button
            onClick={onNavigateToExperiments}
            className="px-3.5 py-2 rounded-xl bg-white hover:bg-slate-50 border border-slate-300 text-slate-700 font-semibold text-xs flex items-center gap-2 shadow-sm transition-all whitespace-nowrap"
          >
            <FlaskConical className="w-3.5 h-3.5 text-blue-600" />
            <span>Research Validation</span>
          </button>
          <button
            onClick={onNavigateToRecommendations}
            className="px-4 py-2 rounded-xl bg-blue-600 hover:bg-blue-700 text-white font-semibold text-xs flex items-center gap-2 shadow-sm transition-all whitespace-nowrap"
          >
            <span>Decision Support</span>
            <ArrowRight className="w-3.5 h-3.5" />
          </button>
        </div>
      </div>

      {benchError && <ErrorBanner message={benchError} onRetry={loadBenchmarks} />}
      {predError && <ErrorBanner message={predError} title="Risk Prediction API Error" />}

      {/* Benchmarks Section */}
      {loadingBench ? (
        <LoadingBlock message="Loading calibrated ML benchmarks and 5-fold CV metrics..." />
      ) : benchmarks ? (
        <>
          {/* Dataset Split & Class Distribution Bar */}
          <div className="bg-white rounded-2xl p-4 border border-slate-200/90 shadow-sm flex flex-wrap items-center justify-between gap-4 text-xs">
            <div className="flex flex-wrap items-center gap-3">
              <span className="font-bold text-slate-900">
                Calibrated Dataset: {benchmarks.n_train + benchmarks.n_test} Scenarios
              </span>
              <span className="font-mono text-slate-500">
                Train: {benchmarks.n_train} • Stratified Test: {benchmarks.n_test} • Seed: {benchmarks.seed}
              </span>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              {Object.entries(benchmarks.class_distribution).map(([cls, info]) => (
                <span
                  key={cls}
                  className={`px-2.5 py-1 rounded-full font-mono text-[11px] font-semibold border ${
                    cls === 'High'
                      ? 'bg-rose-50 text-rose-700 border-rose-200'
                      : cls === 'Medium'
                      ? 'bg-amber-50 text-amber-700 border-amber-200'
                      : 'bg-emerald-50 text-emerald-700 border-emerald-200'
                  }`}
                >
                  {cls}: {info.count} ({info.percentage}%)
                </span>
              ))}
            </div>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
            {/* Left: Model Performance Comparison Table */}
            <div className="lg:col-span-7 bg-white rounded-2xl p-6 border border-slate-200/90 shadow-sm space-y-5">
              <div className="flex items-center justify-between pb-3 border-b border-slate-100">
                <div className="flex items-center gap-2">
                  <Cpu className="w-4 h-4 text-indigo-600" />
                  <h3 className="font-bold text-slate-900 text-sm">
                    Multi-Model Classification Benchmark (Test + 5-Fold CV)
                  </h3>
                </div>
                <span className="text-[11px] font-mono text-slate-500">
                  Macro-Averaged Metrics
                </span>
              </div>

              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="bg-slate-50 border-b border-slate-200 text-slate-600 font-semibold uppercase tracking-wider text-[10px]">
                    <tr>
                      <th className="py-3 px-3">Model</th>
                      <th className="py-3 px-3 text-right">Test Acc</th>
                      <th className="py-3 px-3 text-right">5-Fold CV</th>
                      <th className="py-3 px-3 text-right">Macro F1</th>
                      <th className="py-3 px-3 text-right">ROC-AUC</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100 font-mono text-[11.5px]">
                    {Object.entries(benchmarks.models).map(([name, m]) => {
                      const isSel = name === selectedModelKey;
                      return (
                        <tr
                          key={name}
                          onClick={() => setSelectedModelKey(name)}
                          className={`cursor-pointer transition-colors ${
                            isSel ? 'bg-indigo-50/70' : 'hover:bg-slate-50'
                          }`}
                        >
                          <td className="py-3 px-3 font-sans font-bold text-slate-900 flex items-center gap-2">
                            {isSel && (
                              <CheckCircle2 className="w-3.5 h-3.5 text-indigo-600 shrink-0" />
                            )}
                            <span>{name}</span>
                          </td>
                          <td className="py-3 px-3 text-right font-bold text-slate-900">
                            {(m.accuracy * 100).toFixed(1)}%
                          </td>
                          <td className="py-3 px-3 text-right text-slate-600">
                            {(m.cv_mean * 100).toFixed(1)}±{(m.cv_std * 100).toFixed(1)}%
                          </td>
                          <td className="py-3 px-3 text-right text-slate-700">
                            {(m.f1_score * 100).toFixed(1)}%
                          </td>
                          <td className="py-3 px-3 text-right font-bold text-blue-600">
                            {m.roc_auc.toFixed(3)}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>

              {/* Feature Importance (Gini) */}
              <div className="pt-2 space-y-3">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-bold text-slate-800 flex items-center gap-1.5">
                    <BarChart3 className="w-3.5 h-3.5 text-blue-600" />
                    Global Feature Importance (Random Forest Gini)
                  </span>
                </div>
                <div className="space-y-2">
                  {benchmarks.feature_importance.map((f) => {
                    const widthPct = Math.round((f.percentage / maxFeaturePct) * 100);
                    return (
                      <div key={f.feature} className="space-y-1">
                        <div className="flex justify-between text-[11px] font-medium">
                          <span className="text-slate-700">{f.feature}</span>
                          <span className="font-mono font-bold text-slate-900">
                            {f.percentage.toFixed(1)}%
                          </span>
                        </div>
                        <div className="h-2 rounded-full bg-slate-100 overflow-hidden">
                          <div
                            className="h-full rounded-full bg-gradient-to-r from-blue-600 to-indigo-500"
                            style={{ width: `${widthPct}%` }}
                          />
                        </div>
                      </div>
                    );
                  })}
                </div>
              </div>
            </div>

            {/* Right: 3x3 Confusion Matrix & Per-Class Metrics */}
            <div className="lg:col-span-5 bg-white rounded-2xl p-6 border border-slate-200/90 shadow-sm space-y-5">
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 pb-3 border-b border-slate-100">
                <h3 className="font-bold text-slate-900 text-sm">
                  3×3 Confusion Matrix &amp; Class Metrics
                </h3>
                <select
                  value={selectedModelKey}
                  onChange={(e) => setSelectedModelKey(e.target.value)}
                  className="text-xs bg-slate-50 border border-slate-200 rounded-lg px-2.5 py-1.5 font-medium text-slate-700"
                >
                  {Object.keys(benchmarks.models).map((k) => (
                    <option key={k} value={k}>
                      {k}
                    </option>
                  ))}
                </select>
              </div>

              {selectedModelMetrics && (
                <>
                  <div>
                    <div className="text-center text-[10px] font-bold uppercase tracking-wider text-slate-500 mb-2">
                      Predicted Class (Columns)
                    </div>
                    <div className="flex items-center gap-2">
                      <div className="text-[10px] font-bold uppercase tracking-wider text-slate-500 -rotate-90 w-4 shrink-0 text-center whitespace-nowrap">
                        Actual
                      </div>
                      <div className="flex-1 overflow-x-auto">
                        <table className="w-full text-center text-xs border-collapse">
                          <thead>
                            <tr>
                              <th className="p-2 text-[10px] text-slate-400"></th>
                              {classLabels.map((lbl) => (
                                <th
                                  key={lbl}
                                  className="p-2 text-[11px] font-bold text-slate-700 bg-slate-50 border border-slate-200"
                                >
                                  {lbl}
                                </th>
                              ))}
                            </tr>
                          </thead>
                          <tbody>
                            {selectedModelMetrics.confusion_matrix.map((row, rIdx) => (
                              <tr key={rIdx}>
                                <th className="p-2 text-[11px] font-bold text-slate-700 bg-slate-50 border border-slate-200 text-left">
                                  {classLabels[rIdx]}
                                </th>
                                {row.map((val, cIdx) => {
                                  const isDiag = rIdx === cIdx;
                                  return (
                                    <td
                                      key={cIdx}
                                      className={`p-3 font-mono font-bold border border-slate-200 ${
                                        isDiag
                                          ? 'bg-emerald-50 text-emerald-800'
                                          : val > 0
                                          ? 'bg-rose-50/70 text-rose-700'
                                          : 'bg-white text-slate-400'
                                      }`}
                                    >
                                      {val}
                                    </td>
                                  );
                                })}
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    </div>
                  </div>

                  {/* Per-class Precision / Recall / F1 */}
                  <div className="space-y-2 pt-2">
                    <div className="text-xs font-bold text-slate-800">
                      Per-Class Evaluation ({selectedModelKey})
                    </div>
                    <table className="w-full text-xs text-left border border-slate-200 rounded-xl overflow-hidden">
                      <thead className="bg-slate-50 text-[10px] uppercase text-slate-500">
                        <tr>
                          <th className="py-2 px-3">Class</th>
                          <th className="py-2 px-3 text-right">Precision</th>
                          <th className="py-2 px-3 text-right">Recall</th>
                          <th className="py-2 px-3 text-right">F1</th>
                          <th className="py-2 px-3 text-right">Support</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100 font-mono text-[11px]">
                        {classLabels.map((lbl) => {
                          const pc = selectedModelMetrics.per_class[lbl];
                          if (!pc) return null;
                          return (
                            <tr key={lbl}>
                              <td className="py-2 px-3 font-sans font-bold text-slate-800">
                                {lbl}
                              </td>
                              <td className="py-2 px-3 text-right">
                                {(pc.precision * 100).toFixed(1)}%
                              </td>
                              <td className="py-2 px-3 text-right">
                                {(pc.recall * 100).toFixed(1)}%
                              </td>
                              <td className="py-2 px-3 text-right font-bold">
                                {(pc.f1_score * 100).toFixed(1)}%
                              </td>
                              <td className="py-2 px-3 text-right text-slate-500">
                                {pc.support}
                              </td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>
                </>
              )}
            </div>
          </div>
        </>
      ) : null}

      {/* Single Utility Risk Evaluator (Live API) */}
      <div className="bg-white rounded-2xl p-6 border border-slate-200/90 shadow-sm space-y-5">
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-3 pb-3 border-b border-slate-100">
          <div className="flex items-center gap-2.5">
            <Sliders className="w-4 h-4 text-blue-600" />
            <div>
              <h3 className="font-bold text-slate-900 text-sm">
                Single Utility Risk Evaluator (Live Backend Inference)
              </h3>
              <p className="text-[11px] text-slate-500">
                Executes POST /api/predict-risk with perturbation-based local feature attributions.
              </p>
            </div>
          </div>

          {/* Load from Corridor Utility dropdown */}
          <div className="flex items-center gap-2">
            <Layers className="w-3.5 h-3.5 text-slate-400" />
            <select
              value={selectedPresetUtilId}
              onChange={(e) => handleLoadFromUtility(e.target.value)}
              className="text-xs bg-slate-50 border border-slate-200 rounded-xl px-3 py-1.5 font-medium text-slate-700"
            >
              <option value="">Load from corridor utility...</option>
              {utilities.map((u) => (
                <option key={u.id} value={u.id}>
                  {u.utility_code} ({u.category}, {u.asce_quality_level})
                </option>
              ))}
            </select>
          </div>
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
          {/* Input Controls (all 8 model inputs) */}
          <div className="lg:col-span-5 grid grid-cols-1 sm:grid-cols-2 gap-4 text-xs">
            <div>
              <label className="block font-semibold text-slate-600 mb-1">
                Utility Category
              </label>
              <select
                value={simCategory}
                onChange={(e) => setSimCategory(e.target.value as UtilityType)}
                className="w-full bg-slate-50 border border-slate-200 rounded-xl p-2 text-slate-800 font-medium"
              >
                <option value="gas">Gas Pipeline (0.98)</option>
                <option value="electrical">11kV Electrical (0.95)</option>
                <option value="water">Water Main (0.65)</option>
                <option value="drainage">Drainage / Sewer (0.55)</option>
              </select>
            </div>

            <div>
              <label className="block font-semibold text-slate-600 mb-1">
                Diameter (mm): <span className="font-mono text-slate-900">{simDiameterMm}</span>
              </label>
              <input
                type="number"
                min={50}
                max={2000}
                step={25}
                value={simDiameterMm}
                onChange={(e) => setSimDiameterMm(Math.max(50, Number(e.target.value)))}
                className="w-full bg-slate-50 border border-slate-200 rounded-xl p-2 font-mono text-slate-800"
              />
            </div>

            <div>
              <div className="flex justify-between font-semibold text-slate-600 mb-1">
                <span>Nominal Distance</span>
                <span className="font-mono text-slate-900">{simDistance.toFixed(2)} m</span>
              </div>
              <input
                type="range"
                min={0.0}
                max={5.0}
                step={0.1}
                value={simDistance}
                onChange={(e) => setSimDistance(parseFloat(e.target.value))}
                className="w-full accent-blue-600"
              />
            </div>

            <div>
              <div className="flex justify-between font-semibold text-slate-600 mb-1">
                <span>Trench Depth</span>
                <span className="font-mono text-slate-900">{simExcDepth.toFixed(2)} m</span>
              </div>
              <input
                type="range"
                min={0.4}
                max={5.0}
                step={0.1}
                value={simExcDepth}
                onChange={(e) => setSimExcDepth(parseFloat(e.target.value))}
                className="w-full accent-blue-600"
              />
            </div>

            <div>
              <div className="flex justify-between font-semibold text-slate-600 mb-1">
                <span>Utility Burial Depth</span>
                <span className="font-mono text-slate-900">{simUtilDepth.toFixed(2)} m</span>
              </div>
              <input
                type="range"
                min={0.5}
                max={5.0}
                step={0.1}
                value={simUtilDepth}
                onChange={(e) => setSimUtilDepth(parseFloat(e.target.value))}
                className="w-full accent-slate-700"
              />
            </div>

            <div>
              <div className="flex justify-between font-semibold text-slate-600 mb-1">
                <span>Horizontal σ_h</span>
                <span className="font-mono text-slate-900">±{simHorizUnc.toFixed(2)} m</span>
              </div>
              <input
                type="range"
                min={0.05}
                max={1.8}
                step={0.05}
                value={simHorizUnc}
                onChange={(e) => setSimHorizUnc(parseFloat(e.target.value))}
                className="w-full accent-purple-600"
              />
            </div>

            <div>
              <div className="flex justify-between font-semibold text-slate-600 mb-1">
                <span>Vertical σ_z</span>
                <span className="font-mono text-slate-900">±{simVertUnc.toFixed(2)} m</span>
              </div>
              <input
                type="range"
                min={0.04}
                max={1.0}
                step={0.02}
                value={simVertUnc}
                onChange={(e) => setSimVertUnc(parseFloat(e.target.value))}
                className="w-full accent-purple-600"
              />
            </div>

            <div>
              <div className="flex justify-between font-semibold text-slate-600 mb-1">
                <span>Data Confidence</span>
                <span className="font-mono text-slate-900">{(simConfidence * 100).toFixed(0)}%</span>
              </div>
              <input
                type="range"
                min={0.2}
                max={0.99}
                step={0.01}
                value={simConfidence}
                onChange={(e) => setSimConfidence(parseFloat(e.target.value))}
                className="w-full accent-emerald-600"
              />
            </div>

            <div className="sm:col-span-2">
              <div className="flex justify-between font-semibold text-slate-600 mb-1">
                <span>Nearby Utilities Count</span>
                <span className="font-mono text-slate-900">{simNearbyCount}</span>
              </div>
              <input
                type="range"
                min={1}
                max={12}
                step={1}
                value={simNearbyCount}
                onChange={(e) => setSimNearbyCount(parseInt(e.target.value, 10))}
                className="w-full accent-slate-700"
              />
            </div>
          </div>

          {/* Prediction Result + Local Explainability */}
          <div className="lg:col-span-7 space-y-4">
            {prediction ? (
              <>
                <div className="p-5 rounded-2xl bg-slate-900 text-white space-y-4">
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <div>
                      <div className="text-[11px] font-mono text-slate-400 uppercase">
                        Blended Risk Assessment • {prediction.model_version}
                      </div>
                      <div className="flex items-baseline gap-3 mt-1">
                        <span
                          className={`text-2xl font-extrabold ${
                            prediction.predicted_risk_level === 'High'
                              ? 'text-rose-400'
                              : prediction.predicted_risk_level === 'Medium'
                              ? 'text-amber-400'
                              : 'text-emerald-400'
                          }`}
                        >
                          {prediction.predicted_risk_level.toUpperCase()} RISK
                        </span>
                        <span className="font-mono text-xl font-bold text-white">
                          ({prediction.risk_score}/100)
                        </span>
                      </div>
                    </div>
                    <div className="text-right font-mono text-xs space-y-0.5">
                      <div className="text-slate-300">
                        Rule Baseline: <span className="font-bold text-white">{prediction.rule_based_baseline_score}</span>
                      </div>
                      <div className="text-slate-400">
                        ML Confidence: {(prediction.ml_confidence * 100).toFixed(1)}%
                      </div>
                    </div>
                  </div>

                  {/* Three-Bar Class Probability Chart */}
                  <div className="grid grid-cols-3 gap-3 pt-1">
                    {([
                      { label: 'Low', val: prediction.probabilities.low, bar: 'bg-emerald-400' },
                      { label: 'Medium', val: prediction.probabilities.medium, bar: 'bg-amber-400' },
                      { label: 'High', val: prediction.probabilities.high, bar: 'bg-rose-400' },
                    ] as const).map((item) => (
                      <div key={item.label} className="bg-slate-800/80 p-2.5 rounded-xl border border-slate-700">
                        <div className="flex justify-between text-[11px] font-mono mb-1">
                          <span className="text-slate-300">{item.label}</span>
                          <span className="font-bold">{(item.val * 100).toFixed(1)}%</span>
                        </div>
                        <div className="h-2 rounded-full bg-slate-700 overflow-hidden">
                          <div
                            className={`h-full rounded-full ${item.bar}`}
                            style={{ width: `${Math.round(item.val * 100)}%` }}
                          />
                        </div>
                      </div>
                    ))}
                  </div>

                  <div className="p-3 rounded-xl bg-slate-800 border border-slate-700 text-xs text-slate-200 flex items-center gap-2">
                    <Info className="w-4 h-4 text-sky-400 shrink-0" />
                    <span>{prediction.engineering_risk_verdict}</span>
                    {loadingPred && (
                      <span className="ml-auto text-[10px] font-mono text-sky-400">Updating...</span>
                    )}
                  </div>
                </div>

                {/* Signed Local Feature Attributions */}
                <div className="p-4 rounded-2xl bg-slate-50 border border-slate-200 space-y-2.5">
                  <div className="flex items-center justify-between text-xs">
                    <span className="font-bold text-slate-800">
                      Local Feature Attributions (Δ P(High) vs Training Mean)
                    </span>
                    <span className="text-[11px] font-mono text-slate-500">
                      Percentage Points (pp)
                    </span>
                  </div>
                  <div className="space-y-2">
                    {prediction.local_explainability.map((item) => {
                      const pct = Math.min(100, Math.round((Math.abs(item.contribution) / maxExplainAbs) * 100));
                      const isInc = item.contribution > 0;
                      return (
                        <div key={item.feature} className="grid grid-cols-12 items-center gap-2 text-[11px]">
                          <div className="col-span-5 font-medium text-slate-700 truncate" title={item.feature}>
                            {item.feature}
                          </div>
                          <div className="col-span-5 h-2.5 bg-slate-200 rounded-full overflow-hidden">
                            <div
                              className={`h-full rounded-full ${
                                isInc ? 'bg-rose-500' : 'bg-emerald-500'
                              }`}
                              style={{ width: `${Math.max(2, pct)}%` }}
                            />
                          </div>
                          <div
                            className={`col-span-2 text-right font-mono font-bold ${
                              isInc ? 'text-rose-600' : item.contribution < 0 ? 'text-emerald-600' : 'text-slate-500'
                            }`}
                          >
                            {item.contribution > 0 ? '+' : ''}
                            {item.contribution.toFixed(1)} pp
                          </div>
                        </div>
                      );
                    })}
                  </div>
                </div>
              </>
            ) : (
              <LoadingBlock message="Computing risk prediction..." />
            )}
          </div>
        </div>
      </div>
    </div>
  );
};
