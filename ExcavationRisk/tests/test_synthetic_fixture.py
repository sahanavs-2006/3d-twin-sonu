import pytest
import os
import pandas as pd
from fastapi.testclient import TestClient
from backend.main import app
from backend.data import store

SYNTHETIC_CSV_PATH = os.path.join(os.path.dirname(__file__), "synthetic_assets.csv")

@pytest.fixture(scope="module")
def setup_synthetic_data():
    # Save original store state
    orig_loaded = store.rows_loaded
    orig_df = store.df
    
    # Create synthetic assets dataset
    synth_data = [
        # id, utility, lat, lon, diameter, depth_mu, depth_sigma, h_sigma, depth_method, src, length_m, lon0, lat0, lon1, lat1, consequence, trench_depth, offset, p_conflict, risk_score, risk_class, depth_basis
        [1001, "sewer", 12.97, 77.59, 150.0, 1.5, 0.2, 0.5, "interpolated_2_manholes", "synthetic", 50.0, 77.590, 12.970, 77.590, 12.9705, 10, 0.8, 0.0, 0.1, 1.0, 2, "manhole"],
        [1002, "water", 12.972, 77.592, 100.0, 1.2, 0.3, 1.0, "prior_assumed", "synthetic", 40.0, 77.592, 12.972, 77.5924, 12.972, 5, 0.8, 0.0, 0.2, 1.0, 2, "assumed"],
        [1003, "sewer_trunk", 12.975, 77.595, 600.0, 3.0, 0.4, 0.8, "one_manhole", "synthetic", 100.0, 77.595, 12.975, 77.596, 12.975, 20, 0.8, 0.0, 0.01, 0.2, 0, "manhole"],
        # Rejected rows (to verify rejection filters on load):
        [9991, "sewer", 12.97, 77.59, 150.0, -1.0, 0.2, 0.5, "one_manhole", "synthetic", 10.0, 77.59, 12.97, 77.59, 12.971, 10, 0.8, 0, 0, 0, 0, "m"], # depth_mu < 0
        [9992, "sewer", 12.97, 77.59, 150.0, 1.5, 0.0, 0.5, "one_manhole", "synthetic", 10.0, 77.59, 12.97, 77.59, 12.971, 10, 0.8, 0, 0, 0, 0, "m"], # depth_sigma <= 0
        [9993, "sewer", 11.0, 77.59, 150.0, 1.5, 0.2, 0.5, "one_manhole", "synthetic", 10.0, 77.59, 11.0, 77.59, 11.001, 10, 0.8, 0, 0, 0, 0, "m"], # lat outside Bengaluru
    ]
    cols = [
        "id", "utility", "lat", "lon", "diameter", "depth_mu", "depth_sigma", "h_sigma",
        "depth_method", "src", "length_m", "lon0", "lat0", "lon1", "lat1", "consequence",
        "trench_depth", "offset", "p_conflict", "risk_score", "risk_class", "depth_basis"
    ]
    df_synth = pd.DataFrame(synth_data, columns=cols)
    df_synth.to_csv(SYNTHETIC_CSV_PATH, index=False)

    store.load_csv(SYNTHETIC_CSV_PATH)
    yield
    
    # Teardown: reload production dataset
    real_csv = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "risk_assets_v3.csv")
    if os.path.exists(real_csv):
        store.load_csv(real_csv)
    if os.path.exists(SYNTHETIC_CSV_PATH):
        os.remove(SYNTHETIC_CSV_PATH)

def test_synthetic_fixture_load_and_rejections(setup_synthetic_data):
    client = TestClient(app)
    res = client.get("/health")
    assert res.status_code == 200
    data = res.json()
    assert data["rows_loaded"] == 3
    assert data["rows_rejected"] == 3

def test_synthetic_scenario_analysis(setup_synthetic_data):
    client = TestClient(app)
    # Route crossing asset 1001: asset 1001 is from (77.590, 12.970) to (77.590, 12.9705)
    # Perpendicular route across it: from (77.5898, 12.97025) to (77.5902, 12.97025)
    route = [[77.5898, 12.97025], [77.5902, 12.97025]]
    res = client.post("/scenario", json={
        "route": route,
        "trench_depth_m": 2.0,
        "trench_half_width_m": 0.6,
        "clearance_m": 0.3,
        "n_samples": 500
    })
    assert res.status_code == 200
    data = res.json()
    assert data["assets_analysed"] >= 1
    assert data["assets_affected_likely"] >= 1
    found_1001 = next((r for r in data["results"] if r["id"] == 1001), None)
    assert found_1001 is not None
    assert found_1001["p_conflict"] > 0.5
