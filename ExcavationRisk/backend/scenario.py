import logging
import numpy as np
from typing import List, Dict, Any, Tuple
from backend.geometry import (
    lonlat_to_xy,
    pipe_to_route_distance,
    BBOX_LON_MIN,
    BBOX_LON_MAX,
    BBOX_LAT_MIN,
    BBOX_LAT_MAX
)
from backend.data import store

logger = logging.getLogger(__name__)

# Risk class cuts:
# Low <= 0.25 (class 0)
# Medium <= 0.75 (class 1)
# High <= 1.5 (class 2)
# Critical > 1.5 (class 3)
def compute_risk_class(risk_score: float) -> int:
    if risk_score <= 0.25:
        return 0
    elif risk_score <= 0.75:
        return 1
    elif risk_score <= 1.5:
        return 2
    else:
        return 3

def run_scenario_analysis(
    route: List[List[float]],
    trench_depth_m: float,
    trench_half_width_m: float = 0.6,
    clearance_m: float = 0.3,
    n_samples: int = 500
) -> Dict[str, Any]:
    """
    Run scenario analysis according to requirements:
    a) Prefilter: segment bbox intersects route bbox expanded by half_width + clearance + 3*h_sigma_max.
    b) Exact horizontal distance = minimum distance between pipe segment and route polyline.
    c) Keep assets with distance <= half_width + clearance + 3*h_sigma. Nearest 20,000 if >20,000.
    Monte Carlo: rng = numpy.random.default_rng(seed=42) per request.
      cover ~ N(depth_mu, depth_sigma) clipped at 0.0.
      offset ~ N(distance, h_sigma).
      conflict if |offset| <= half_width + clearance AND cover <= trench_depth + clearance.
    """
    route_arr = np.array(route, dtype=np.float64)
    route_lon = route_arr[:, 0]
    route_lat = route_arr[:, 1]
    route_x, route_y = lonlat_to_xy(route_lon, route_lat)

    # Route bounding box in meters
    r_minx, r_maxx = np.min(route_x), np.max(route_x)
    r_miny, r_maxy = np.min(route_y), np.max(route_y)

    h_sigma_max = np.max(store.h_sigma) if len(store.h_sigma) > 0 else 1.0
    buffer_dist = trench_half_width_m + clearance_m + 3.0 * h_sigma_max

    # Step a: Prefilter by segment bounding box (minx, maxx, miny, maxy)
    bbox_mask = (
        (store.maxx >= r_minx - buffer_dist) &
        (store.minx <= r_maxx + buffer_dist) &
        (store.maxy >= r_miny - buffer_dist) &
        (store.miny <= r_maxy + buffer_dist)
    )

    candidate_indices = np.where(bbox_mask)[0]
    if len(candidate_indices) == 0:
        return {
            "assets_analysed": 0,
            "assets_affected_likely": 0,
            "assets_affected_possible": 0,
            "counts_per_risk_class": {"0": 0, "1": 0, "2": 0, "3": 0},
            "counts_per_utility": {},
            "counts_per_origin": {"derived_from_BWSSB_records": 0, "synthetic_demo": 0},
            "synthetic_conflicts": 0,
            "synthetic_notice": None,
            "results": [],
            "truncated": False,
            "total_candidates": 0,
            "assumed_depth_warning": False,
            "assumed_depth_conflicts": 0,
            "message": "No nearby pipes found within the scenario buffer zone for this route."
        }

    # Step b: Exact horizontal distance for each candidate
    cand_x0 = store.x0[candidate_indices]
    cand_y0 = store.y0[candidate_indices]
    cand_x1 = store.x1[candidate_indices]
    cand_y1 = store.y1[candidate_indices]

    # Chunk distance calculations if necessary to keep memory bounded
    chunk_size = 10000
    distances = np.empty(len(candidate_indices), dtype=np.float64)
    for i in range(0, len(candidate_indices), chunk_size):
        end = i + chunk_size
        distances[i:end] = pipe_to_route_distance(
            cand_x0[i:end], cand_y0[i:end],
            cand_x1[i:end], cand_y1[i:end],
            route_x, route_y
        )

    # Step c: Keep assets with distance <= half_width + clearance + 3 * h_sigma
    cand_h_sigma = store.h_sigma[candidate_indices]
    thresholds = trench_half_width_m + clearance_m + 3.0 * cand_h_sigma
    keep_mask = distances <= thresholds

    qual_indices = candidate_indices[keep_mask]
    qual_distances = distances[keep_mask]

    total_qual = len(qual_indices)
    truncated = False

    # If more than 20,000 remain, keep the 20,000 NEAREST by distance
    if total_qual > 20000:
        truncated = True
        nearest_order = np.argsort(qual_distances)[:20000]
        qual_indices = qual_indices[nearest_order]
        qual_distances = qual_distances[nearest_order]

    assets_analysed = len(qual_indices)
    if assets_analysed == 0:
        return {
            "assets_analysed": 0,
            "assets_affected_likely": 0,
            "assets_affected_possible": 0,
            "counts_per_risk_class": {"0": 0, "1": 0, "2": 0, "3": 0},
            "counts_per_utility": {},
            "counts_per_origin": {"derived_from_BWSSB_records": 0, "synthetic_demo": 0},
            "synthetic_conflicts": 0,
            "synthetic_notice": None,
            "results": [],
            "truncated": truncated,
            "total_candidates": total_qual,
            "assumed_depth_warning": False,
            "assumed_depth_conflicts": 0,
            "message": "No pipes within collision uncertainty distance."
        }

    # Monte Carlo simulation
    # rng = numpy.random.default_rng(seed=42) (create per request so results are reproducible)
    rng = np.random.default_rng(seed=42)

    qual_mu = store.depth_mu[qual_indices]
    qual_sigma = store.depth_sigma[qual_indices]
    qual_h_sigma = store.h_sigma[qual_indices]
    qual_consequence = store.consequence[qual_indices]
    qual_utility = store.utility[qual_indices]
    qual_method = store.depth_method[qual_indices]
    qual_origin = store.data_origin[qual_indices]
    qual_ids = store.ids[qual_indices]
    qual_lon0 = store.lon0[qual_indices]
    qual_lat0 = store.lat0[qual_indices]
    qual_lon1 = store.lon1[qual_indices]
    qual_lat1 = store.lat1[qual_indices]
    qual_diameter = store.diameter[qual_indices]
    qual_length_m = store.length_m[qual_indices]
    qual_cover0 = store.cover0[qual_indices]
    qual_cover1 = store.cover1[qual_indices]

    # Process Monte Carlo in chunks to keep memory bounded
    p_conflicts = np.empty(assets_analysed, dtype=np.float64)
    mc_chunk = 5000
    for start_idx in range(0, assets_analysed, mc_chunk):
        end_idx = min(start_idx + mc_chunk, assets_analysed)
        batch_size = end_idx - start_idx

        b_mu = qual_mu[start_idx:end_idx, np.newaxis]
        b_sigma = qual_sigma[start_idx:end_idx, np.newaxis]
        b_dist = qual_distances[start_idx:end_idx, np.newaxis]
        b_h_sigma = qual_h_sigma[start_idx:end_idx, np.newaxis]

        # Samples: (batch_size, n_samples)
        # cover ~ N(depth_mu, depth_sigma) and CLIP at 0.0 (cover can never be negative)
        cover_samples = rng.normal(loc=b_mu, scale=b_sigma, size=(batch_size, n_samples))
        cover_samples = np.maximum(cover_samples, 0.0)

        # horizontal offset ~ N(distance, h_sigma)
        offset_samples = rng.normal(loc=b_dist, scale=b_h_sigma, size=(batch_size, n_samples))

        # Conflict if |offset| <= half_width + clearance AND cover <= trench_depth + clearance
        conflict_h = np.abs(offset_samples) <= (trench_half_width_m + clearance_m)
        conflict_v = cover_samples <= (trench_depth_m + clearance_m)
        conflict_both = conflict_h & conflict_v

        p_conflicts[start_idx:end_idx] = np.mean(conflict_both, axis=1)

    # Compute risk score and risk class (vectorized)
    risk_scores = p_conflicts * qual_consequence
    risk_classes = np.digitize(risk_scores, [0.25, 0.75, 1.5], right=True).astype(np.int32)

    # Counts
    likely_mask = p_conflicts >= 0.5
    possible_mask = (p_conflicts >= 0.05) & (p_conflicts < 0.5)

    assets_affected_likely = int(np.sum(likely_mask))
    assets_affected_possible = int(np.sum(possible_mask))

    # Per risk class counts (for all affected assets p_conflict >= 0.05)
    affected_mask = p_conflicts >= 0.05
    counts_per_risk_class = {"0": 0, "1": 0, "2": 0, "3": 0}
    for rc in risk_classes[affected_mask]:
        counts_per_risk_class[str(rc)] += 1

    counts_per_utility = {}
    for u in qual_utility[affected_mask]:
        u_str = str(u)
        counts_per_utility[u_str] = counts_per_utility.get(u_str, 0) + 1

    counts_per_origin = {"derived_from_BWSSB_records": 0, "synthetic_demo": 0}
    for orig in qual_origin[affected_mask]:
        orig_str = str(orig)
        counts_per_origin[orig_str] = counts_per_origin.get(orig_str, 0) + 1

    # Per-asset results for p_conflict >= 0.05
    # (id, distance_m, p_conflict, risk_score, risk_class, depth_method, data_origin, geometry)
    affected_indices = np.where(affected_mask)[0]
    results = []
    assumed_depth_conflicts = 0
    synthetic_conflicts = 0

    for idx in affected_indices:
        dm = str(qual_method[idx])
        is_assumed = (dm == "prior_assumed")
        if is_assumed:
            assumed_depth_conflicts += 1

        orig_str = str(qual_origin[idx])
        if orig_str == "synthetic_demo":
            synthetic_conflicts += 1

        results.append({
            "id": int(qual_ids[idx]),
            "utility": str(qual_utility[idx]),
            "diameter": float(qual_diameter[idx]),
            "length_m": round(float(qual_length_m[idx]), 2),
            "cover0": round(float(qual_cover0[idx]), 3),
            "cover1": round(float(qual_cover1[idx]), 3),
            "distance_m": round(float(qual_distances[idx]), 3),
            "p_conflict": round(float(p_conflicts[idx]), 4),
            "risk_score": round(float(risk_scores[idx]), 4),
            "risk_class": int(risk_classes[idx]),
            "consequence": float(qual_consequence[idx]),
            "depth_method": dm,
            "data_origin": orig_str,
            "depth_mu": round(float(qual_mu[idx]), 3),
            "depth_sigma": round(float(qual_sigma[idx]), 3),
            "geometry": {
                "type": "LineString",
                "coordinates": [
                    [float(qual_lon0[idx]), float(qual_lat0[idx])],
                    [float(qual_lon1[idx]), float(qual_lat1[idx])]
                ]
            }
        })

    # Sort results by p_conflict descending, then risk_score descending
    results.sort(key=lambda r: (r["p_conflict"], r["risk_score"]), reverse=True)

    assumed_depth_warning = (assumed_depth_conflicts > 0)
    synthetic_notice = (
        f"{synthetic_conflicts} conflicts involve synthetic demonstration data."
        if synthetic_conflicts > 0
        else None
    )

    return {
        "assets_analysed": assets_analysed,
        "assets_affected_likely": assets_affected_likely,
        "assets_affected_possible": assets_affected_possible,
        "counts_per_risk_class": counts_per_risk_class,
        "counts_per_utility": counts_per_utility,
        "counts_per_origin": counts_per_origin,
        "synthetic_conflicts": synthetic_conflicts,
        "synthetic_notice": synthetic_notice,
        "results": results,
        "truncated": truncated,
        "total_candidates": total_qual,
        "assumed_depth_warning": assumed_depth_warning,
        "assumed_depth_conflicts": assumed_depth_conflicts,
        "message": f"Evaluated {assets_analysed} assets; {assets_affected_likely} likely conflicts and {assets_affected_possible} possible conflicts."
    }
