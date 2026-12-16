import React, { useCallback, useEffect, useState } from 'react';
import {
  FileCheck2,
  ShieldAlert,
  Download,
  Printer,
  FlaskConical,
  Box,
  CheckCircle2,
  Sliders,
  RefreshCw,
  FileSpreadsheet,
  TrendingDown,
} from 'lucide-react';
import {
  CorridorItem,
  DecisionSupportResponse,
  SimulationResponse,
  UtilityRecord,
} from '../../types/infrastructure';
import { fetchDecisionSupport } from '../../services/api';
import { ErrorBanner } from '../common/ErrorBanner';
import { LoadingBlock } from '../common/LoadingBlock';

interface Page8DecisionSupportProps {
  corridor: CorridorItem;
  utilities: UtilityRecord[];
  simulationResult: SimulationResponse | null;
  onNavigateToTwin: () => void;
  onNavigateToSimulator: () => void;
  onNavigateToValidation: () => void;
}

export const Page8DecisionSupport: React.FC<Page8DecisionSupportProps> = ({
  corridor,
  utilities,
  simulationResult,
  onNavigateToTwin,
  onNavigateToSimulator,
  onNavigateToValidation,
}) => {
  const initialParams = simulationResult?.corridor_id === corridor.id
    ? simulationResult.excavation_parameters
    : {
        center_x: 0.0,
        center_y: 0.0,
        length_m: 12.0,
        width_m: 3.5,
        depth_m: 2.0,
        rotation_deg: 0.0,
        trench_purpose: 'Road Widening & White-Topping Trench',
      };

  const [centerX, setCenterX] = useState<number>(initialParams.center_x);
  const [centerY, setCenterY] = useState<number>(initialParams.center_y);
  const [lengthM, setLengthM] = useState<number>(initialParams.length_m);
  const [widthM, setWidthM] = useState<number>(initialParams.width_m);
  const [depthM, setDepthM] = useState<number>(initialParams.depth_m);

  const [report, setReport] = useState<DecisionSupportResponse | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  // Sync params if user ran a new simulation or switched corridor
  useEffect(() => {
    const p =
      simulationResult?.corridor_id === corridor.id
        ? simulationResult.excavation_parameters
        : {
            center_x: 0.0,
            center_y: 0.0,
            length_m: 12.0,
            width_m: 3.5,
            depth_m: 2.0,
          };
    setCenterX(p.center_x);
    setCenterY(p.center_y);
    setLengthM(p.length_m);
    setWidthM(p.width_m);
    setDepthM(p.depth_m);
  }, [corridor.id, simulationResult]);

  const evaluateDirectives = useCallback(async () => {
    setLoading(true);
    setErrorMsg(null);
    try {
      const isCustomRoute = utilities.some((u) => u.corridor_id === 'blr-custom-route');
      const data = await fetchDecisionSupport({
        corridor_id: corridor.id,
        center_x: centerX,
        center_y: centerY,
        length_m: lengthM,
        width_m: widthM,
        depth_m: depthM,
        rotation_deg: simulationResult?.excavation_parameters?.rotation_deg ?? 0.0,
        trench_purpose:
          simulationResult?.excavation_parameters?.trench_purpose ||
          'Road Widening & White-Topping Trench',
        custom_utilities: isCustomRoute ? utilities : undefined,
      });
      setReport(data);
    } catch (err: any) {
      setErrorMsg(err.message || 'Failed to compute engineering decision support');
    } finally {
      setLoading(false);
    }
  }, [corridor.id, utilities, centerX, centerY, lengthM, widthM, depthM, simulationResult]);

  useEffect(() => {
    evaluateDirectives();
  }, [corridor.id, utilities, simulationResult]);

  const handleExportJSON = () => {
    if (!report) return;
    const payload = {
      ...report,
      corridor: {
        id: corridor.id,
        name: corridor.name,
        ward_name: corridor.ward_name,
        ward_no: corridor.ward_no,
        zone: corridor.zone,
      },
    };
    const blob = new Blob([JSON.stringify(payload, null, 2)], {
      type: 'application/json',
    });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `RVCE_Decision_Support_${corridor.id}.json`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const handleExportCSV = () => {
    if (!report?.conflicts?.length) return;
    const headers = [
      'Utility Code',
      'Category',
      'Depth (m)',
      'Nominal Dist (m)',
      'Worst-Case Dist (m)',
      'Conflict Prob (%)',
      'Severity',
      'Classification',
      'AI Risk Score',
    ];
    const rows = report.conflicts.map((c) => [
      c.utility_code,
      c.category,
      c.nominal_depth_m.toFixed(2),
      c.nominal_distance_m.toFixed(3),
      c.worst_case_distance_m.toFixed(3),
      (c.conflict_probability * 100).toFixed(1),
      c.severity_level,
      `"${c.conflict_classification}"`,
      c.ai_risk_assessment?.risk_score ?? '',
    ]);
    const csv = [headers.join(','), ...rows.map((r) => r.join(','))].join('\n');
    const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `RVCE_Conflicts_${corridor.id}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const handlePrint = () => {
    window.print();
  };

  return (
    <div className="p-6 lg:p-8 max-w-[1640px] mx-auto space-y-6 bg-[#f8fafc] text-slate-800 min-h-[calc(100vh-64px)]">
      {/* Header */}
      <div className="flex flex-col xl:flex-row xl:items-center justify-between gap-4 pb-4 border-b border-slate-200">
        <div>
          <div className="flex flex-wrap items-center gap-2.5">
            <h1 className="text-xl lg:text-2xl font-bold text-slate-900 tracking-tight">
              8. Engineering Decision Support &amp; Excavation Directives
            </h1>
            <span className="px-2.5 py-0.5 rounded-full text-xs font-semibold bg-emerald-100 text-emerald-700 border border-emerald-200 whitespace-nowrap">
              Site Safety Protocol
            </span>
          </div>
          <p className="text-sm text-slate-500 mt-1">
            Live corridor conflict directives, grid-searched trench boundary optimization, and regulatory compliance export for{' '}
            <span className="font-semibold text-slate-700">{corridor.name}</span>.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5 shrink-0 no-print">
          <button
            onClick={handleExportJSON}
            disabled={!report}
            className="px-3.5 py-2 rounded-xl bg-slate-900 hover:bg-slate-800 disabled:bg-slate-400 text-white font-semibold text-xs flex items-center gap-2 shadow-sm transition-all whitespace-nowrap"
          >
            <Download className="w-3.5 h-3.5 text-sky-400" />
            <span>Download Report (JSON)</span>
          </button>
          <button
            onClick={handleExportCSV}
            disabled={!report?.conflicts?.length}
            className="px-3.5 py-2 rounded-xl bg-white hover:bg-slate-50 disabled:opacity-50 border border-slate-300 text-slate-700 font-semibold text-xs flex items-center gap-2 shadow-sm transition-all whitespace-nowrap"
          >
            <FileSpreadsheet className="w-3.5 h-3.5 text-emerald-600" />
            <span>Download CSV</span>
          </button>
          <button
            onClick={handlePrint}
            className="px-3.5 py-2 rounded-xl bg-white hover:bg-slate-50 border border-slate-300 text-slate-700 font-semibold text-xs flex items-center gap-2 shadow-sm transition-all whitespace-nowrap"
          >
            <Printer className="w-3.5 h-3.5 text-slate-600" />
            <span>Print Report</span>
          </button>
        </div>
      </div>

      {/* Editable Trench Parameters Bar */}
      <div className="bg-white rounded-2xl p-5 border border-slate-200/90 shadow-sm space-y-4 no-print">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2 text-xs font-bold text-slate-800">
            <Sliders className="w-4 h-4 text-blue-600" />
            <span>Active Trench Envelope Parameters</span>
          </div>
          <div className="flex items-center gap-2">
            <button
              onClick={onNavigateToSimulator}
              className="px-3 py-1.5 rounded-lg bg-slate-100 hover:bg-slate-200 text-slate-700 text-xs font-semibold transition-colors"
            >
              Open Full 3D Simulator
            </button>
            <button
              onClick={evaluateDirectives}
              disabled={loading}
              className="px-4 py-1.5 rounded-lg bg-blue-600 hover:bg-blue-700 disabled:bg-slate-400 text-white text-xs font-semibold inline-flex items-center gap-1.5 transition-colors"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
              <span>Re-evaluate</span>
            </button>
          </div>
        </div>

        <div className="grid grid-cols-2 sm:grid-cols-5 gap-3 text-xs">
          <div>
            <label className="block font-semibold text-slate-500 mb-1">Center X (m)</label>
            <input
              type="number"
              step={0.5}
              min={-20}
              max={20}
              value={centerX}
              onChange={(e) => setCenterX(Number(e.target.value))}
              className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 font-mono text-slate-900"
            />
          </div>
          <div>
            <label className="block font-semibold text-slate-500 mb-1">Center Y (m)</label>
            <input
              type="number"
              step={0.5}
              min={-8}
              max={8}
              value={centerY}
              onChange={(e) => setCenterY(Number(e.target.value))}
              className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 font-mono text-slate-900"
            />
          </div>
          <div>
            <label className="block font-semibold text-slate-500 mb-1">Length (m)</label>
            <input
              type="number"
              step={0.5}
              min={2}
              max={50}
              value={lengthM}
              onChange={(e) => setLengthM(Number(e.target.value))}
              className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 font-mono text-slate-900"
            />
          </div>
          <div>
            <label className="block font-semibold text-slate-500 mb-1">Width (m)</label>
            <input
              type="number"
              step={0.5}
              min={1}
              max={15}
              value={widthM}
              onChange={(e) => setWidthM(Number(e.target.value))}
              className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 font-mono text-slate-900"
            />
          </div>
          <div>
            <label className="block font-semibold text-slate-500 mb-1">Depth (m)</label>
            <input
              type="number"
              step={0.1}
              min={0.5}
              max={10}
              value={depthM}
              onChange={(e) => setDepthM(Number(e.target.value))}
              className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 font-mono text-slate-900"
            />
          </div>
        </div>
      </div>

      {errorMsg && <ErrorBanner message={errorMsg} onRetry={evaluateDirectives} />}

      {loading && !report ? (
        <LoadingBlock message="Evaluating corridor conflicts and optimizing trench alignment..." />
      ) : report ? (
        <>
          {/* Disclaimer */}
          <div className="bg-amber-50 border-l-4 border-amber-500 p-4 rounded-r-2xl text-xs text-amber-900 flex items-start gap-3">
            <ShieldAlert className="w-5 h-5 text-amber-600 shrink-0 mt-0.5" />
            <div>
              <span className="font-bold">Mandatory Engineering Sign-Off:</span>{' '}
              {report.disclaimer}
            </div>
          </div>

          {/* Summary Strip */}
          <div className="grid grid-cols-2 lg:grid-cols-5 gap-4">
            <div className="bg-white rounded-2xl p-4 border border-slate-200 shadow-sm">
              <div className="text-[11px] font-semibold text-slate-500 uppercase">Overall Risk</div>
              <div
                className={`text-xl font-extrabold mt-1 ${
                  report.summary.overall_risk_class === 'CRITICAL'
                    ? 'text-rose-600'
                    : report.summary.overall_risk_class === 'MEDIUM'
                    ? 'text-amber-600'
                    : 'text-emerald-600'
                }`}
              >
                {report.summary.overall_risk_class}
              </div>
              <div className="text-xs font-mono text-slate-500">
                Score: {report.summary.overall_risk_score}/100
              </div>
            </div>

            <div className="bg-white rounded-2xl p-4 border border-slate-200 shadow-sm">
              <div className="text-[11px] font-semibold text-slate-500 uppercase">Critical/High</div>
              <div className="text-2xl font-extrabold font-mono text-rose-600 mt-1">
                {report.summary.critical_count}
              </div>
              <div className="text-[11px] text-slate-400">Priority interventions</div>
            </div>

            <div className="bg-white rounded-2xl p-4 border border-slate-200 shadow-sm">
              <div className="text-[11px] font-semibold text-slate-500 uppercase">Utilities Checked</div>
              <div className="text-2xl font-extrabold font-mono text-slate-900 mt-1">
                {report.summary.utilities_evaluated}
              </div>
              <div className="text-[11px] text-slate-400">Corridor assets</div>
            </div>

            <div className="bg-white rounded-2xl p-4 border border-slate-200 shadow-sm">
              <div className="text-[11px] font-semibold text-slate-500 uppercase">Model Version</div>
              <div className="text-xs font-mono font-bold text-indigo-700 mt-2">
                {report.summary.model_version}
              </div>
            </div>

            <div className="bg-white rounded-2xl p-4 border border-slate-200 shadow-sm">
              <div className="text-[11px] font-semibold text-slate-500 uppercase">Generated At</div>
              <div className="text-[11px] font-mono text-slate-700 mt-2 break-all">
                {new Date(report.summary.generated_at).toLocaleString()}
              </div>
            </div>
          </div>

          {/* Trench Boundary-Shift Optimisation Card */}
          <div className="bg-slate-900 text-white rounded-2xl p-5 border border-slate-800 shadow-md flex flex-col lg:flex-row lg:items-center justify-between gap-4">
            <div className="space-y-1.5">
              <div className="flex items-center gap-2 text-xs font-mono uppercase tracking-wider text-sky-400 font-semibold">
                <TrendingDown className="w-4 h-4" />
                <span>Automated Grid-Search Trench Optimisation (±4 m X/Y, −0.6 m Depth)</span>
              </div>
              <p className="text-xs text-slate-300 leading-relaxed max-w-3xl">
                {report.optimisation.note}
              </p>
            </div>
            <div className="flex items-center gap-4 shrink-0 bg-slate-800/80 px-4 py-3 rounded-xl border border-slate-700 font-mono">
              <div className="text-center">
                <div className="text-[10px] text-slate-400 uppercase">Current</div>
                <div className="text-lg font-extrabold text-rose-400">
                  {report.optimisation.current_risk.toFixed(1)}
                </div>
              </div>
              <span className="text-slate-500">→</span>
              <div className="text-center">
                <div className="text-[10px] text-slate-400 uppercase">Optimised</div>
                <div className="text-lg font-extrabold text-emerald-400">
                  {report.optimisation.best_risk.toFixed(1)}
                </div>
              </div>
              <div className="pl-3 border-l border-slate-700 text-[11px] text-slate-300 space-y-0.5">
                <div>ΔX: {report.optimisation.shift_x_m >= 0 ? '+' : ''}{report.optimisation.shift_x_m}m</div>
                <div>ΔY: {report.optimisation.shift_y_m >= 0 ? '+' : ''}{report.optimisation.shift_y_m}m</div>
                <div>ΔZ: {report.optimisation.depth_change_m}m</div>
              </div>
            </div>
          </div>

          {/* Directives List or Empty State */}
          {report.directives.length === 0 || utilities.length === 0 ? (
            <div className="bg-emerald-50 border border-emerald-200 rounded-2xl p-8 text-center space-y-2">
              <CheckCircle2 className="w-8 h-8 text-emerald-600 mx-auto" />
              <h3 className="text-base font-bold text-emerald-900">
                No conflicts — standard precautions apply
              </h3>
              <p className="text-xs text-emerald-700 max-w-lg mx-auto">
                {report.summary.message ||
                  'All evaluated utilities in this corridor clear the planned excavation volume and safety buffers.'}
              </p>
            </div>
          ) : (
            <div className="space-y-4">
              {report.directives.map((d) => (
                <div
                  key={d.id}
                  className="bg-white rounded-2xl p-6 border border-slate-200/90 shadow-sm space-y-4 hover:border-blue-300 transition-all"
                >
                  <div className="flex flex-col md:flex-row md:items-center justify-between gap-2 pb-3 border-b border-slate-100">
                    <div className="flex flex-wrap items-center gap-3">
                      <span
                        className={`px-3 py-1 rounded-full text-[11px] font-extrabold uppercase tracking-wider border ${
                          d.priority === 'IMMEDIATE'
                            ? 'bg-rose-50 text-rose-700 border-rose-200'
                            : d.priority === 'HIGH'
                            ? 'bg-amber-50 text-amber-700 border-amber-200'
                            : 'bg-blue-50 text-blue-700 border-blue-200'
                        }`}
                      >
                        {d.priority}
                      </span>
                      <span className="font-mono text-xs font-bold text-slate-400">{d.code}</span>
                      <h3 className="font-bold text-slate-900 text-base">{d.title}</h3>
                    </div>
                    <span className="text-[11px] font-mono text-slate-500 bg-slate-100 px-2.5 py-1 rounded-lg">
                      {d.standard_ref}
                    </span>
                  </div>

                  <div className="grid grid-cols-1 md:grid-cols-12 gap-4 text-xs">
                    <div className="md:col-span-4 space-y-2 bg-slate-50 p-3.5 rounded-xl border border-slate-200/60">
                      <div>
                        <span className="text-slate-400 font-semibold block text-[10px] uppercase">
                          Target Asset
                        </span>
                        <span className="font-bold text-slate-800">{d.target_utility}</span>
                      </div>
                      <div>
                        <span className="text-slate-400 font-semibold block text-[10px] uppercase">
                          Corridor Location
                        </span>
                        <span className="font-medium text-slate-700">{d.location}</span>
                      </div>
                      <div className="flex items-center justify-between pt-1 border-t border-slate-200 font-mono text-[11px]">
                        <span>P(Conflict): {(d.conflict_probability * 100).toFixed(1)}%</span>
                        <span>AI Score: {d.risk_score}</span>
                      </div>
                    </div>

                    <div className="md:col-span-8 space-y-3">
                      <p className="text-slate-600 leading-relaxed text-[13px]">{d.description}</p>
                      <div className="space-y-1.5">
                        <span className="text-[11px] font-bold text-slate-700 uppercase tracking-wider">
                          Mandatory Field Action Items:
                        </span>
                        <ul className="space-y-1">
                          {d.actions.map((act, i) => (
                            <li
                              key={i}
                              className="flex items-center gap-2 text-slate-700 text-xs"
                            >
                              <CheckCircle2 className="w-3.5 h-3.5 text-emerald-500 shrink-0" />
                              <span>{act}</span>
                            </li>
                          ))}
                        </ul>
                      </div>
                    </div>
                  </div>
                </div>
              ))}
            </div>
          )}

          {/* Footer Navigation */}
          <div className="flex flex-wrap justify-between items-center gap-3 pt-2 no-print">
            <button
              onClick={onNavigateToTwin}
              className="px-4 py-2.5 rounded-xl bg-white hover:bg-slate-50 border border-slate-300 text-slate-700 font-semibold text-xs flex items-center gap-2 shadow-sm transition-all"
            >
              <Box className="w-4 h-4 text-blue-600" />
              <span>Return to 3D Digital Twin</span>
            </button>
            <button
              onClick={onNavigateToValidation}
              className="px-5 py-2.5 rounded-xl bg-indigo-600 hover:bg-indigo-700 text-white font-semibold text-xs flex items-center gap-2 shadow-sm transition-all"
            >
              <FlaskConical className="w-4 h-4" />
              <span>Proceed to Research Validation Suite (Exp 1–6)</span>
            </button>
          </div>
        </>
      ) : null}
    </div>
  );
};
