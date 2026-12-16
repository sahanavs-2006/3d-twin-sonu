import json
import math
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from database import get_db_connection
from services.conflict_detection import evaluate_excavation_conflict
from services.risk_engine import risk_engine

ENGINEERING_DISCLAIMER = (
    "DECISION SUPPORT DISCLAIMER: These engineering directives are generated from "
    "probabilistic geospatial fusion (ASCE 38-22) and AI risk inference. Final field "
    "excavation authorization requires on-site utility agency NOC, physical QL-A "
    "vacuum potholing where indicated, and certified site engineer sign-off."
)


def _normalize_custom_utilities(custom_list: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    normalized = []
    for u in custom_list[:60]:
        item = dict(u)
        if "path_3d_json" not in item and "path_3d" in item:
            item["path_3d_json"] = json.dumps(item["path_3d"])
        item.setdefault("diameter_mm", 200.0)
        item.setdefault("horizontal_uncertainty_m", 0.45)
        item.setdefault("vertical_uncertainty_m", 0.25)
        item.setdefault("confidence_score", 0.72)
        item.setdefault("nominal_depth_m", 1.5)
        item.setdefault("source_department", "Bengaluru GIS")
        item.setdefault("nearest_road", "Selected Route Alignment")
        item.setdefault("depth_measurement_status", "inferred")
        normalized.append(item)
    return normalized


def run_simulation(req: Any, rows: Optional[List[Any]] = None) -> Dict[str, Any]:
    """
    Reusable 3D spatial conflict + AI risk simulation for a planned excavation prism.
    """
    if rows is None:
        custom = getattr(req, "custom_utilities", None)
        if custom:
            rows = _normalize_custom_utilities(custom)
        else:
            conn = get_db_connection()
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM utilities WHERE corridor_id = ?", (req.corridor_id,))
            rows = cursor.fetchall()
            conn.close()

    excavation_dict = {
        "center_x": req.center_x,
        "center_y": req.center_y,
        "length_m": req.length_m,
        "width_m": req.width_m,
        "depth_m": req.depth_m,
        "rotation_deg": req.rotation_deg,
        "trench_purpose": req.trench_purpose,
    }

    if not rows:
        return {
            "simulation_id": f"sim-{uuid.uuid4().hex[:8]}",
            "corridor_id": req.corridor_id,
            "excavation_parameters": excavation_dict,
            "total_utilities_evaluated": 0,
            "critical_conflicts_count": 0,
            "overall_risk_score": 0.0,
            "overall_risk_class": "LOW",
            "conflicts": [],
            "engineering_recommendations": [],
        }

    conflict_results = []
    critical_count = 0
    max_risk_score = 0.0

    for r in rows:
        u_dict = dict(r)
        res = evaluate_excavation_conflict(excavation_dict, u_dict)

        risk_pred = risk_engine.predict_risk(
            utility_category=res["category"],
            nominal_distance_m=res["nominal_distance_m"],
            excavation_depth_m=req.depth_m,
            utility_depth_m=res["nominal_depth_m"],
            horizontal_unc_m=u_dict["horizontal_uncertainty_m"],
            vertical_unc_m=u_dict["vertical_uncertainty_m"],
            confidence_score=u_dict["confidence_score"],
            diameter_mm=u_dict["diameter_mm"] or 200.0,
            nearby_utilities_count=len(rows),
        )
        res["ai_risk_assessment"] = risk_pred
        res["source_department"] = u_dict.get("source_department", "Municipal Agency")
        res["nearest_road"] = u_dict.get("nearest_road", "Corridor Alignment")
        res["depth_measurement_status"] = u_dict.get("depth_measurement_status", "inferred")
        res["confidence_score"] = u_dict.get("confidence_score", 0.7)
        res["horizontal_uncertainty_m"] = u_dict.get("horizontal_uncertainty_m", 0.5)
        res["vertical_uncertainty_m"] = u_dict.get("vertical_uncertainty_m", 0.3)

        if risk_pred["risk_score"] > max_risk_score:
            max_risk_score = risk_pred["risk_score"]

        if res["severity_level"] in ["CRITICAL", "HIGH"]:
            critical_count += 1

        conflict_results.append(res)

    conflict_results.sort(
        key=lambda x: (
            0
            if x["severity_level"] == "CRITICAL"
            else 1
            if x["severity_level"] == "HIGH"
            else 2
            if x["severity_level"] == "MEDIUM"
            else 3,
            -x["conflict_probability"],
        )
    )

    overall_risk_class = (
        "CRITICAL"
        if critical_count > 0 or max_risk_score >= 60
        else "MEDIUM"
        if max_risk_score >= 35
        else "LOW"
    )

    recommendations = []
    if critical_count > 0:
        recommendations.append(
            {
                "code": "REC-01",
                "title": "Mandatory Non-Destructive Vacuum Potholing (QL-A)",
                "priority": "IMMEDIATE",
                "directive": (
                    f"Direct collision or high-uncertainty strike predicted with {critical_count} "
                    "utilities. Mechanized hydraulic excavators prohibited. Pothole to visually expose pipe datum before proceeding."
                ),
            }
        )
    if req.depth_m >= 1.5:
        recommendations.append(
            {
                "code": "REC-02",
                "title": "Trench Depth Review & Stepping",
                "priority": "HIGH",
                "directive": (
                    f"Excavation depth ({req.depth_m}m) exceeds typical Bengaluru gas (1.0m) "
                    "and 11kV electrical (1.2m) utility horizons. Consider stepping or reducing depth to 0.8m."
                ),
            }
        )
    recommendations.append(
        {
            "code": "REC-03",
            "title": "Geophysical Line Tracing on Footpath Alignment",
            "priority": "MEDIUM",
            "directive": (
                "Perform multi-frequency 400/900 MHz GPR scan along the transverse corridor "
                "boundary to upgrade QL-D records to QL-B precision."
            ),
        }
    )

    return {
        "simulation_id": f"sim-{uuid.uuid4().hex[:8]}",
        "corridor_id": req.corridor_id,
        "excavation_parameters": excavation_dict,
        "total_utilities_evaluated": len(rows),
        "critical_conflicts_count": critical_count,
        "overall_risk_score": round(float(max_risk_score), 1),
        "overall_risk_class": overall_risk_class,
        "conflicts": conflict_results,
        "engineering_recommendations": recommendations,
    }


def _category_actions(category: str, depth_m: float, severity: str) -> List[str]:
    cat = category.lower()
    if cat == "gas":
        return [
            "Verify non-conductive MDPE tracer wire continuity and perform 400/900 MHz GPR sweep.",
            "Notify GAIL Gas CGD emergency control room before any ground breaking.",
            "Prohibit mechanized excavation within 1.2 m buffer; use hand tools only.",
        ]
    if cat == "electrical":
        return [
            "Execute non-destructive air-vacuum potholing (ASCE QL-A) to expose 11kV cable duct.",
            "Coordinate BESCOM feeder isolation / LOTO permit prior to trenching.",
            "Install protective insulated warning slabs and dedicated electrical spotter.",
        ]
    if cat == "water":
        actions = [
            "Verify BWSSB isolation valve locations upstream and downstream before trenching.",
            "Expose pipe crown manually within 0.6 m clearance threshold.",
        ]
        if depth_m >= 1.5:
            actions.append(
                f"Install engineered trench shoring and thrust-block bracing (excavation depth {depth_m:.1f} m >= 1.5 m)."
            )
        return actions
    # drainage
    return [
        "Perform CCTV inspection and manhole invert dip verification to confirm crown elevation.",
        "Maintain minimum 0.8 m lateral clearance from reinforced concrete conduit.",
        "Monitor for H2S gas and groundwater seepage during trenching.",
    ]


def _standard_ref(category: str) -> str:
    cat = category.lower()
    if cat == "gas":
        return "PNGRB T4S / ASCE 38-22 / IRC:98-2011"
    if cat == "electrical":
        return "CEA Safety Regs 2023 / ASCE 38-22"
    if cat == "water":
        return "CPHEEO Manual / IRC:98-2011 / ASCE 38-22"
    return "IRC:98-2011 / ASCE 38-22"


def _fast_min_distance(
    exc_cx: float,
    exc_cy: float,
    exc_l: float,
    exc_w: float,
    exc_depth: float,
    cos_r: float,
    sin_r: float,
    path: List[Dict[str, float]],
) -> float:
    x_min, x_max = exc_cx - exc_l / 2.0, exc_cx + exc_l / 2.0
    y_min, y_max = exc_cy - exc_w / 2.0, exc_cy + exc_w / 2.0
    z_min, z_max = -exc_depth, 0.0
    min_d = float("inf")
    for i in range(len(path) - 1):
        p1, p2 = path[i], path[i + 1]
        for s in range(9):
            t = s / 8.0
            ux = p1["x"] + t * (p2["x"] - p1["x"])
            uy = p1["y"] + t * (p2["y"] - p1["y"])
            uz = p1["z"] + t * (p2["z"] - p1["z"])
            dx, dy = ux - exc_cx, uy - exc_cy
            lx = cos_r * dx + sin_r * dy
            ly = -sin_r * dx + cos_r * dy
            cx = max(x_min, min(x_max, lx))
            cy = max(y_min, min(y_max, ly))
            cz = max(z_min, min(z_max, uz))
            d = math.sqrt((lx - cx) ** 2 + (ly - cy) ** 2 + (uz - cz) ** 2)
            if d < min_d:
                min_d = d
    return min_d


def _optimise_trench(
    req: Any, rows: List[Any], current_risk: float
) -> Dict[str, Any]:
    """
    Grid search over lateral shifts dx, dy in [-4..+4] (step 1 m) and
    depth reductions d_depth in [0.0, 0.2, 0.4, 0.6] (preserving depth >= 0.5 m).
    Pre-screens with fast geometric distance + rule proxy, then evaluates the top
    candidates with the exact simulation engine.
    """
    rot = math.radians(req.rotation_deg)
    cos_r, sin_r = math.cos(rot), math.sin(rot)
    parsed_paths = []
    for r in rows:
        u = dict(r)
        path = json.loads(u["path_3d_json"]) if u.get("path_3d_json") else []
        parsed_paths.append((u, path))

    depth_deltas = [0.0, 0.2, 0.4, 0.6]
    candidates = []

    for dx in range(-4, 5):
        for dy in range(-4, 5):
            for dd in depth_deltas:
                cand_depth = round(req.depth_m - dd, 2)
                if cand_depth < 0.5:
                    continue
                if dx == 0 and dy == 0 and dd == 0.0:
                    continue
                cand_cx = req.center_x + dx
                cand_cy = req.center_y + dy
                # Fast proxy: max hazard * max(0, 1 - dist/3) * depth_ratio
                proxy_max = 0.0
                for u, path in parsed_paths:
                    d = _fast_min_distance(
                        cand_cx, cand_cy, req.length_m, req.width_m, cand_depth, cos_r, sin_r, path
                    )
                    prox = max(0.0, 1.0 - d / 3.0)
                    dr = min(1.5, cand_depth / max(0.2, float(u.get("nominal_depth_m") or 1.5))) / 1.5
                    s = float(u.get("hazard_weight") or 0.65) * (0.65 * prox + 0.35 * dr) * 100.0
                    if s > proxy_max:
                        proxy_max = s
                candidates.append((proxy_max, dx, dy, dd, cand_cx, cand_cy, cand_depth))

    candidates.sort(key=lambda item: item[0])
    best_risk = current_risk
    best_shift = (0.0, 0.0, 0.0)

    class _CandReq:
        pass

    for _, dx, dy, dd, cand_cx, cand_cy, cand_depth in candidates[:6]:
        creq = _CandReq()
        creq.corridor_id = req.corridor_id
        creq.center_x = cand_cx
        creq.center_y = cand_cy
        creq.length_m = req.length_m
        creq.width_m = req.width_m
        creq.depth_m = cand_depth
        creq.rotation_deg = req.rotation_deg
        creq.trench_purpose = req.trench_purpose
        sim = run_simulation(creq, rows=rows)
        if sim["overall_risk_score"] < best_risk:
            best_risk = sim["overall_risk_score"]
            best_shift = (float(dx), float(dy), round(-dd, 2))

    if best_risk < current_risk:
        parts = []
        if best_shift[0] != 0:
            dir_x = "East (+X)" if best_shift[0] > 0 else "West (-X)"
            parts.append(f"shift {abs(best_shift[0]):.1f} m {dir_x}")
        if best_shift[1] != 0:
            dir_y = "North (+Y)" if best_shift[1] > 0 else "South (-Y)"
            parts.append(f"shift {abs(best_shift[1]):.1f} m {dir_y}")
        if best_shift[2] != 0:
            parts.append(f"reduce depth by {abs(best_shift[2]):.1f} m")
        note = (
            f"Recommended boundary adjustment ({', '.join(parts)}) reduces peak "
            f"overall risk from {current_risk:.1f} to {best_risk:.1f}."
        )
    else:
        best_risk = current_risk
        best_shift = (0.0, 0.0, 0.0)
        note = "Current trench alignment is already optimal within ±4 m lateral shift and 0.6 m depth stepping."

    return {
        "current_risk": round(float(current_risk), 1),
        "best_risk": round(float(best_risk), 1),
        "shift_x_m": best_shift[0],
        "shift_y_m": best_shift[1],
        "depth_change_m": best_shift[2],
        "note": note,
    }


def build_decision_support(req: Any) -> Dict[str, Any]:
    custom = getattr(req, "custom_utilities", None)
    if custom:
        rows: List[Any] = _normalize_custom_utilities(custom)
    else:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM utilities WHERE corridor_id = ?", (req.corridor_id,))
        rows = cursor.fetchall()
        conn.close()

    if not rows:
        return {
            "corridor_id": req.corridor_id,
            "excavation_parameters": {
                "center_x": req.center_x,
                "center_y": req.center_y,
                "length_m": req.length_m,
                "width_m": req.width_m,
                "depth_m": req.depth_m,
                "rotation_deg": req.rotation_deg,
                "trench_purpose": req.trench_purpose,
            },
            "directives": [],
            "optimisation": {
                "current_risk": 0.0,
                "best_risk": 0.0,
                "shift_x_m": 0.0,
                "shift_y_m": 0.0,
                "depth_change_m": 0.0,
                "note": "No utilities present in this corridor to optimise against.",
            },
            "summary": {
                "overall_risk_class": "LOW",
                "overall_risk_score": 0.0,
                "critical_count": 0,
                "utilities_evaluated": 0,
                "model_version": "RandomForest-v2.4-Calibrated",
                "generated_at": datetime.now(timezone.utc).isoformat(),
                "message": f"No utility records found for corridor '{req.corridor_id}'.",
            },
            "disclaimer": ENGINEERING_DISCLAIMER,
            "conflicts": [],
        }

    sim = run_simulation(req, rows=rows)
    priority_map = {"CRITICAL": "IMMEDIATE", "HIGH": "HIGH", "MEDIUM": "MEDIUM"}

    actionable = [
        c for c in sim["conflicts"] if c["severity_level"] in ("CRITICAL", "HIGH", "MEDIUM")
    ][:8]

    directives = []
    for idx, c in enumerate(actionable, start=1):
        sev = c["severity_level"]
        prio = priority_map.get(sev, "MEDIUM")
        pt = c.get("closest_utility_point") or {"x": 0.0, "y": 0.0, "z": -c["nominal_depth_m"]}
        chainage = round(float(pt.get("x", 0.0)), 1)
        road = c.get("nearest_road") or "Corridor Alignment"
        conf_pct = round(float(c.get("confidence_score", 0.7)) * 100.0, 1)
        prob_pct = round(float(c.get("conflict_probability", 0.0)) * 100.0, 1)
        sig_h = float(c.get("horizontal_uncertainty_m", 0.5))
        sig_z = float(c.get("vertical_uncertainty_m", 0.3))
        depth_m = float(c.get("nominal_depth_m", 1.5))
        d_status = c.get("depth_measurement_status", "inferred")

        desc = (
            f"{c['category_name']} ({c['utility_code']}) at {depth_m:.2f} m depth ({d_status}) "
            f"lies {c['nominal_distance_m']:.2f} m from the planned trench with {prob_pct:.1f}% "
            f"Monte Carlo conflict probability (confidence {conf_pct:.1f}%, σ_h=±{sig_h:.2f} m, σ_z=±{sig_z:.2f} m)."
        )

        directives.append(
            {
                "id": f"dir-{c['utility_id']}-{idx}",
                "code": f"DIR-{idx:02d}",
                "priority": prio,
                "severity": sev,
                "title": f"{c['conflict_classification']}: {c['utility_code']} ({c['category'].upper()})",
                "target_utility": f"{c['utility_code']} — {c['category_name']} ({c.get('source_department', 'Agency')})",
                "location": f"{road} (Chainage {chainage:+.1f} m)",
                "description": desc,
                "standard_ref": _standard_ref(c["category"]),
                "actions": _category_actions(c["category"], req.depth_m, sev),
                "conflict_probability": c["conflict_probability"],
                "risk_score": c["ai_risk_assessment"]["risk_score"],
            }
        )

    optimisation = _optimise_trench(req, rows, sim["overall_risk_score"])

    return {
        "corridor_id": req.corridor_id,
        "excavation_parameters": sim["excavation_parameters"],
        "directives": directives,
        "optimisation": optimisation,
        "summary": {
            "overall_risk_class": sim["overall_risk_class"],
            "overall_risk_score": sim["overall_risk_score"],
            "critical_count": sim["critical_conflicts_count"],
            "utilities_evaluated": sim["total_utilities_evaluated"],
            "model_version": "RandomForest-v2.4-Calibrated",
            "generated_at": datetime.now(timezone.utc).isoformat(),
        },
        "disclaimer": ENGINEERING_DISCLAIMER,
        "conflicts": sim["conflicts"],
    }
