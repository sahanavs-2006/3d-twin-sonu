import React, { useCallback, useEffect, useState } from 'react';
import {
  FlaskConical,
  RefreshCw,
  CheckCircle2,
  BarChart,
  Activity,
  ShieldAlert,
  Cpu,
  Layers,
  Database,
  Download,
  Copy,
  Check,
} from 'lucide-react';
import {
  fetchAllExperiments,
  fetchSingleExperiment,
} from '../../services/api';
import { CorridorItem } from '../../types/infrastructure';
import { ErrorBanner } from '../common/ErrorBanner';
import { LoadingBlock } from '../common/LoadingBlock';

interface Page9ResearchValidationProps {
  corridorId: string;
  corridorName: string;
  corridors: CorridorItem[];
  utilityCount: number;
}

export const Page9ResearchValidation: React.FC<Page9ResearchValidationProps> = ({
  corridorId,
  corridorName,
  corridors,
  utilityCount,
}) => {
  const [experiments, setExperiments] = useState<any>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [activeExp, setActiveExp] = useState<number>(1);
  const [useDefaultSeed, setUseDefaultSeed] = useState<boolean>(true);
  const [customSeed, setCustomSeed] = useState<number | undefined>(undefined);
  const [exp6CorridorId, setExp6CorridorId] = useState<string>(corridorId);
  const [copiedLatex, setCopiedLatex] = useState<string | null>(null);

  useEffect(() => {
    setExp6CorridorId(corridorId);
  }, [corridorId]);

  const loadAllExperiments = useCallback(
    async (seedOverride?: number, targetCorridor?: string) => {
      setLoading(true);
      setErrorMsg(null);
      try {
        const data = await fetchAllExperiments(
          seedOverride,
          targetCorridor || exp6CorridorId
        );
        setExperiments(data);
      } catch (err: any) {
        setErrorMsg(err.message || 'Failed to load validation experiments');
      } finally {
        setLoading(false);
      }
    },
    [exp6CorridorId]
  );

  useEffect(() => {
    loadAllExperiments(useDefaultSeed ? undefined : customSeed, exp6CorridorId);
  }, [corridorId]);

  const handleRerunAll = () => {
    if (useDefaultSeed) {
      setCustomSeed(undefined);
      loadAllExperiments(undefined, exp6CorridorId);
    } else {
      const nextSeed = Math.floor(100 + Math.random() * 9000);
      setCustomSeed(nextSeed);
      loadAllExperiments(nextSeed, exp6CorridorId);
    }
  };

  const handleRefreshSingle = async () => {
    const seedToUse = useDefaultSeed
      ? undefined
      : Math.floor(100 + Math.random() * 9000);
    if (seedToUse !== undefined) setCustomSeed(seedToUse);
    setLoading(true);
    setErrorMsg(null);
    try {
      const res = await fetchSingleExperiment(activeExp, seedToUse, exp6CorridorId);
      setExperiments((prev: any) => ({
        ...(prev || {}),
        [`experiment_${activeExp}`]: res,
      }));
    } catch (err: any) {
      setErrorMsg(err.message || `Failed to refresh Experiment ${activeExp}`);
    } finally {
      setLoading(false);
    }
  };

  const handleExp6CorridorChange = async (newCorridorId: string) => {
    setExp6CorridorId(newCorridorId);
    setLoading(true);
    setErrorMsg(null);
    try {
      const res = await fetchSingleExperiment(
        6,
        useDefaultSeed ? undefined : customSeed,
        newCorridorId
      );
      setExperiments((prev: any) => ({
        ...(prev || {}),
        experiment_6: res,
      }));
    } catch (err: any) {
      setErrorMsg(err.message || 'Failed to run Experiment 6 for corridor');
    } finally {
      setLoading(false);
    }
  };

  const handleExportAllJson = () => {
    if (!experiments) return;
    const blob = new Blob([JSON.stringify(experiments, null, 2)], {
      type: 'application/json',
    });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `RVCE_Validation_Experiments_${exp6CorridorId}.json`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const copyLatex = (key: string, latex: string) => {
    navigator.clipboard.writeText(latex);
    setCopiedLatex(key);
    setTimeout(() => setCopiedLatex(null), 2000);
  };

  const exp1 = experiments?.experiment_1;
  const exp2 = experiments?.experiment_2;
  const exp3 = experiments?.experiment_3;
  const exp4 = experiments?.experiment_4;
  const exp5 = experiments?.experiment_5;
  const exp6 = experiments?.experiment_6;

  const activeData = experiments?.[`experiment_${activeExp}`];

  const expTabs = [
    { id: 1, title: 'Exp 1: Data Fusion RMSE', icon: Layers },
    { id: 2, title: 'Exp 2: Ellipsoid Calibration', icon: Activity },
    { id: 3, title: 'Exp 3: False Negatives', icon: ShieldAlert },
    { id: 4, title: 'Exp 4: ML Benchmark', icon: Cpu },
    { id: 5, title: 'Exp 5: Sensitivity Grid', icon: BarChart },
    { id: 6, title: 'Exp 6: Omission Impact', icon: Database },
  ];

  // Helper for Exp 5 heatmap cell color
  const heatColor = (prob: number) => {
    if (prob >= 0.5) return 'bg-rose-100 text-rose-900 border-rose-200';
    if (prob >= 0.2) return 'bg-amber-100 text-amber-900 border-amber-200';
    return 'bg-emerald-50 text-emerald-800 border-emerald-200';
  };

  return (
    <div className="p-6 lg:p-8 max-w-[1640px] mx-auto space-y-6 bg-[#f8fafc] text-slate-800 min-h-[calc(100vh-64px)]">
      {/* Header */}
      <div className="flex flex-col xl:flex-row xl:items-center justify-between gap-4 pb-4 border-b border-slate-200">
        <div>
          <div className="flex flex-wrap items-center gap-2.5">
            <h1 className="text-xl lg:text-2xl font-bold text-slate-900 tracking-tight">
              9. Research Validation &amp; Reproducible Experimental Suite
            </h1>
            <span className="px-2.5 py-0.5 rounded-full text-xs font-semibold bg-indigo-100 text-indigo-700 border border-indigo-200 whitespace-nowrap">
              6 Empirical Benchmarks
            </span>
          </div>
          <p className="text-sm text-slate-500 mt-1">
            Live backend evaluation across{' '}
            <span className="font-semibold text-slate-700">{corridorName}</span> ({utilityCount} utilities).
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5 shrink-0">
          <label className="inline-flex items-center gap-2 px-3 py-2 rounded-xl bg-white border border-slate-200 text-xs font-medium text-slate-700 cursor-pointer shadow-sm">
            <input
              type="checkbox"
              checked={useDefaultSeed}
              onChange={(e) => setUseDefaultSeed(e.target.checked)}
              className="accent-indigo-600 rounded"
            />
            <span>Use fixed reproducible seeds</span>
          </label>
          <button
            onClick={handleRefreshSingle}
            disabled={loading}
            className="px-3.5 py-2 rounded-xl bg-white hover:bg-slate-50 border border-slate-300 text-slate-700 font-semibold text-xs flex items-center gap-1.5 shadow-sm transition-all whitespace-nowrap"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
            <span>Refresh Exp {activeExp}</span>
          </button>
          <button
            onClick={handleRerunAll}
            disabled={loading}
            className="px-4 py-2 rounded-xl bg-indigo-600 hover:bg-indigo-700 disabled:bg-slate-400 text-white font-semibold text-xs flex items-center gap-2 shadow-sm transition-all whitespace-nowrap"
          >
            <FlaskConical className="w-3.5 h-3.5" />
            <span>Re-run All Experiments</span>
          </button>
          <button
            onClick={handleExportAllJson}
            disabled={!experiments}
            className="px-3.5 py-2 rounded-xl bg-slate-900 hover:bg-slate-800 disabled:bg-slate-400 text-white font-semibold text-xs flex items-center gap-1.5 shadow-sm transition-all whitespace-nowrap"
          >
            <Download className="w-3.5 h-3.5 text-sky-400" />
            <span>Export JSON</span>
          </button>
        </div>
      </div>

      {errorMsg && (
        <ErrorBanner
          message={errorMsg}
          onRetry={() => loadAllExperiments(useDefaultSeed ? undefined : customSeed, exp6CorridorId)}
        />
      )}

      {/* Experiment Selector Tabs */}
      <div className="flex flex-wrap gap-2">
        {expTabs.map((t) => {
          const Icon = t.icon;
          const isSel = activeExp === t.id;
          return (
            <button
              key={t.id}
              onClick={() => setActiveExp(t.id)}
              className={`px-3.5 py-2.5 rounded-xl text-xs font-bold flex items-center gap-2 transition-all border ${
                isSel
                  ? 'bg-slate-900 text-white border-slate-900 shadow-md'
                  : 'bg-white text-slate-600 border-slate-200 hover:bg-slate-50'
              }`}
            >
              <Icon className={`w-4 h-4 ${isSel ? 'text-indigo-400' : 'text-slate-400'}`} />
              <span>{t.title}</span>
            </button>
          );
        })}
      </div>

      {/* Main Content */}
      {loading && !activeData ? (
        <LoadingBlock message={`Running Experiment ${activeExp} on backend...`} />
      ) : activeData ? (
        <div className="bg-white rounded-2xl p-6 lg:p-7 border border-slate-200/90 shadow-sm space-y-6">
          {/* Dynamic Experiment Metadata Banner */}
          <div className="flex flex-wrap items-center justify-between gap-2 pb-3 border-b border-slate-100 text-[11px] font-mono text-slate-500">
            <span>
              Experiment #{activeData.experiment_id} • Sample Size N = {activeData.n ?? '—'} • Seed: {activeData.seed}
            </span>
            <span>
              Generated: {activeData.generated_at ? new Date(activeData.generated_at).toLocaleString() : '—'}
            </span>
          </div>

          {/* EXP 1: DATA FUSION */}
          {activeExp === 1 && exp1 && (
            <div className="space-y-6">
              <div className="flex flex-col md:flex-row md:items-center justify-between gap-3">
                <div>
                  <h2 className="text-lg font-bold text-slate-900">{exp1.name}</h2>
                  <p className="text-xs text-slate-500 mt-1">{exp1.description}</p>
                </div>
                <div className="flex items-center gap-2 shrink-0">
                  <div className="px-4 py-2 rounded-xl bg-emerald-50 border border-emerald-200 text-emerald-800 font-mono text-xs font-bold">
                    RMSE Reduction: −{exp1.variance_reduction_percent}%
                  </div>
                  <button
                    onClick={() => {
                      const rows = (exp1.sources || [])
                        .map((s: any) => `${s.label} & ${s.quality_level} & ${s.rmse_m.toFixed(4)} \\\\`)
                        .join('\n');
                      copyLatex(
                        'exp1',
                        `\\begin{tabular}{llc}\n\\hline\nSource & Quality Level & 3D RMSE (m) \\\\\n\\hline\n${rows}\n\\hline\n\\end{tabular}`
                      );
                    }}
                    className="px-3 py-2 rounded-xl bg-slate-100 hover:bg-slate-200 text-slate-700 text-xs font-semibold inline-flex items-center gap-1.5"
                  >
                    {copiedLatex === 'exp1' ? <Check className="w-3.5 h-3.5 text-emerald-600" /> : <Copy className="w-3.5 h-3.5" />}
                    <span>{copiedLatex === 'exp1' ? 'Copied LaTeX' : 'Copy LaTeX'}</span>
                  </button>
                </div>
              </div>

              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs border border-slate-200 rounded-xl overflow-hidden">
                  <thead className="bg-slate-50 text-slate-600 font-semibold uppercase tracking-wider text-[11px] border-b border-slate-200">
                    <tr>
                      <th className="py-3.5 px-4">Data Source</th>
                      <th className="py-3.5 px-4">ASCE Quality Level</th>
                      <th className="py-3.5 px-4">3D RMSE Bar</th>
                      <th className="py-3.5 px-4 text-right font-mono">Mean 3D RMSE (m)</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100 font-medium">
                    {(exp1.sources || []).map((src: any) => {
                      const maxRmse = Math.max(...(exp1.sources || []).map((x: any) => x.rmse_m), 0.1);
                      const pct = Math.round((src.rmse_m / maxRmse) * 100);
                      const isFused = src.label.includes('Fused');
                      return (
                        <tr key={src.label} className={isFused ? 'bg-blue-50/60 font-bold text-slate-900' : ''}>
                          <td className="py-3.5 px-4">{src.label}</td>
                          <td className="py-3.5 px-4 font-mono text-[11px]">{src.quality_level}</td>
                          <td className="py-3.5 px-4 w-56">
                            <div className="h-2.5 rounded-full bg-slate-100 overflow-hidden">
                              <div
                                className={`h-full rounded-full ${isFused ? 'bg-emerald-500' : 'bg-blue-500'}`}
                                style={{ width: `${pct}%` }}
                              />
                            </div>
                          </td>
                          <td className="py-3.5 px-4 text-right font-mono font-bold">
                            {src.rmse_m.toFixed(4)} m
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>

              <div className="p-4 bg-slate-900 text-slate-200 rounded-xl text-xs flex items-center gap-3">
                <CheckCircle2 className="w-5 h-5 text-emerald-400 shrink-0" />
                <span>{exp1.conclusion}</span>
              </div>
            </div>
          )}

          {/* EXP 2: UNCERTAINTY CALIBRATION */}
          {activeExp === 2 && exp2 && (
            <div className="space-y-6">
              <div className="flex flex-col md:flex-row md:items-center justify-between gap-2">
                <div>
                  <h2 className="text-lg font-bold text-slate-900">{exp2.name}</h2>
                  <p className="text-xs text-slate-500 mt-1">{exp2.description}</p>
                </div>
                <span
                  className={`px-3 py-1.5 rounded-xl border text-xs font-bold ${
                    exp2.calibration_status.startsWith('Well-Calibrated')
                      ? 'bg-emerald-50 border-emerald-200 text-emerald-700'
                      : 'bg-amber-50 border-amber-200 text-amber-800'
                  }`}
                >
                  {exp2.calibration_status}
                </span>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-3 gap-5">
                <div className="p-5 bg-slate-50 rounded-2xl border border-slate-200 text-center">
                  <div className="text-xs font-semibold text-slate-500 uppercase">Horizontal Coverage (2.448σ)</div>
                  <div className="text-3xl font-extrabold font-mono text-blue-600 mt-2">
                    {exp2.empirical_coverage_percentages.horizontal_coverage}%
                  </div>
                </div>
                <div className="p-5 bg-slate-50 rounded-2xl border border-slate-200 text-center">
                  <div className="text-xs font-semibold text-slate-500 uppercase">Vertical Coverage (1.96σ)</div>
                  <div className="text-3xl font-extrabold font-mono text-purple-600 mt-2">
                    {exp2.empirical_coverage_percentages.vertical_coverage}%
                  </div>
                </div>
                <div className="p-5 bg-slate-900 text-white rounded-2xl border border-slate-800 text-center">
                  <div className="text-xs font-semibold text-slate-400 uppercase">Joint 3D Mahalanobis (χ²₃)</div>
                  <div className="text-3xl font-extrabold font-mono text-emerald-400 mt-2">
                    {exp2.empirical_coverage_percentages.joint_3d_envelope_coverage}%
                  </div>
                </div>
              </div>

              {/* Calibration Curve SVG */}
              {exp2.calibration_curve && (
                <div className="p-5 bg-slate-50 rounded-2xl border border-slate-200 space-y-3">
                  <div className="flex items-center justify-between text-xs font-bold text-slate-800">
                    <span>Empirical vs Nominal Calibration Curve (50% – 99%)</span>
                    <span className="font-mono text-[11px] text-slate-500">Dashed = Ideal y=x</span>
                  </div>
                  <div className="flex flex-col md:flex-row gap-6 items-center">
                    <svg viewBox="0 0 260 180" className="w-full max-w-sm bg-white rounded-xl border border-slate-200 p-2">
                      {/* Ideal y=x diagonal */}
                      <line x1="30" y1="150" x2="240" y2="20" stroke="#94a3b8" strokeDasharray="4 4" strokeWidth="1.5" />
                      {/* Joint empirical polyline */}
                      <polyline
                        fill="none"
                        stroke="#2563eb"
                        strokeWidth="2.5"
                        points={exp2.calibration_curve
                          .map((pt: any) => {
                            const x = 30 + ((pt.nominal_pct - 45) / 55) * 210;
                            const y = 150 - ((pt.empirical_joint_pct - 45) / 55) * 130;
                            return `${x.toFixed(1)},${y.toFixed(1)}`;
                          })
                          .join(' ')}
                      />
                      {exp2.calibration_curve.map((pt: any) => {
                        const x = 30 + ((pt.nominal_pct - 45) / 55) * 210;
                        const y = 150 - ((pt.empirical_joint_pct - 45) / 55) * 130;
                        return (
                          <g key={pt.nominal_pct}>
                            <circle cx={x} cy={y} r="3.5" fill="#1d4ed8" />
                            <text x={x} y="168" fontSize="8" textAnchor="middle" fill="#64748b">
                              {pt.nominal_pct}%
                            </text>
                          </g>
                        );
                      })}
                    </svg>
                    <table className="flex-1 w-full text-xs border border-slate-200 bg-white rounded-xl overflow-hidden">
                      <thead className="bg-slate-50 text-[10px] uppercase text-slate-500">
                        <tr>
                          <th className="py-2 px-3">Nominal</th>
                          <th className="py-2 px-3 text-right">Horiz</th>
                          <th className="py-2 px-3 text-right">Vert</th>
                          <th className="py-2 px-3 text-right">Joint 3D</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100 font-mono text-[11px]">
                        {exp2.calibration_curve.map((row: any) => (
                          <tr key={row.nominal_pct}>
                            <td className="py-1.5 px-3 font-bold">{row.nominal_pct}%</td>
                            <td className="py-1.5 px-3 text-right">{row.empirical_horiz_pct}%</td>
                            <td className="py-1.5 px-3 text-right">{row.empirical_vert_pct}%</td>
                            <td className="py-1.5 px-3 text-right font-bold text-blue-700">{row.empirical_joint_pct}%</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              )}

              <div className="p-4 bg-slate-900 text-slate-200 rounded-xl text-xs flex items-center gap-3">
                <CheckCircle2 className="w-5 h-5 text-emerald-400 shrink-0" />
                <span>{exp2.conclusion}</span>
              </div>
            </div>
          )}

          {/* EXP 3: FALSE NEGATIVES & THREE-DETECTOR COMPARISON */}
          {activeExp === 3 && exp3 && (
            <div className="space-y-6">
              <div className="flex flex-col md:flex-row md:items-center justify-between gap-2">
                <div>
                  <h2 className="text-lg font-bold text-slate-900">{exp3.name}</h2>
                  <p className="text-xs text-slate-500 mt-1">
                    Evaluated {exp3.scenarios_evaluated} randomized scenarios ({exp3.ground_truth_collisions} ground-truth collisions).
                  </p>
                </div>
                <span className="px-3 py-1.5 rounded-xl bg-emerald-50 border border-emerald-200 text-emerald-700 text-xs font-bold">
                  {exp3.metrics.false_negative_prevention_rate_percent}% Nominal False Negatives Prevented
                </span>
              </div>

              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs border border-slate-200 rounded-xl overflow-hidden">
                  <thead className="bg-slate-50 text-slate-600 font-semibold uppercase text-[11px] border-b border-slate-200">
                    <tr>
                      <th className="py-3 px-4">Detector</th>
                      <th className="py-3 px-4 text-right">TP</th>
                      <th className="py-3 px-4 text-right">FP</th>
                      <th className="py-3 px-4 text-right">FN (Missed)</th>
                      <th className="py-3 px-4 text-right">TN</th>
                      <th className="py-3 px-4 text-right">Recall</th>
                      <th className="py-3 px-4 text-right">Precision</th>
                      <th className="py-3 px-4 text-right">FNR</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100 font-mono text-[11.5px]">
                    {[
                      { label: 'Nominal Intersection Only', d: exp3.detectors.nominal_intersection },
                      { label: 'Nominal + Clearance Buffer', d: exp3.detectors.nominal_plus_clearance },
                      { label: 'Uncertainty-Aware (Monte Carlo P ≥ 0.25)', d: exp3.detectors.uncertainty_aware, best: true },
                    ].map((row) => (
                      <tr key={row.label} className={row.best ? 'bg-blue-50/60 font-bold' : ''}>
                        <td className="py-3 px-4 font-sans font-bold text-slate-900">{row.label}</td>
                        <td className="py-3 px-4 text-right">{row.d.tp}</td>
                        <td className="py-3 px-4 text-right">{row.d.fp}</td>
                        <td className="py-3 px-4 text-right font-bold text-rose-600 bg-rose-50/50">
                          {row.d.fn}
                        </td>
                        <td className="py-3 px-4 text-right">{row.d.tn}</td>
                        <td className="py-3 px-4 text-right font-bold text-emerald-700">{row.d.recall}%</td>
                        <td className="py-3 px-4 text-right">{row.d.precision}%</td>
                        <td className="py-3 px-4 text-right text-rose-700">{row.d.fnr}%</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              <div className="p-4 bg-slate-900 text-slate-200 rounded-xl text-xs flex items-center gap-3">
                <ShieldAlert className="w-5 h-5 text-amber-400 shrink-0" />
                <span>{exp3.critical_finding}</span>
              </div>
            </div>
          )}

          {/* EXP 4: ML BENCHMARK */}
          {activeExp === 4 && exp4 && (
            <div className="space-y-6">
              <div className="flex flex-col md:flex-row md:items-center justify-between gap-2">
                <div>
                  <h2 className="text-lg font-bold text-slate-900">{exp4.name}</h2>
                  <p className="text-xs text-slate-500 mt-1">{exp4.description}</p>
                </div>
                <button
                  onClick={() => {
                    const rows = Object.entries(exp4.benchmark_data)
                      .map(
                        ([name, m]: [string, any]) =>
                          `${name} & ${(m.accuracy * 100).toFixed(1)}\\% & ${(m.f1_score * 100).toFixed(1)}\\% & ${m.roc_auc.toFixed(3)} \\\\`
                      )
                      .join('\n');
                    copyLatex(
                      'exp4',
                      `\\begin{tabular}{lccc}\n\\hline\nModel & Accuracy & Macro-F1 & ROC-AUC \\\\\n\\hline\n${rows}\n\\hline\n\\end{tabular}`
                    );
                  }}
                  className="px-3 py-2 rounded-xl bg-slate-100 hover:bg-slate-200 text-slate-700 text-xs font-semibold inline-flex items-center gap-1.5 self-start"
                >
                  {copiedLatex === 'exp4' ? <Check className="w-3.5 h-3.5 text-emerald-600" /> : <Copy className="w-3.5 h-3.5" />}
                  <span>{copiedLatex === 'exp4' ? 'Copied LaTeX' : 'Copy LaTeX'}</span>
                </button>
              </div>

              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs border border-slate-200 rounded-xl overflow-hidden">
                  <thead className="bg-slate-50 text-slate-600 font-semibold uppercase tracking-wider text-[11px] border-b border-slate-200">
                    <tr>
                      <th className="py-3.5 px-4">Model</th>
                      <th className="py-3.5 px-4 text-right font-mono">Accuracy</th>
                      <th className="py-3.5 px-4 text-right font-mono">5-Fold CV</th>
                      <th className="py-3.5 px-4 text-right font-mono">Macro-F1</th>
                      <th className="py-3.5 px-4 text-right font-mono">ROC-AUC</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100 font-mono text-[11.5px]">
                    {Object.entries(exp4.benchmark_data).map(([name, metrics]: [string, any]) => (
                      <tr key={name} className="hover:bg-slate-50">
                        <td className="py-3.5 px-4 font-sans font-bold text-slate-900">{name}</td>
                        <td className="py-3.5 px-4 text-right font-bold">{(metrics.accuracy * 100).toFixed(1)}%</td>
                        <td className="py-3.5 px-4 text-right text-slate-600">
                          {(metrics.cv_mean * 100).toFixed(1)}±{(metrics.cv_std * 100).toFixed(1)}%
                        </td>
                        <td className="py-3.5 px-4 text-right">{(metrics.f1_score * 100).toFixed(1)}%</td>
                        <td className="py-3.5 px-4 text-right font-bold text-blue-600">{metrics.roc_auc.toFixed(3)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              <div className="p-4 bg-slate-900 text-slate-200 rounded-xl text-xs flex items-center gap-3">
                <Cpu className="w-5 h-5 text-indigo-400 shrink-0" />
                <span>{exp4.verdict}</span>
              </div>
            </div>
          )}

          {/* EXP 5: SENSITIVITY HEATMAP */}
          {activeExp === 5 && exp5 && (
            <div className="space-y-6">
              <div>
                <h2 className="text-lg font-bold text-slate-900">{exp5.name}</h2>
                <p className="text-xs text-slate-500 mt-1">{exp5.description}</p>
              </div>

              <div className="overflow-x-auto">
                <table className="w-full text-center text-xs border border-slate-200 rounded-xl overflow-hidden">
                  <thead className="bg-slate-50 text-slate-600 font-semibold uppercase tracking-wider text-[11px] border-b border-slate-200">
                    <tr>
                      <th className="py-3 px-4 text-left">Horiz σ_h \ Vert σ_z</th>
                      {(exp5.vertical_uncertainties || []).map((v: number) => (
                        <th key={v} className="py-3 px-4 font-mono">
                          σ_z = {v.toFixed(2)} m
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100 font-mono text-[11.5px]">
                    {exp5.grid.map((row: any) => (
                      <tr key={row.horizontal_uncertainty_m}>
                        <td className="py-3 px-4 text-left font-bold text-slate-900 bg-slate-50">
                          σ_h = {row.horizontal_uncertainty_m.toFixed(2)} m
                        </td>
                        {row.depth_sensitivities.map((cell: any, idx: number) => (
                          <td
                            key={idx}
                            className={`py-3 px-4 font-bold border ${heatColor(cell.conflict_probability)}`}
                          >
                            {(cell.conflict_probability * 100).toFixed(1)}%
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              <div className="p-4 bg-slate-900 text-slate-200 rounded-xl text-xs flex items-center gap-3">
                <BarChart className="w-5 h-5 text-sky-400 shrink-0" />
                <span>{exp5.sensitivity_takeaway}</span>
              </div>
            </div>
          )}

          {/* EXP 6: MISSING RECORDS IMPACT */}
          {activeExp === 6 && exp6 && (
            <div className="space-y-6">
              <div className="flex flex-col md:flex-row md:items-center justify-between gap-3">
                <div>
                  <h2 className="text-lg font-bold text-slate-900">{exp6.name}</h2>
                  <p className="text-xs text-slate-500 mt-1">{exp6.description}</p>
                </div>
                <div className="flex items-center gap-2 text-xs">
                  <span className="font-semibold text-slate-500">Corridor:</span>
                  <select
                    value={exp6CorridorId}
                    onChange={(e) => handleExp6CorridorChange(e.target.value)}
                    className="bg-slate-50 border border-slate-200 rounded-xl px-3 py-1.5 font-medium text-slate-800"
                  >
                    {corridors.map((c) => (
                      <option key={c.id} value={c.id}>
                        {c.name}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs border border-slate-200 rounded-xl overflow-hidden">
                  <thead className="bg-slate-50 text-slate-600 font-semibold uppercase tracking-wider text-[11px] border-b border-slate-200">
                    <tr>
                      <th className="py-3.5 px-4">Omission Scenario</th>
                      <th className="py-3.5 px-4">Omitted Layer</th>
                      <th className="py-3.5 px-4 text-right font-mono">Mean Risk Index</th>
                      <th className="py-3.5 px-4 text-right font-mono">Strike Rate</th>
                      <th className="py-3.5 px-4 text-right font-mono">Safety Score</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100 font-medium">
                    {exp6.scenarios.map((sc: any, i: number) => (
                      <tr key={i} className={i === 0 ? 'bg-emerald-50/40' : ''}>
                        <td className="py-3.5 px-4 font-bold text-slate-900">{sc.scenario}</td>
                        <td className="py-3.5 px-4 font-mono text-[11px] text-slate-600">{sc.omitted_layer}</td>
                        <td className="py-3.5 px-4 text-right font-mono">{sc.unmitigated_risk_index}</td>
                        <td className="py-3.5 px-4 text-right font-mono font-bold text-rose-600">
                          {(sc.incident_strike_rate * 100).toFixed(1)}%
                        </td>
                        <td className="py-3.5 px-4 text-right font-mono font-bold text-slate-900">
                          {sc.safety_score}%
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              <div className="p-4 bg-slate-900 text-slate-200 rounded-xl text-xs flex items-center gap-3">
                <Database className="w-5 h-5 text-indigo-400 shrink-0" />
                <span>{exp6.research_recommendation}</span>
              </div>
            </div>
          )}
        </div>
      ) : null}
    </div>
  );
};
