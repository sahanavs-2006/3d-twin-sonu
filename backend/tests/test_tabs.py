import os
import re
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from fastapi.testclient import TestClient
from main import app

client = TestClient(app)


def test_1_model_benchmarks():
    resp = client.get("/api/model-benchmarks")
    assert resp.status_code == 200
    data = resp.json()

    models = data["models"]
    assert len(models) >= 4
    assert any("rule" in k.lower() for k in models.keys())

    for name, m in models.items():
        cm = m["confusion_matrix"]
        assert len(cm) == 3, f"{name} confusion matrix must be 3x3"
        assert all(len(row) == 3 for row in cm)
        assert "cv_mean" in m and "cv_std" in m

    dist = data["class_distribution"]
    for cls_name in ["Low", "Medium", "High"]:
        assert cls_name in dist
        assert dist[cls_name]["percentage"] >= 15.0

    best_acc = max(m["accuracy"] for m in models.values())
    assert 0.70 < best_acc < 0.99


def test_2_predict_risk_consistency():
    # Low-risk case: water main 3.5 m away, shallow trench 0.6 m
    r_low = client.post(
        "/api/predict-risk",
        json={
            "utility_category": "water",
            "nominal_distance_m": 3.5,
            "excavation_depth_m": 0.6,
            "utility_depth_m": 1.8,
            "horizontal_unc_m": 0.08,
            "vertical_unc_m": 0.05,
            "confidence_score": 0.95,
            "diameter_mm": 300,
            "nearby_utilities_count": 2,
        },
    )
    assert r_low.status_code == 200
    low_data = r_low.json()
    assert low_data["predicted_risk_level"] == "Low"
    assert low_data["risk_score"] < 35.0
    assert len(low_data["local_explainability"]) == 8

    # High-risk case: 11kV electrical 0.8 m away, deeper trench 1.8 m, high sigma_h
    r_high = client.post(
        "/api/predict-risk",
        json={
            "utility_category": "electrical",
            "nominal_distance_m": 0.8,
            "excavation_depth_m": 1.8,
            "utility_depth_m": 1.2,
            "horizontal_unc_m": 0.85,
            "vertical_unc_m": 0.40,
            "confidence_score": 0.65,
            "diameter_mm": 110,
            "nearby_utilities_count": 4,
        },
    )
    assert r_high.status_code == 200
    high_data = r_high.json()
    assert high_data["predicted_risk_level"] == "High"
    assert high_data["risk_score"] >= 60.0
    assert len(high_data["local_explainability"]) == 8


def test_3_uncertainty_utility_contributions():
    utils_resp = client.get("/api/utilities?corridor_id=blr-corridor-rvce")
    assert utils_resp.status_code == 200
    utils = utils_resp.json()
    assert len(utils) > 0

    for u in utils[:3]:
        resp = client.get(f"/api/uncertainty/utility/{u['id']}")
        assert resp.status_code == 200
        data = resp.json()
        contrib_sum = sum(t["contribution"] for t in data["terms"])
        assert abs(contrib_sum - data["computed_score"]) <= 0.002


def test_4_monte_carlo_determinism_and_monotonicity():
    base_payload = {
        "nominal_distance_m": 1.4,
        "pipe_radius_m": 0.15,
        "clearance_threshold_m": 0.6,
        "horizontal_unc_m": 0.4,
        "vertical_unc_m": 0.2,
        "iterations": 2000,
        "seed": 123,
    }
    r1 = client.post("/api/uncertainty/monte-carlo", json=base_payload).json()
    r2 = client.post("/api/uncertainty/monte-carlo", json=base_payload).json()
    assert r1 == r2

    probs = []
    for sig_h in [0.1, 0.4, 0.8, 1.3]:
        p = dict(base_payload, horizontal_unc_m=sig_h)
        res = client.post("/api/uncertainty/monte-carlo", json=p).json()
        probs.append(res["combined_conflict_probability"])
    assert probs == sorted(probs)
    assert probs[-1] > probs[0]


def test_5_decision_support_real_directives_and_optimisation():
    utils = client.get("/api/utilities?corridor_id=blr-corridor-rvce").json()
    util_codes = {u["utility_code"] for u in utils}

    resp = client.post(
        "/api/decision-support",
        json={
            "corridor_id": "blr-corridor-rvce",
            "center_x": 0.0,
            "center_y": 0.0,
            "length_m": 12.0,
            "width_m": 3.5,
            "depth_m": 2.0,
            "rotation_deg": 0.0,
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert len(data["directives"]) >= 1
    for d in data["directives"]:
        assert any(code in d["target_utility"] for code in util_codes)

    opt = data["optimisation"]
    assert opt["best_risk"] <= opt["current_risk"]


def test_6_experiment_2_calibration():
    resp = client.get("/api/experiments/2")
    assert resp.status_code == 200
    data = resp.json()
    joint = data["empirical_coverage_percentages"]["joint_3d_envelope_coverage"]
    assert 93.0 <= joint <= 97.0
    assert "Well-Calibrated" in data["calibration_status"]
    assert f"{joint:.2f}" in data["calibration_status"]


def test_7_experiment_3_detector_recall_and_consistent_text():
    resp = client.get("/api/experiments/3")
    assert resp.status_code == 200
    data = resp.json()
    det = data["detectors"]
    assert det["nominal_intersection"]["recall"] < det["uncertainty_aware"]["recall"]

    metrics = data["metrics"]
    nums_in_finding = [float(x) for x in re.findall(r"\d+(?:\.\d+)?", data["critical_finding"])]
    allowed = {
        float(data["scenarios_evaluated"]),
        float(data["ground_truth_collisions"]),
        float(metrics["nominal_baseline_false_negatives"]),
        float(metrics["uncertainty_aware_false_negatives"]),
        float(metrics["nominal_recall_percent"]),
        float(metrics["uncertainty_recall_percent"]),
        float(metrics["false_negative_prevention_rate_percent"]),
    }
    for num in nums_in_finding:
        assert num in allowed, f"Unexpected number {num} in critical_finding"


def test_8_experiment_6_corridor_and_seed_sensitivity():
    r_rvce_1 = client.get("/api/experiments/6?corridor_id=blr-corridor-rvce&seed=606").json()
    r_rvce_2 = client.get("/api/experiments/6?corridor_id=blr-corridor-rvce&seed=707").json()
    r_mg = client.get("/api/experiments/6?corridor_id=blr-corridor-mgroad&seed=606").json()

    assert r_rvce_1["scenarios"] != r_rvce_2["scenarios"]
    assert r_rvce_1["scenarios"] != r_mg["scenarios"]

    all_layers = r_rvce_1["scenarios"][0]
    assert "All 4 Layers" in all_layers["scenario"]
    min_strike = min(s["incident_strike_rate"] for s in r_rvce_1["scenarios"])
    assert all_layers["incident_strike_rate"] == min_strike
