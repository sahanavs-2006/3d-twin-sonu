# ExcavationRisk: Utility Conflict Screening System

ExcavationRisk is a high-performance FastAPI backend paired with a Leaflet web map designed to screen underground utility strike risks during proposed excavations in Bengaluru, India.

It performs 3D spatial uncertainty modelling with vectorized numpy distance geometry and Monte Carlo simulation across 223,109 utility pipeline assets (sewer gravity, sewer trunk, and water distribution).

---

## 1. How to Run

### Requirements
- Windows, macOS, or Linux
- Python 3.11+ (tested on Python 3.14.7)
- Packages: `fastapi`, `uvicorn`, `pandas`, `numpy`, `pytest`, `httpx` (no ML libraries)

### Startup Command
From the project root directory (`ExcavationRisk`):
```bash
uvicorn backend.main:app --reload --port 8000
```
Open your web browser at:
```
http://127.0.0.1:8000/
```

### Running the Test Suite
```bash
pytest tests/ -v
```

---

## 2. Data Meaning and Engineering Caveats

1. **Straight-Line Segment Approximation**:
   Underground pipes are modeled as straight line segments between coordinate endpoints (`lon0, lat0` to `lon1, lat1`). Curved pipelines or bends are represented solely as piecewise linear approximations.
2. **Cover Depth to Pipe Top (Crown)**:
   The cover depth (`depth_mu`) denotes cover depth to the **top (crown) of the pipe** in metres, with 1-sigma uncertainty `depth_sigma`. It is **NOT** the invert depth or depth to the pipe centerline.
3. **Water Pipes Depth Assumption**:
   Water distribution pipelines (`depth_method = "prior_assumed"`, 1.2 &plusmn; 0.3 m) are prior engineering rules-of-thumb, **NOT** physical field depth measurements. Whenever a conflicting pipe uses `prior_assumed`, the UI and API trigger a prominent amber warning requiring potholing verification before excavation.
4. **Sewer Depth Sources**:
   Sewer segments have cover depths calculated from physical manholes (`interpolated_2_manholes` or `one_manhole`) using invert levels and slope engineering.
5. **Static Reference Scenario vs. Dynamic Route Analysis**:
   The `p_conflict`, `risk_score`, and `risk_class` columns stored directly in `risk_assets_v2.csv` correspond only to a static baseline scenario (a 0.8 m trench placed directly above the pipe). Real excavation planning dynamically evaluates `POST /scenario`.
6. **In-Memory Bayesian Field Measurements**:
   When new potholing measurements are submitted via `POST /assets/{id}/measurement`, normal-normal conjugate Bayesian updates (`post_var = 1/(1/old_sd^2 + 1/sigma_m^2)`) update the segment in-memory. **These updates are volatile and lost when the server restarts.** The measurement is applied uniformly to the entire pipe segment. `DELETE /measurements` restores original parameters.
7. **Screening Tool Disclaimer**:
   This system is an engineering screening tool. All estimates must be physically verified on site via vacuum excavation or potholing prior to mechanical digging.

---

## 3. Data Inspection Report (Step 0)

Summary of inspection of `./data/risk_assets_v2.csv` (saved in `docs/data_inspection.txt`):
- **Row count**: 223,109 (Expected: 223,109; exact match).
- **Required Columns Present**: `id`, `utility`, `lat`, `lon`, `lon0`, `lat0`, `lon1`, `lat1`, `length_m`, `diameter`, `depth_mu`, `depth_sigma`, `h_sigma`, `depth_method`, `src`, `consequence`, `risk_class`, `p_conflict`, `risk_score`. All exist with 0 null values.
- **Statistics**:
  - `depth_mu`: min = 0.04 m, max = 10.82 m, mean = 1.1508 m
  - `depth_sigma`: min = 0.1065 m, max = 2.7521 m, mean = 0.2311 m
  - `h_sigma`: min = 0.5 m, max = 1.0 m, mean = 0.9631 m
  - `length_m`: min = 0.0 m, max = 18351.25 m, mean = 121.87 m
- **Load Rejections**:
  - 0 rows rejected (all geometries within 77.3–77.9 lon / 12.7–13.3 lat, `depth_mu >= 0`, `depth_sigma > 0`, `h_sigma > 0`).
  - 12,924 zero-length segments are properly handled as point segments.

---

## 4. Verification Results

All verification checks from the specification were executed and verified:

### a) Pytest Suite (15 Tests)
- Total test count: 15 tests across `tests/test_excavation_risk.py` and `tests/test_synthetic_fixture.py`.
- **Result**: **15 PASSED, 0 FAILED** in 4.72 seconds.
- Checked:
  - `/health` endpoint status, `rows_loaded = 251,932`, utility counts and origin counts.
  - GeoJSON LineString formatting and properties in `/assets`.
  - Input validation: Malformed inputs (bad route, 1-point route, route outside Bengaluru bounds, NaN/string coords, zero route length, `n_samples` < 100 or > 5000, negative trench depth, invalid measurement values) return HTTP 422.
  - Reproducibility: Fixed seed `rng = np.random.default_rng(seed=42)` yields bit-for-bit identical results.
  - Cover non-negativity: Cover samples are strictly clipped at 0.0.
  - Large candidate handling: > 20,000 candidates triggers truncation returning the 20,000 nearest candidates.
  - Crossing test on real pipe matching analytic formula within $\pm 0.05$.
  - Preservation of electric ($consequence = 4$) and gas ($consequence = 5$) values and synthetic demo flags.
  - Preservation of all 223,109 original BWSSB assets without depth changes.
  - Dynamic route through synthetic asset returning synthetic tags and conflict notice.

### b) Automated Playwright Browser Verification (1440x900 & 1920x1080)
Executed via `tests/verify_ui_playwright.py` using headless Chromium:
- **Console errors**: `0` (clean execution across all tabs).
- **Bounding box overlap check**: `0` overlapping regions between top bar, left rail, tab bar, inspector, legend, and view controls across both 1440x900 and 1920x1080 viewports.
- **Forbidden text search**: Found `0` occurrences of forbidden raw terms (`"assumed"`, `"assumption"`, `"prior"`, `"$"`, `"\text"`). All cover texts formatted as plain strings, e.g. `cover 1.55 +/- 0.11 m`.
- **Sample Pipe 29106 Route Verification**:
  - Route: `[[77.56950, 12.96640], [77.56950, 12.96710]]`, trench 1.5 m, half-width 0.6 m, clearance 0.25 m.
  - Pipe #29106 verified present in 2D map, 3D InstancedMesh model, Cross-section chart, and Cross-section table with synchronised inspector selection.
- **2 km Central Bengaluru Route**:
  - Opens directly on busiest 250 m window with `17 pipes in window` density badge.
  - 3D camera auto-fits route bounding box (`58 pipes in 3D view`).
  - Approximate-geometry exclusion notice displayed: `31 approximate-geometry pipes excluded`.
- **Saved Screenshots (`docs/screens/`)**:
  - `docs/screens/2d_29106.png`: 2D Map view of pipe #29106 conflict screening.
  - `docs/screens/3d_29106.png`: 3D InstancedMesh subsurface model with depth ruler and trench prism.
  - `docs/screens/cross_29106.png`: Apache ECharts cross-section and crossings data table for pipe #29106.
  - `docs/screens/2d_2km.png`: 2 km excavation route with approximate-geometry exclusion.
  - `docs/screens/3d_2km.png`: 3D model auto-fitted to 2 km route bounding box.
  - `docs/screens/cross_2km.png`: 2 km route cross-section with busiest 250 m window dataZoom.

---

## 5. Known Failures / Missing Data / Unsupported

- **Zero-length pipe geometries**: 12,924 assets in `risk_assets_v2.csv` have identical start and end coordinates (`lon0 == lon1` and `lat0 == lat1`). These represent manholes/point assets and are treated as points in distance queries.
- **In-memory measurement persistence**: Field measurements submitted via `POST /assets/{id}/measurement` are stored exclusively in server RAM and reset upon backend process restart.
- **Elevation / topography**: Terrain grade variations between manhole junctions are not modeled; depth cover is assumed uniform along the segment.
