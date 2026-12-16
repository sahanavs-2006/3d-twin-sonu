import math
import numpy as np
from typing import Dict, Any, List, Optional

# ASCE 38-22 Standard Quality Levels Reference
ASCE_QL_SPECS = {
    "QL-A": {
        "description": "Precise horizontal and vertical location determined by non-destructive actual exposure (e.g., vacuum excavation potholing).",
        "max_horizontal_uncertainty_m": 0.08,
        "max_vertical_uncertainty_m": 0.05,
        "base_reliability": 0.98,
        "verification_class": "Field Validated",
    },
    "QL-B": {
        "description": "Two-dimensional horizontal mapping and depth estimation using surface geophysical methods (e.g., GPR, electromagnetic locators).",
        "max_horizontal_uncertainty_m": 0.25,
        "max_vertical_uncertainty_m": 0.18,
        "base_reliability": 0.88,
        "verification_class": "Geophysically Traced",
    },
    "QL-C": {
        "description": "Correlation of surface-visible utility features (manholes, valve boxes, hydrants) with municipal utility records.",
        "max_horizontal_uncertainty_m": 0.65,
        "max_vertical_uncertainty_m": 0.40,
        "base_reliability": 0.75,
        "verification_class": "Surface Correlated",
    },
    "QL-D": {
        "description": "Information derived purely from existing records, historical drawings, schematic route maps, or verbal recollections.",
        "max_horizontal_uncertainty_m": 1.50,
        "max_vertical_uncertainty_m": 0.80,
        "base_reliability": 0.55,
        "verification_class": "Unverified Records",
    },
}

CONFIDENCE_WEIGHTS = {
    "source_reliability": 0.25,
    "attribute_completeness": 0.15,
    "age_decay": 0.15,
    "horizontal_precision": 0.25,
    "vertical_precision": 0.20,
}

CONFIDENCE_THRESHOLDS = {
    "High": 0.80,
    "Medium": 0.60,
    "Low": 0.0,
}


def calculate_confidence_score(
    asce_ql: str,
    source_reliability: float,
    depth_status: str,
    has_diameter: bool,
    has_material: bool,
    installation_year: int,
    horizontal_unc_m: float,
    vertical_unc_m: float,
    current_year: int = 2026,
) -> Dict[str, Any]:
    """
    Mathematically explainable multi-factor confidence scoring model:
    S_conf = 0.25*R_s + 0.15*C_attr + 0.15*A(dt) + 0.25*(1 - sigma_h/2.0) + 0.20*(1 - sigma_z/1.0)
    """
    completeness_elements = [
        1.0 if depth_status == "measured" else 0.5,
        1.0 if has_diameter else 0.0,
        1.0 if has_material else 0.0,
        1.0 if installation_year > 1900 else 0.0,
    ]
    completeness_score = sum(completeness_elements) / len(completeness_elements)

    age_years = max(0, current_year - installation_year)
    age_decay = math.exp(-0.015 * min(age_years, 60))

    horiz_precision = max(0.0, min(1.0, 1.0 - (horizontal_unc_m / 2.0)))
    vert_precision = max(0.0, min(1.0, 1.0 - (vertical_unc_m / 1.0)))

    w_source = CONFIDENCE_WEIGHTS["source_reliability"]
    w_comp = CONFIDENCE_WEIGHTS["attribute_completeness"]
    w_age = CONFIDENCE_WEIGHTS["age_decay"]
    w_horiz = CONFIDENCE_WEIGHTS["horizontal_precision"]
    w_vert = CONFIDENCE_WEIGHTS["vertical_precision"]

    c_source = w_source * source_reliability
    c_comp = w_comp * completeness_score
    c_age = w_age * age_decay
    c_horiz = w_horiz * horiz_precision
    c_vert = w_vert * vert_precision

    raw_score = c_source + c_comp + c_age + c_horiz + c_vert
    final_score = round(max(0.05, min(0.99, raw_score)), 3)

    if final_score >= CONFIDENCE_THRESHOLDS["High"]:
        conf_class = "High"
    elif final_score >= CONFIDENCE_THRESHOLDS["Medium"]:
        conf_class = "Medium"
    else:
        conf_class = "Low"

    terms = [
        {
            "name": "Source Agency Reliability",
            "symbol": "R_s",
            "raw_value": round(float(source_reliability), 4),
            "weight": w_source,
            "contribution": round(c_source, 4),
        },
        {
            "name": "Attribute Completeness",
            "symbol": "C_attr",
            "raw_value": round(float(completeness_score), 4),
            "weight": w_comp,
            "contribution": round(c_comp, 4),
        },
        {
            "name": "Temporal Age Decay",
            "symbol": "A(Δt)",
            "raw_value": round(float(age_decay), 4),
            "weight": w_age,
            "contribution": round(c_age, 4),
        },
        {
            "name": "Horizontal Precision",
            "symbol": "1 - σ_h/2.0",
            "raw_value": round(float(horiz_precision), 4),
            "weight": w_horiz,
            "contribution": round(c_horiz, 4),
        },
        {
            "name": "Vertical Precision",
            "symbol": "1 - σ_z/1.0",
            "raw_value": round(float(vert_precision), 4),
            "weight": w_vert,
            "contribution": round(c_vert, 4),
        },
    ]

    return {
        "confidence_score": final_score,
        "raw_score": round(raw_score, 4),
        "confidence_percentage": round(final_score * 100, 1),
        "confidence_class": conf_class,
        "terms": terms,
        "breakdown": {
            "source_reliability_contribution": round(c_source, 3),
            "completeness_score": round(completeness_score, 3),
            "age_decay_factor": round(age_decay, 3),
            "horizontal_precision_factor": round(horiz_precision, 3),
            "vertical_precision_factor": round(vert_precision, 3),
        },
        "asce_quality_level": asce_ql,
        "asce_description": ASCE_QL_SPECS.get(asce_ql, {}).get(
            "description", "Standard specification"
        ),
    }


def explain_confidence(
    utility_row: Dict[str, Any],
    dataset_reliability: Optional[float] = None,
) -> Dict[str, Any]:
    """
    Recomputes confidence score for a DB utility row and returns term-by-term
    attribution alongside the stored score and delta.
    """
    ql = utility_row.get("asce_quality_level") or "QL-D"
    fallback_rel = ASCE_QL_SPECS.get(ql, ASCE_QL_SPECS["QL-D"])["base_reliability"]
    source_rel = float(dataset_reliability) if dataset_reliability is not None else float(fallback_rel)

    depth_status = utility_row.get("depth_measurement_status") or "inferred"
    has_diameter = bool(utility_row.get("diameter_mm") and float(utility_row["diameter_mm"]) > 0)
    has_material = bool(utility_row.get("material"))
    install_year = int(utility_row.get("installation_year") or 2000)
    horiz_unc = float(utility_row.get("horizontal_uncertainty_m") or 0.5)
    vert_unc = float(utility_row.get("vertical_uncertainty_m") or 0.3)

    calc = calculate_confidence_score(
        asce_ql=ql,
        source_reliability=source_rel,
        depth_status=depth_status,
        has_diameter=has_diameter,
        has_material=has_material,
        installation_year=install_year,
        horizontal_unc_m=horiz_unc,
        vertical_unc_m=vert_unc,
    )

    stored_score = float(utility_row.get("confidence_score") or calc["confidence_score"])
    computed_score = calc["confidence_score"]

    return {
        "utility_id": utility_row.get("id"),
        "utility_code": utility_row.get("utility_code"),
        "asce_quality_level": ql,
        "asce_description": calc["asce_description"],
        "source_reliability_used": round(source_rel, 4),
        "terms": calc["terms"],
        "raw_sum": calc["raw_score"],
        "computed_score": computed_score,
        "stored_score": round(stored_score, 3),
        "delta": round(computed_score - stored_score, 4),
        "confidence_class": calc["confidence_class"],
    }


def generate_3d_uncertainty_envelope(
    path_points: List[Dict[str, float]],
    horizontal_unc_m: float,
    vertical_unc_m: float,
    num_samples: int = 500,
) -> Dict[str, Any]:
    """
    Computes 3D Uncertainty Ellipsoid and Confidence Envelopes
    around a 3D utility centerline for visualization and Monte Carlo simulation.
    k = 1.96 for 95% marginal confidence intervals.
    """
    k = 1.96
    envelopes = []

    for pt in path_points:
        x, y, z = pt["x"], pt["y"], pt["z"]
        envelopes.append(
            {
                "center": {"x": x, "y": y, "z": z},
                "semi_axes": {
                    "dx": round(k * horizontal_unc_m, 3),
                    "dy": round(k * horizontal_unc_m, 3),
                    "dz": round(k * vertical_unc_m, 3),
                },
                "bounds": {
                    "x_min": round(x - k * horizontal_unc_m, 3),
                    "x_max": round(x + k * horizontal_unc_m, 3),
                    "y_min": round(y - k * horizontal_unc_m, 3),
                    "y_max": round(y + k * horizontal_unc_m, 3),
                    "z_min": round(z - k * vertical_unc_m, 3),
                    "z_max": round(z + k * vertical_unc_m, 3),
                },
            }
        )

    return {
        "k_factor": k,
        "confidence_interval": "95%",
        "points_count": len(path_points),
        "envelopes": envelopes,
    }


def monte_carlo_strike_probability(
    nominal_distance_m: float,
    pipe_radius_m: float,
    clearance_threshold_m: float,
    horizontal_unc_m: float,
    vertical_unc_m: float,
    iterations: int = 1000,
    seed: int = 42,
) -> Dict[str, Any]:
    """
    Monte Carlo simulation for spatial uncertainty propagation.

    Geometry:
    Each iteration draws independent Gaussian perturbations:
      dx, dy ~ N(0, sigma_h^2),  dz ~ N(0, sigma_z^2)
    The horizontal radial offset is r_xy = sqrt(dx^2 + dy^2).
    Because the perturbation can shift the utility toward the excavation prism
    horizontally by up to r_xy and vertically by |dz|, the conservative perturbed
    surface-to-centerline clearance is:
      d_sim = max(0, nominal_distance_m - r_xy - |dz|).

    A physical strike occurs when d_sim <= pipe_radius_m, and a clearance
    violation occurs when d_sim <= pipe_radius_m + clearance_threshold_m.
    Because every physical strike is a subset of clearance violations
    (pipe_radius_m <= pipe_radius_m + clearance_threshold_m), the combined
    conflict probability equals clearance_violation_probability.
    """
    rng = np.random.default_rng(seed)
    dx = rng.normal(0.0, horizontal_unc_m, iterations)
    dy = rng.normal(0.0, horizontal_unc_m, iterations)
    dz = rng.normal(0.0, vertical_unc_m, iterations)

    radial_offset = np.sqrt(dx**2 + dy**2)
    perturbed_dist = np.maximum(0.0, nominal_distance_m - radial_offset - np.abs(dz))

    physical_strike_threshold = pipe_radius_m
    clearance_violation_threshold = pipe_radius_m + clearance_threshold_m

    direct_strikes = np.sum(perturbed_dist <= physical_strike_threshold)
    clearance_violations = np.sum(perturbed_dist <= clearance_violation_threshold)

    p_strike = float(direct_strikes / iterations)
    p_clearance_breach = float(clearance_violations / iterations)

    # 10-bin distance histogram for UI distribution chart
    max_dist = max(float(np.max(perturbed_dist)), 0.5)
    counts, bin_edges = np.histogram(perturbed_dist, bins=10, range=(0.0, max_dist))
    histogram = [
        {
            "bin_start": round(float(bin_edges[i]), 2),
            "bin_end": round(float(bin_edges[i + 1]), 2),
            "bin_label": f"{bin_edges[i]:.2f}–{bin_edges[i + 1]:.2f}m",
            "count": int(counts[i]),
        }
        for i in range(len(counts))
    ]

    return {
        "iterations": iterations,
        "seed": seed,
        "direct_strike_probability": round(p_strike, 4),
        "clearance_violation_probability": round(p_clearance_breach, 4),
        "combined_conflict_probability": round(p_clearance_breach, 4),
        "min_simulated_distance_m": round(float(np.min(perturbed_dist)), 3),
        "median_simulated_distance_m": round(float(np.median(perturbed_dist)), 3),
        "p95_worst_case_distance_m": round(float(np.percentile(perturbed_dist, 5)), 3),
        "distance_histogram": histogram,
    }
