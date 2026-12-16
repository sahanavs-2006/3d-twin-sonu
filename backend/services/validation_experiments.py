import functools
import json
import math
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import numpy as np
from scipy.stats import chi2

from database import get_db_connection
from services.conflict_detection import SAFETY_CLEARANCE_THRESHOLDS
from services.risk_engine import CATEGORY_HAZARD_WEIGHTS, RiskPredictionEngine, compute_rule_based_score, risk_engine
from services.uncertainty import monte_carlo_strike_probability


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@functools.lru_cache(maxsize=64)
def _cached_experiment(exp_id: int, seed: int, corridor_id: str) -> Dict[str, Any]:
    if exp_id == 1:
        return _run_exp_1(seed=seed)
    if exp_id == 2:
        return _run_exp_2(seed=seed)
    if exp_id == 3:
        return _run_exp_3(seed=seed)
    if exp_id == 4:
        return _run_exp_4(seed=seed)
    if exp_id == 5:
        return _run_exp_5(seed=seed)
    if exp_id == 6:
        return _run_exp_6(corridor_id=corridor_id, seed=seed)
    raise ValueError(f"Invalid experiment id: {exp_id}")


def _run_exp_1(seed: int = 101) -> Dict[str, Any]:
    rng = np.random.default_rng(seed)
    n_points = 50

    true_x = np.linspace(-30, 30, n_points)
    true_y = 2.0 + 0.05 * true_x
    true_z = -1.80 - 0.002 * true_x

    cad_x = true_x + rng.normal(0.4, 0.75, n_points)
    cad_y = true_y + rng.normal(0.5, 0.85, n_points)
    cad_z = true_z + rng.normal(-0.1, 0.45, n_points)

    hist_x = true_x + rng.normal(-0.2, 0.50, n_points)
    hist_y = true_y + rng.normal(-0.3, 0.55, n_points)
    hist_z = true_z + rng.normal(0.05, 0.35, n_points)

    gpr_x = true_x + rng.normal(0.02, 0.18, n_points)
    gpr_y = true_y + rng.normal(0.03, 0.20, n_points)
    gpr_z = true_z + rng.normal(-0.01, 0.12, n_points)

    w_cad = 1.0 / (0.80**2)
    w_hist = 1.0 / (0.52**2)
    w_gpr = 1.0 / (0.19**2)
    w_sum = w_cad + w_hist + w_gpr

    fused_x = (w_cad * cad_x + w_hist * hist_x + w_gpr * gpr_x) / w_sum
    fused_y = (w_cad * cad_y + w_hist * hist_y + w_gpr * gpr_y) / w_sum
    fused_z = (w_cad * cad_z + w_hist * hist_z + w_gpr * gpr_z) / w_sum

    def compute_rmse(pred_x, pred_y, pred_z):
        err = np.sqrt((pred_x - true_x) ** 2 + (pred_y - true_y) ** 2 + (pred_z - true_z) ** 2)
        return round(float(np.mean(err)), 4)

    rmse_cad = compute_rmse(cad_x, cad_y, cad_z)
    rmse_hist = compute_rmse(hist_x, hist_y, hist_z)
    rmse_gpr = compute_rmse(gpr_x, gpr_y, gpr_z)
    rmse_fused = compute_rmse(fused_x, fused_y, fused_z)

    improvement_pct = round(((rmse_cad - rmse_fused) / rmse_cad) * 100, 2)

    sources = [
        {"label": "Municipal CAD", "quality_level": "QL-D", "rmse_m": rmse_cad},
        {"label": "Historical Survey", "quality_level": "QL-C", "rmse_m": rmse_hist},
        {"label": "Surface Geophysics GPR", "quality_level": "QL-B", "rmse_m": rmse_gpr},
        {"label": "Proposed Multi-Source Fused Twin", "quality_level": "Fused (QL-B+)", "rmse_m": rmse_fused},
    ]

    return {
        "experiment_id": 1,
        "name": "Multi-Source Geospatial Fusion vs Single-Source Baseline",
        "description": "Quantifies spatial error reduction achieved by precision-weighted Bayesian fusion over isolated government utility archives.",
        "seed": seed,
        "n": n_points,
        "generated_at": _now_iso(),
        "sample_points": n_points,
        "rmse_results_meters": {
            "Municipal CAD (QL-D)": rmse_cad,
            "Historical Survey (QL-C)": rmse_hist,
            "Surface Geophysics GPR (QL-B)": rmse_gpr,
            "Proposed Multi-Source Fused Twin": rmse_fused,
        },
        "sources": sources,
        "variance_reduction_percent": improvement_pct,
        "conclusion": (
            f"Multi-source Bayesian fusion reduced 3D positional RMSE from {rmse_cad} m "
            f"(standalone CAD) to {rmse_fused} m, yielding a {improvement_pct}% accuracy improvement."
        ),
    }


def _run_exp_2(seed: int = 202) -> Dict[str, Any]:
    rng = np.random.default_rng(seed)
    n_trials = 1000

    sigma_h_true = 0.45
    sigma_z_true = 0.28

    err_x = rng.normal(0.0, sigma_h_true, n_trials)
    err_y = rng.normal(0.0, sigma_h_true, n_trials)
    err_z = rng.normal(0.0, sigma_z_true, n_trials)

    # Exact 95% bounds:
    # Horizontal 2D Rayleigh quantile: sigma_h * sqrt(-2 * ln(0.05)) ~= 2.4477 * sigma_h
    # Vertical 1D Gaussian quantile: 1.96 * sigma_z
    # Joint 3D ellipsoid: Mahalanobis d^2 <= chi2_3(0.95) = 7.8147
    r_sq_h = (err_x / sigma_h_true) ** 2 + (err_y / sigma_h_true) ** 2
    z_sq = (err_z / sigma_z_true) ** 2
    d_sq_3d = r_sq_h + z_sq

    horiz_bound_95 = sigma_h_true * math.sqrt(-2.0 * math.log(0.05))
    vert_bound_95 = 1.96 * sigma_z_true
    chi2_95 = float(chi2.ppf(0.95, df=3))

    horiz_in_bound = np.sqrt(err_x**2 + err_y**2) <= horiz_bound_95
    vert_in_bound = np.abs(err_z) <= vert_bound_95
    joint_in_bound = d_sq_3d <= chi2_95

    coverage_h = round(float(np.mean(horiz_in_bound)) * 100.0, 2)
    coverage_z = round(float(np.mean(vert_in_bound)) * 100.0, 2)
    coverage_joint = round(float(np.mean(joint_in_bound)) * 100.0, 2)

    if abs(coverage_joint - 95.0) <= 1.5:
        cal_status = f"Well-Calibrated ({coverage_joint:.2f}% within 95.0±1.5%)"
    elif coverage_joint > 96.5:
        cal_status = f"Over-Conservative ({coverage_joint:.2f}% > 96.5%)"
    else:
        cal_status = f"Under-Confident ({coverage_joint:.2f}% < 93.5%)"

    calibration_curve = []
    for nom_pct in [50, 68, 80, 90, 95, 99]:
        p = nom_pct / 100.0
        c_2d = float(chi2.ppf(p, df=2))
        c_1d = float(chi2.ppf(p, df=1))
        c_3d = float(chi2.ppf(p, df=3))
        calibration_curve.append(
            {
                "nominal_pct": nom_pct,
                "empirical_horiz_pct": round(float(np.mean(r_sq_h <= c_2d)) * 100.0, 2),
                "empirical_vert_pct": round(float(np.mean(z_sq <= c_1d)) * 100.0, 2),
                "empirical_joint_pct": round(float(np.mean(d_sq_3d <= c_3d)) * 100.0, 2),
            }
        )

    return {
        "experiment_id": 2,
        "name": "Positional Uncertainty Estimation & Ellipsoid Calibration",
        "description": "Tests theoretical Gaussian confidence bounds (Rayleigh 2D, 1D normal, and 3D Mahalanobis χ²₃) against 1,000 empirical deviations.",
        "seed": seed,
        "n": n_trials,
        "generated_at": _now_iso(),
        "sample_size": n_trials,
        "target_confidence_level": 95.0,
        "empirical_coverage_percentages": {
            "horizontal_coverage": coverage_h,
            "vertical_coverage": coverage_z,
            "joint_3d_envelope_coverage": coverage_joint,
        },
        "calibration_curve": calibration_curve,
        "calibration_status": cal_status,
        "conclusion": (
            f"Empirical coverage reached {coverage_h}% horizontal (2.448σ), {coverage_z}% vertical (1.96σ), "
            f"and {coverage_joint}% joint 3D Mahalanobis envelope (χ²₃=7.815), status: {cal_status}."
        ),
    }


def _detector_metrics(y_true: np.ndarray, y_pred: np.ndarray) -> Dict[str, Any]:
    tp = int(np.sum((y_true == 1) & (y_pred == 1)))
    fp = int(np.sum((y_true == 0) & (y_pred == 1)))
    fn = int(np.sum((y_true == 1) & (y_pred == 0)))
    tn = int(np.sum((y_true == 0) & (y_pred == 0)))
    recall = round(tp / max(1, tp + fn) * 100.0, 1)
    precision = round(tp / max(1, tp + fp) * 100.0, 1)
    fnr = round(fn / max(1, tp + fn) * 100.0, 1)
    return {
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "tn": tn,
        "recall": recall,
        "precision": precision,
        "fnr": fnr,
        "detected": tp + fp,
    }


def _run_exp_3(seed: int = 303) -> Dict[str, Any]:
    rng = np.random.default_rng(seed)
    n_scenarios = 500

    nominal_distances = rng.uniform(0.0, 4.0, n_scenarios)
    pipe_radii = rng.choice([0.075, 0.15, 0.225, 0.30], n_scenarios)
    clearances = rng.choice([0.6, 0.8, 1.0, 1.2], n_scenarios)
    horiz_unc = rng.uniform(0.1, 1.2, n_scenarios)
    vert_unc = rng.uniform(0.05, 0.7, n_scenarios)

    y_true = np.zeros(n_scenarios, dtype=int)
    pred_nom_int = np.zeros(n_scenarios, dtype=int)
    pred_nom_buf = np.zeros(n_scenarios, dtype=int)
    pred_unc = np.zeros(n_scenarios, dtype=int)

    for i in range(n_scenarios):
        d_nom = float(nominal_distances[i])
        rad = float(pipe_radii[i])
        clr = float(clearances[i])
        sh = float(horiz_unc[i])
        sz = float(vert_unc[i])

        # Ground-truth utility position drawn from Gaussian error model
        actual_dx = float(rng.normal(0.0, sh))
        actual_dy = float(rng.normal(0.0, sh))
        actual_dz = float(rng.normal(0.0, sz))
        true_dist = max(0.0, d_nom - math.sqrt(actual_dx**2 + actual_dy**2) - abs(actual_dz))
        y_true[i] = 1 if true_dist <= (rad + clr) else 0

        # Detector (a): Nominal intersection only
        pred_nom_int[i] = 1 if d_nom <= rad else 0
        # Detector (b): Nominal + fixed clearance buffer
        pred_nom_buf[i] = 1 if d_nom <= (rad + clr) else 0
        # Detector (c): Uncertainty-aware Monte Carlo (P >= 0.25)
        mc = monte_carlo_strike_probability(
            nominal_distance_m=d_nom,
            pipe_radius_m=rad,
            clearance_threshold_m=clr,
            horizontal_unc_m=sh,
            vertical_unc_m=sz,
            iterations=400,
            seed=seed + i,
        )
        pred_unc[i] = 1 if mc["combined_conflict_probability"] >= 0.25 else 0

    m_nom_int = _detector_metrics(y_true, pred_nom_int)
    m_nom_buf = _detector_metrics(y_true, pred_nom_buf)
    m_unc = _detector_metrics(y_true, pred_unc)

    fn_nom = m_nom_int["fn"]
    fn_unc = m_unc["fn"]
    prevention_rate = round(((fn_nom - fn_unc) / max(1, fn_nom)) * 100.0, 1)

    return {
        "experiment_id": 3,
        "name": "Uncertainty-Aware Conflict Detection vs Nominal 3D Baseline",
        "seed": seed,
        "n": n_scenarios,
        "generated_at": _now_iso(),
        "scenarios_evaluated": n_scenarios,
        "ground_truth_collisions": int(np.sum(y_true)),
        "detectors": {
            "nominal_intersection": m_nom_int,
            "nominal_plus_clearance": m_nom_buf,
            "uncertainty_aware": m_unc,
        },
        "metrics": {
            "nominal_detected_conflicts": m_nom_int["detected"],
            "nominal_buffer_detected_conflicts": m_nom_buf["detected"],
            "uncertainty_aware_detected_conflicts": m_unc["detected"],
            "nominal_baseline_false_negatives": fn_nom,
            "uncertainty_aware_false_negatives": fn_unc,
            "nominal_recall_percent": m_nom_int["recall"],
            "uncertainty_recall_percent": m_unc["recall"],
            "false_negative_prevention_rate_percent": prevention_rate,
        },
        "critical_finding": (
            f"Across {n_scenarios} scenarios ({int(np.sum(y_true))} true collisions), the nominal intersection check "
            f"missed {fn_nom} collisions (recall {m_nom_int['recall']}%), whereas the uncertainty-aware detector "
            f"achieved {m_unc['recall']}% recall ({fn_unc} false negatives, preventing {prevention_rate}% of nominal misses)."
        ),
    }


def _run_exp_4(seed: int = 42) -> Dict[str, Any]:
    engine = risk_engine if seed == 42 else RiskPredictionEngine(seed=seed)
    benchmarks = engine.get_benchmarks()
    models = benchmarks["models"]

    best_name = max(models.keys(), key=lambda k: (models[k]["accuracy"], models[k]["roc_auc"]))
    best = models[best_name]

    return {
        "experiment_id": 4,
        "name": "Machine Learning Model Comparison & Risk Benchmark",
        "description": "Compares multi-class risk classification performance across Random Forest, Gradient Boosting, Logistic Regression, and Rule-Based baselines.",
        "seed": seed,
        "n": benchmarks["n_train"] + benchmarks["n_test"],
        "generated_at": _now_iso(),
        "n_train": benchmarks["n_train"],
        "n_test": benchmarks["n_test"],
        "labels": benchmarks["labels"],
        "class_distribution": benchmarks["class_distribution"],
        "benchmark_data": models,
        "top_feature_importances": benchmarks["feature_importance"][:5],
        "verdict": (
            f"{best_name} achieved the highest test accuracy at {best['accuracy']*100:.1f}% "
            f"(macro-F1 {best['f1_score']*100:.1f}%, ROC-AUC {best['roc_auc']:.3f}, "
            f"5-fold CV {best['cv_mean']*100:.1f}±{best['cv_std']*100:.1f}%), "
            f"outperforming the Rule-Based Baseline ({models['Rule-Based Baseline (Deterministic)']['accuracy']*100:.1f}% accuracy)."
        ),
    }


def _run_exp_5(seed: int = 505) -> Dict[str, Any]:
    horiz_range = [0.1, 0.3, 0.5, 0.8, 1.2, 1.5]
    vert_range = [0.05, 0.15, 0.30, 0.50, 0.70]
    fixed_dist = 1.2
    fixed_rad = 0.15
    fixed_clr = 0.8

    sensitivity_grid = []
    all_probs: List[float] = []
    threshold_h: Optional[float] = None

    idx = 0
    for h in horiz_range:
        row = {"horizontal_uncertainty_m": h, "depth_sensitivities": []}
        row_probs = []
        for v in vert_range:
            res = monte_carlo_strike_probability(
                nominal_distance_m=fixed_dist,
                pipe_radius_m=fixed_rad,
                clearance_threshold_m=fixed_clr,
                horizontal_unc_m=h,
                vertical_unc_m=v,
                iterations=500,
                seed=seed + idx,
            )
            idx += 1
            p = res["combined_conflict_probability"]
            all_probs.append(p)
            row_probs.append(p)
            row["depth_sensitivities"].append(
                {
                    "vertical_uncertainty_m": v,
                    "conflict_probability": p,
                }
            )
        if threshold_h is None and max(row_probs) > 0.50:
            threshold_h = h
        sensitivity_grid.append(row)

    min_pct = round(min(all_probs) * 100.0, 1)
    max_pct = round(max(all_probs) * 100.0, 1)
    thresh_text = f"σ_h = {threshold_h} m" if threshold_h is not None else "above 1.5 m"

    return {
        "experiment_id": 5,
        "name": "Sensitivity Analysis: Uncertainty Dispersion vs Strike Probability",
        "description": f"Varies horizontal (0.1–1.5 m) and vertical (0.05–0.70 m) standard deviations for a fixed {fixed_dist} m separation trench.",
        "seed": seed,
        "n": len(horiz_range) * len(vert_range) * 500,
        "generated_at": _now_iso(),
        "fixed_parameters": {
            "nominal_distance_m": fixed_dist,
            "pipe_radius_m": fixed_rad,
            "clearance_threshold_m": fixed_clr,
        },
        "vertical_uncertainties": vert_range,
        "grid": sensitivity_grid,
        "min_probability_percent": min_pct,
        "max_probability_percent": max_pct,
        "exceeds_50pct_at_sigma_h_m": threshold_h,
        "sensitivity_takeaway": (
            f"Conflict probability rises from {min_pct}% (minimum dispersion) to {max_pct}% (maximum dispersion), "
            f"first exceeding 50% at {thresh_text} for a {fixed_dist} m nominal separation."
        ),
    }


def _run_exp_6(corridor_id: str = "blr-corridor-rvce", seed: int = 606) -> Dict[str, Any]:
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM utilities WHERE corridor_id = ?", (corridor_id,))
    rows = cursor.fetchall()
    conn.close()

    utilities: List[Dict[str, Any]] = []
    xs: List[float] = []
    ys: List[float] = []
    for r in rows:
        u = dict(r)
        path = json.loads(u["path_3d_json"]) if u.get("path_3d_json") else []
        u["path_3d"] = path
        for pt in path:
            xs.append(float(pt["x"]))
            ys.append(float(pt["y"]))
        utilities.append(u)

    if not utilities:
        return {
            "experiment_id": 6,
            "name": "Impact of Missing & Incomplete Infrastructure Records",
            "description": "Simulates selective agency omission and QL-D degradation across random trench placements.",
            "corridor_id": corridor_id,
            "seed": seed,
            "n": 0,
            "generated_at": _now_iso(),
            "scenarios": [],
            "research_recommendation": f"No utilities available for corridor '{corridor_id}'.",
        }

    rng = np.random.default_rng(seed)
    n_trenches = 300
    x_lo, x_hi = (min(xs), max(xs)) if xs else (-20.0, 20.0)
    y_lo, y_hi = (min(ys), max(ys)) if ys else (-6.0, 6.0)

    trenches = []
    for _ in range(n_trenches):
        cx = float(rng.uniform(x_lo, x_hi))
        cy = float(rng.uniform(y_lo, y_hi))
        tl = float(rng.uniform(4.0, 12.0))
        tw = float(rng.uniform(1.5, 3.5))
        td = float(rng.uniform(0.8, 2.6))
        trenches.append((cx, cy, tl, tw, td))

    def _min_dist_trench_to_util(trench, path) -> float:
        cx, cy, tl, tw, td = trench
        x0, x1 = cx - tl / 2.0, cx + tl / 2.0
        y0, y1 = cy - tw / 2.0, cy + tw / 2.0
        z0, z1 = -td, 0.0
        best = float("inf")
        for i in range(len(path) - 1):
            p1, p2 = path[i], path[i + 1]
            for s in range(7):
                t = s / 6.0
                ux = p1["x"] + t * (p2["x"] - p1["x"])
                uy = p1["y"] + t * (p2["y"] - p1["y"])
                uz = p1["z"] + t * (p2["z"] - p1["z"])
                px = max(x0, min(x1, ux))
                py = max(y0, min(y1, uy))
                pz = max(z0, min(z1, uz))
                d = math.sqrt((ux - px) ** 2 + (uy - py) ** 2 + (uz - pz) ** 2)
                if d < best:
                    best = d
        return best

    scenario_defs = [
        ("Complete Integrated Twin (All 4 Layers)", "None", None, False),
        ("Missing GAIL Gas Records", "Gas Pipelines", "gas", False),
        ("Missing BESCOM Power Records", "11kV Electrical", "electrical", False),
        ("Missing BWSSB Water Mains", "Potable Water", "water", False),
        ("Missing Drainage & Sewer Records", "Stormwater/Sewer", "drainage", False),
        ("Legacy CAD Only (QL-D Inflated σ)", "Geophysics (QL-B/A)", None, True),
    ]

    scenarios_out = []
    for label, omitted_label, omit_cat, inflate_qld in scenario_defs:
        unmitigated_hits = 0
        risk_scores = []

        for trench in trenches:
            _, _, _, _, td = trench
            trench_missed_strike = False
            trench_risk_vals = []

            for u in utilities:
                cat = u["category"].lower()
                meta = SAFETY_CLEARANCE_THRESHOLDS.get(cat, SAFETY_CLEARANCE_THRESHOLDS["water"])
                rad = (float(u.get("diameter_mm") or 200.0) / 1000.0) / 2.0
                clr = meta["clearance_m"]
                d_real = _min_dist_trench_to_util(trench, u["path_3d"])
                true_breach = d_real <= (rad + clr)

                is_omitted = omit_cat is not None and cat == omit_cat
                if is_omitted:
                    if true_breach:
                        trench_missed_strike = True
                    # Unmitigated risk penalty for invisible asset
                    trench_risk_vals.append(
                        CATEGORY_HAZARD_WEIGHTS.get(cat, 0.65) * 95.0 if true_breach else CATEGORY_HAZARD_WEIGHTS.get(cat, 0.65) * 45.0
                    )
                else:
                    sh = 1.50 if inflate_qld else float(u.get("horizontal_uncertainty_m") or 0.4)
                    sz = 0.80 if inflate_qld else float(u.get("vertical_uncertainty_m") or 0.25)
                    conf = 0.45 if inflate_qld else float(u.get("confidence_score") or 0.75)

                    # Under QL-D inflation, positional offset can hide an actual breach
                    if inflate_qld:
                        offset = float(rng.normal(0.0, 0.9))
                        perceived_d = max(0.0, d_real + abs(offset))
                        if true_breach and perceived_d > (rad + clr):
                            trench_missed_strike = True

                    dr = td / max(0.2, float(u.get("nominal_depth_m") or 1.5))
                    rs = compute_rule_based_score(
                        hazard_weight=CATEGORY_HAZARD_WEIGHTS.get(cat, 0.65),
                        nominal_distance_m=d_real,
                        depth_ratio=dr,
                        horizontal_unc_m=sh,
                        vertical_unc_m=sz,
                        confidence_score=conf,
                        diameter_mm=float(u.get("diameter_mm") or 200.0),
                    )
                    trench_risk_vals.append(rs)

            if trench_missed_strike:
                unmitigated_hits += 1
            risk_scores.append(max(trench_risk_vals) if trench_risk_vals else 0.0)

        strike_rate = round(unmitigated_hits / n_trenches, 4)
        mean_risk = round(float(np.mean(risk_scores)), 1)
        safety_score = round(100.0 * (1.0 - strike_rate), 1)
        scenarios_out.append(
            {
                "scenario": label,
                "omitted_layer": omitted_label,
                "unmitigated_risk_index": mean_risk,
                "incident_strike_rate": strike_rate,
                "safety_score": safety_score,
            }
        )

    worst = min(scenarios_out, key=lambda s: s["safety_score"])
    baseline = scenarios_out[0]

    return {
        "experiment_id": 6,
        "name": "Impact of Missing & Incomplete Infrastructure Records",
        "description": f"Simulates {n_trenches} randomized trench placements on corridor '{corridor_id}' under selective agency omission and QL-D degradation.",
        "corridor_id": corridor_id,
        "seed": seed,
        "n": n_trenches,
        "generated_at": _now_iso(),
        "scenarios": scenarios_out,
        "research_recommendation": (
            f"Complete integrated twin achieved {baseline['safety_score']}% safety score "
            f"({baseline['incident_strike_rate']*100:.1f}% unmitigated strike rate), whereas "
            f"'{worst['scenario']}' dropped safety to {worst['safety_score']}% "
            f"({worst['incident_strike_rate']*100:.1f}% strike rate)."
        ),
    }


def run_experiment_1_data_fusion_comparison(seed: int = 101) -> Dict[str, Any]:
    return _cached_experiment(1, seed, "default")


def run_experiment_2_uncertainty_calibration(seed: int = 202) -> Dict[str, Any]:
    return _cached_experiment(2, seed, "default")


def run_experiment_3_conflict_baseline_comparison(seed: int = 303) -> Dict[str, Any]:
    return _cached_experiment(3, seed, "default")


def run_experiment_4_model_evaluation(seed: int = 42) -> Dict[str, Any]:
    return _cached_experiment(4, seed, "default")


def run_experiment_5_sensitivity_analysis(seed: int = 505) -> Dict[str, Any]:
    return _cached_experiment(5, seed, "default")


def run_experiment_6_missing_records_impact(
    corridor_id: str = "blr-corridor-rvce", seed: int = 606
) -> Dict[str, Any]:
    return _cached_experiment(6, seed, corridor_id)
