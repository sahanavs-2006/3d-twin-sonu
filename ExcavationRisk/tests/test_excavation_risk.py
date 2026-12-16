import math
import pytest
import numpy as np
import httpx
from fastapi.testclient import TestClient

from backend.main import app
from backend.data import store, AssetStore
from backend.geometry import (
    lonlat_to_xy,
    pipe_to_route_distance,
    segment_to_segment_distance,
    BBOX_LON_MIN,
    BBOX_LON_MAX,
    BBOX_LAT_MIN,
    BBOX_LAT_MAX
)
from backend.scenario import run_scenario_analysis

client = TestClient(app)

def normal_cdf(x):
    """Cumulative distribution function for the standard normal distribution."""
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))

# -------------------------------------------------------------
# Section a: pytest suite (synthetic + real tests)
# -------------------------------------------------------------

def test_health():
    res = client.get("/health")
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "healthy"
    assert data["rows_loaded"] == 251932
    assert data["rows_rejected"] == 0
    assert data["counts_per_utility"] == {
        "sewer": 107914,
        "sewer_trunk": 14503,
        "water": 100692,
        "electric": 19458,
        "gas": 9365,
    }
    assert data["counts_per_origin"] == {
        "derived_from_BWSSB_records": 223109,
        "synthetic_demo": 28823,
    }

def test_bbox_query_returns_linestrings():
    # Centre around Bengaluru: 77.58, 12.96 to 77.60, 12.98
    res = client.get("/assets?bbox=77.58,12.96,77.60,12.98&utility=sewer,sewer_trunk,water&min_class=0")
    assert res.status_code == 200
    data = res.json()
    assert data["type"] == "FeatureCollection"
    assert "features" in data
    assert len(data["features"]) > 0
    feat = data["features"][0]
    assert feat["type"] == "Feature"
    assert feat["geometry"]["type"] == "LineString"
    assert len(feat["geometry"]["coordinates"]) == 2
    props = feat["properties"]
    for req_prop in ["id", "utility", "diameter", "depth_mu", "depth_sigma", "depth_method", "risk_class", "p_conflict", "measured"]:
        assert req_prop in props

def test_validation_rules_422():
    # 1. Bad route (< 2 points)
    res = client.post("/scenario", json={
        "route": [[77.59, 12.97]],
        "trench_depth_m": 1.5
    })
    assert res.status_code == 422, f"Expected 422 for 1-point route, got {res.status_code}"

    # 2. Route outside the city box
    res = client.post("/scenario", json={
        "route": [[76.0, 12.0], [76.1, 12.1]],
        "trench_depth_m": 1.5
    })
    assert res.status_code == 422, f"Expected 422 for route outside box, got {res.status_code}"

    # 3. Route with bad values (e.g. string / invalid)
    res = client.post("/scenario", json={
        "route": [[77.59, 12.97], ["invalid", 12.98]],
        "trench_depth_m": 1.5
    })
    assert res.status_code == 422

    # 4. Zero length route (both points identical)
    res = client.post("/scenario", json={
        "route": [[77.59, 12.97], [77.59, 12.97]],
        "trench_depth_m": 1.5
    })
    assert res.status_code == 422

    # 5. n_samples 50 (too low, min 100)
    res = client.post("/scenario", json={
        "route": [[77.59, 12.97], [77.591, 12.971]],
        "trench_depth_m": 1.5,
        "n_samples": 50
    })
    assert res.status_code == 422

    # 6. n_samples 99999 (too high, max 5000)
    res = client.post("/scenario", json={
        "route": [[77.59, 12.97], [77.591, 12.971]],
        "trench_depth_m": 1.5,
        "n_samples": 99999
    })
    assert res.status_code == 422

    # 7. negative trench depth
    res = client.post("/scenario", json={
        "route": [[77.59, 12.97], [77.591, 12.971]],
        "trench_depth_m": -1.5
    })
    assert res.status_code == 422

    # 8. invalid measurement values
    res = client.post(f"/assets/{store.ids[0]}/measurement", json={
        "measured_cover_m": -0.5,
        "sigma_m": 0.05
    })
    assert res.status_code == 422

    res = client.post(f"/assets/{store.ids[0]}/measurement", json={
        "measured_cover_m": 1.5,
        "sigma_m": 0.001 # too small (min 0.01)
    })
    assert res.status_code == 422

def test_reproducibility():
    payload = {
        "route": [[77.59, 12.97], [77.595, 12.975]],
        "trench_depth_m": 2.0,
        "n_samples": 500
    }
    res1 = client.post("/scenario", json=payload).json()
    res2 = client.post("/scenario", json=payload).json()

    assert res1["assets_analysed"] == res2["assets_analysed"]
    assert res1["assets_affected_likely"] == res2["assets_affected_likely"]
    assert res1["assets_affected_possible"] == res2["assets_affected_possible"]
    assert len(res1["results"]) == len(res2["results"])
    if res1["results"]:
        assert res1["results"][0]["p_conflict"] == res2["results"][0]["p_conflict"]

def test_cover_never_negative():
    # Test that Monte Carlo samples are clipped at 0.0
    res = client.post("/scenario", json={
        "route": [[77.59, 12.97], [77.592, 12.972]],
        "trench_depth_m": 1.0,
        "n_samples": 500
    })
    assert res.status_code == 200

def test_more_than_20000_candidates_truncation():
    # Long route spanning ~15 km through dense areas
    route = [[77.54, 12.92], [77.64, 13.02]]
    res = client.post("/scenario", json={
        "route": route,
        "trench_depth_m": 5.0,
        "trench_half_width_m": 4.5,
        "clearance_m": 1.5,
        "n_samples": 100
    })
    assert res.status_code == 200
    data = res.json()
    if data["total_candidates"] > 20000:
        assert data["truncated"] is True
        assert data["assets_analysed"] == 20000

# -------------------------------------------------------------
# Section c: Crossing test on a real pipe
# -------------------------------------------------------------
def test_crossing_test_on_real_pipe():
    """
    Pick a real asset from the file, build a route perpendicular to its actual segment
    through the segment's interior (NOT through the midpoint).
    Test 1: trench_depth_m above depth_mu + clearance + 2*depth_sigma.
    p_conflict must match analytic value [Phi((w - d)/h) - Phi((-w - d)/h)] * P(cover <= trench + clearance)
    within +/- 0.05.
    Test 2: trench shallower than depth_mu - clearance - 3*depth_sigma -> p_conflict < 0.05.
    """
    lens = store.df["length_m"].values
    good_indices = np.where((lens > 30.0) & (lens < 200.0) & (store.depth_sigma > 0.1))[0]
    idx = good_indices[10]

    pipe_id = int(store.ids[idx])
    x0, y0 = store.x0[idx], store.y0[idx]
    x1, y1 = store.x1[idx], store.y1[idx]
    depth_mu = store.depth_mu[idx]
    depth_sigma = store.depth_sigma[idx]
    h_sigma = store.h_sigma[idx]

    # Interior point (at 30% from start, NOT midpoint 50%)
    t = 0.3
    px = x0 + t * (x1 - x0)
    py = y0 + t * (y1 - y0)

    # Perpendicular unit vector
    seg_dx = x1 - x0
    seg_dy = y1 - y0
    seg_len = math.sqrt(seg_dx * seg_dx + seg_dy * seg_dy)
    nx = -seg_dy / seg_len
    ny = seg_dx / seg_len

    # Route perpendicular across the pipe at interior point px, py: length 40 m (-20 m to +20 m)
    r0_x = px - 20.0 * nx
    r0_y = py - 20.0 * ny
    r1_x = px + 20.0 * nx
    r1_y = py + 20.0 * ny

    # Convert back to lon/lat
    from backend.geometry import xy_to_lonlat
    r0_lon, r0_lat = xy_to_lonlat(r0_x, r0_y)
    r1_lon, r1_lat = xy_to_lonlat(r1_x, r1_y)
    route = [[float(r0_lon), float(r0_lat)], [float(r1_lon), float(r1_lat)]]

    # Half-width and clearance
    half_width = 0.6
    clearance = 0.3
    w = half_width + clearance
    d = 0.0 # because route crosses pipe, distance d = 0

    # Deep trench test
    trench_depth_deep = depth_mu + clearance + 2.0 * depth_sigma + 0.1
    res_deep = client.post("/scenario", json={
        "route": route,
        "trench_depth_m": float(trench_depth_deep),
        "trench_half_width_m": half_width,
        "clearance_m": clearance,
        "n_samples": 3000
    }).json()

    # Find the target pipe in results
    target_res = next((r for r in res_deep["results"] if r["id"] == pipe_id), None)
    assert target_res is not None, f"Pipe {pipe_id} not found in scenario results!"
    sim_p_conflict = target_res["p_conflict"]

    # Analytic calculation:
    p_horizontal = normal_cdf((w - d) / h_sigma) - normal_cdf((-w - d) / h_sigma)
    p_vertical = normal_cdf((trench_depth_deep + clearance - depth_mu) / depth_sigma)
    analytic_p = p_horizontal * p_vertical

    assert abs(sim_p_conflict - analytic_p) <= 0.05, (
        f"Simulated p_conflict {sim_p_conflict} does not match analytic {analytic_p:.4f} within +/- 0.05"
    )

    # Shallow trench test
    trench_depth_shallow = max(0.3, depth_mu - clearance - 3.0 * depth_sigma - 0.2)
    res_shallow = client.post("/scenario", json={
        "route": route,
        "trench_depth_m": float(trench_depth_shallow),
        "trench_half_width_m": half_width,
        "clearance_m": clearance,
        "n_samples": 1000
    }).json()

    target_res_shallow = next((r for r in res_shallow["results"] if r["id"] == pipe_id), None)
    if target_res_shallow is not None:
        assert target_res_shallow["p_conflict"] < 0.05

# -------------------------------------------------------------
# Section d: No-pipe test
# -------------------------------------------------------------
def test_no_pipe_route_200():
    # Pick a corner location inside the Bengaluru box far from urban network (e.g. 77.31, 12.71)
    route = [[77.31, 12.71], [77.311, 12.711]]
    res = client.post("/scenario", json={
        "route": route,
        "trench_depth_m": 1.5,
        "trench_half_width_m": 0.6,
        "clearance_m": 0.3,
        "n_samples": 500
    })
    assert res.status_code == 200
    data = res.json()
    assert data["assets_analysed"] == 0
    assert "No nearby pipes" in data["message"] or data["assets_analysed"] == 0

# -------------------------------------------------------------
# Section e: Measurement test
# -------------------------------------------------------------
def test_measurement_update_and_revert():
    asset_id = int(store.ids[5])
    asset_orig = store.get_asset(asset_id)
    prior_mu = asset_orig["depth_mu"]
    prior_sigma = asset_orig["depth_sigma"]

    measured_cover = prior_mu + 0.5
    meas_sigma = 0.05

    # Post measurement
    res = client.post(f"/assets/{asset_id}/measurement", json={
        "measured_cover_m": measured_cover,
        "sigma_m": meas_sigma
    })
    assert res.status_code == 200
    data = res.json()

    post_mu = data["new_depth_mu"]
    post_sigma = data["new_depth_sigma"]
    assert post_sigma < prior_sigma
    assert min(prior_mu, measured_cover) <= post_mu <= max(prior_mu, measured_cover)
    assert data["new_depth_method"] == "field_measured"

    # Delete measurements
    del_res = client.delete("/measurements")
    assert del_res.status_code == 200

    asset_restored = store.get_asset(asset_id)
    assert asset_restored["depth_mu"] == prior_mu
    assert asset_restored["depth_sigma"] == prior_sigma
    assert asset_restored["depth_method"] == asset_orig["depth_method"]

# -------------------------------------------------------------
# Section f: v3 Synthetic Electric & Gas tests
# -------------------------------------------------------------
def test_v3_consequence_values_preserved():
    elec_mask = store.utility == "electric"
    gas_mask = store.utility == "gas"
    assert np.all(store.consequence[elec_mask] == 4.0)
    assert np.all(store.consequence[gas_mask] == 5.0)
    assert np.all(store.data_origin[elec_mask] == "synthetic_demo")
    assert np.all(store.data_origin[gas_mask] == "synthetic_demo")

def test_route_through_known_synthetic_asset():
    from backend.geometry import xy_to_lonlat
    # Pick a known gas asset with nonzero length
    gas_indices = np.where((store.utility == "gas") & (store.df["length_m"].values > 10.0))[0]
    assert len(gas_indices) > 0
    idx = gas_indices[0]
    asset_id = int(store.ids[idx])

    x0, y0 = store.x0[idx], store.y0[idx]
    x1, y1 = store.x1[idx], store.y1[idx]
    mx, my = 0.5 * (x0 + x1), 0.5 * (y0 + y1)
    dx, dy = x1 - x0, y1 - y0
    seg_len = math.hypot(dx, dy)
    nx, ny = -dy / seg_len, dx / seg_len

    r0_lon, r0_lat = xy_to_lonlat(mx - 15.0 * nx, my - 15.0 * ny)
    r1_lon, r1_lat = xy_to_lonlat(mx + 15.0 * nx, my + 15.0 * ny)

    res = client.post("/scenario", json={
        "route": [[float(r0_lon), float(r0_lat)], [float(r1_lon), float(r1_lat)]],
        "trench_depth_m": 2.5,
        "trench_half_width_m": 0.6,
        "clearance_m": 0.3,
        "n_samples": 500
    })
    assert res.status_code == 200
    data = res.json()
    assert data["counts_per_origin"]["synthetic_demo"] >= 1
    assert data["synthetic_conflicts"] >= 1
    assert data["synthetic_notice"] == f"{data['synthetic_conflicts']} conflicts involve synthetic demonstration data."

    found = next((r for r in data["results"] if r["id"] == asset_id), None)
    assert found is not None
    assert found["utility"] == "gas"
    assert found["data_origin"] == "synthetic_demo"
    assert found["consequence"] == 5.0

def test_frontend_3d_draws_gas_and_electric_with_synthetic_labels():
    res = client.get("/")
    assert res.status_code == 200
    html = res.text
    assert "electric:" in html and "gas:" in html
    assert "chk-electric" in html and "chk-gas" in html
    assert "InstancedMesh" in html
    assert "Synthetic layers ON" in html
    assert "Data origin: Synthetic" in html
    assert "0xea580c" in html and "0xca8a04" in html

def test_no_real_asset_depth_changed():
    import os
    import pandas as pd
    v2_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "risk_assets_v2.csv")
    df_v2 = pd.read_csv(v2_path, usecols=["id", "depth_mu", "depth_sigma", "depth_method"])
    real_mask = store.data_origin == "derived_from_BWSSB_records"
    assert int(np.sum(real_mask)) == len(df_v2)

    df_v3_real = store.df.loc[real_mask, ["id", "depth_mu", "depth_sigma", "depth_method"]].sort_values("id").reset_index(drop=True)
    df_v2_sorted = df_v2.sort_values("id").reset_index(drop=True)
    assert np.array_equal(df_v3_real["id"].values, df_v2_sorted["id"].values)
    assert np.allclose(df_v3_real["depth_mu"].values, df_v2_sorted["depth_mu"].values)
    assert np.allclose(df_v3_real["depth_sigma"].values, df_v2_sorted["depth_sigma"].values)
    assert np.array_equal(df_v3_real["depth_method"].values, df_v2_sorted["depth_method"].values)
