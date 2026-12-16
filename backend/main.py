import os
import sys
import json
import uuid

# Ensure backend directory is in python module search path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from typing import Dict, Any, List, Optional
from fastapi import FastAPI, UploadFile, File, Form, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from database import get_db_connection, init_db
from services.uncertainty import (
    ASCE_QL_SPECS,
    CONFIDENCE_THRESHOLDS,
    CONFIDENCE_WEIGHTS,
    calculate_confidence_score,
    explain_confidence,
    generate_3d_uncertainty_envelope,
    monte_carlo_strike_probability,
)
from services.depth_estimation import estimate_utility_depth
from services.conflict_detection import evaluate_excavation_conflict
from services.risk_engine import risk_engine
from services.decision_support import build_decision_support, run_simulation
from services.ingestion import ingest_geospatial_file
from services.validation_experiments import (
    run_experiment_1_data_fusion_comparison,
    run_experiment_2_uncertainty_calibration,
    run_experiment_3_conflict_baseline_comparison,
    run_experiment_4_model_evaluation,
    run_experiment_5_sensitivity_analysis,
    run_experiment_6_missing_records_impact
)
from route_corridor_2d import router as blr_route_router

app = FastAPI(
    title="Uncertainty-Aware 3D Urban Underground Infrastructure Digital Twin API",
    description="Research-Grade Geospatial & Decision Support API for Bengaluru Underground Infrastructure - RV College of Engineering",
    version="2.0.0"
)

# Enable CORS for local and frontend development
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(blr_route_router)

@app.on_event("startup")
def startup_event():
    init_db()

# --- Pydantic Schemas ---
class ExcavationSimulationRequest(BaseModel):
    corridor_id: str
    center_lat: Optional[float] = 12.9238
    center_lon: Optional[float] = 77.4988
    center_x: float = Field(0.0, ge=-20.0, le=20.0)
    center_y: float = Field(0.0, ge=-8.0, le=8.0)
    length_m: float = Field(12.0, ge=2.0, le=50.0)
    width_m: float = Field(3.5, ge=1.0, le=15.0)
    depth_m: float = Field(2.0, ge=0.5, le=10.0)
    rotation_deg: float = Field(0.0, ge=-180.0, le=180.0)
    trench_purpose: Optional[str] = "Road Widening & White-Topping Trench"
    custom_utilities: Optional[List[Dict[str, Any]]] = None

class RiskPredictionRequest(BaseModel):
    utility_category: str
    nominal_distance_m: float = Field(ge=0.0, le=100.0)
    excavation_depth_m: float = Field(gt=0.0, le=10.0)
    utility_depth_m: float = Field(gt=0.0, le=30.0)
    horizontal_unc_m: float = Field(ge=0.0, le=10.0)
    vertical_unc_m: float = Field(ge=0.0, le=10.0)
    confidence_score: float = Field(ge=0.0, le=1.0)
    diameter_mm: Optional[float] = Field(200.0, gt=0.0, le=5000.0)
    nearby_utilities_count: Optional[int] = Field(3, ge=1, le=1000000)

class MonteCarloRequest(BaseModel):
    nominal_distance_m: float = Field(ge=0.0, le=50.0)
    pipe_radius_m: float = Field(gt=0.0, le=5.0)
    clearance_threshold_m: float = Field(ge=0.0, le=10.0)
    horizontal_unc_m: float = Field(ge=0.01, le=10.0)
    vertical_unc_m: float = Field(ge=0.01, le=10.0)
    iterations: int = Field(1000, ge=50, le=20000)
    seed: int = Field(42)

# --- API Endpoints ---

@app.get("/api/health")
def health():
    return {
        "project": "Uncertainty-Aware 3D Urban Underground Infrastructure Digital Twin",
        "institution": "RV College of Engineering, Bengaluru",
        "status": "Operational",
        "api_docs": "/docs",
        "version": "2.0.0"
    }

@app.get("/api/dashboard-stats")
def get_dashboard_stats():
    conn = get_db_connection()
    cursor = conn.cursor()

    # Total utilities
    cursor.execute("SELECT COUNT(*) FROM utilities")
    total_utilities = cursor.fetchone()[0]

    # Category distribution
    cursor.execute("SELECT category, COUNT(*) FROM utilities GROUP BY category")
    cat_dist = {row[0]: row[1] for row in cursor.fetchall()}

    # ASCE Quality Level distribution
    cursor.execute("SELECT asce_quality_level, COUNT(*) FROM utilities GROUP BY asce_quality_level")
    asce_dist = {row[0]: row[1] for row in cursor.fetchall()}

    # Confidence class distribution
    cursor.execute("SELECT confidence_class, COUNT(*) FROM utilities GROUP BY confidence_class")
    conf_dist = {row[0]: row[1] for row in cursor.fetchall()}

    # Total datasets
    cursor.execute("SELECT COUNT(*) FROM dataset_inventory")
    total_datasets = cursor.fetchone()[0]

    # Total corridors
    cursor.execute("SELECT COUNT(*) FROM corridors")
    total_corridors = cursor.fetchone()[0]

    conn.close()

    return {
        "total_utilities": total_utilities,
        "total_datasets": total_datasets,
        "total_corridors": total_corridors,
        "category_distribution": cat_dist,
        "asce_ql_distribution": asce_dist,
        "confidence_distribution": conf_dist,
        "active_pilot_corridor": "RV College - Mysore Road Corridor",
        "institution": "RV College of Engineering, Bengaluru"
    }

@app.get("/api/corridors")
def get_corridors():
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM corridors ORDER BY pilot_study DESC, name ASC")
    rows = cursor.fetchall()
    conn.close()

    corridors = []
    for r in rows:
        corridors.append({
            "id": r["id"],
            "name": r["name"],
            "ward_name": r["ward_name"],
            "ward_no": r["ward_no"],
            "zone": r["zone"],
            "center_lat": r["center_lat"],
            "center_lon": r["center_lon"],
            "description": r["description"],
            "pilot_study": bool(r["pilot_study"]),
            "bounds": json.loads(r["bounds_json"]) if r["bounds_json"] else None
        })
    return corridors

@app.get("/api/datasets")
def get_dataset_inventory():
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM dataset_inventory ORDER BY is_demonstration ASC, reliability_weight DESC")
    rows = cursor.fetchall()
    conn.close()

    datasets = []
    for r in rows:
        datasets.append({
            "id": r["id"],
            "dataset_name": r["dataset_name"],
            "department": r["department"],
            "source_url": r["source_url"],
            "format": r["format"],
            "geographic_coverage": r["geographic_coverage"],
            "attributes": r["attributes"],
            "availability_status": r["availability_status"],
            "access_code": r["access_code"],
            "license": r["license"],
            "asce_ql_baseline": r["asce_ql_baseline"],
            "reliability_weight": r["reliability_weight"],
            "limitations": r["limitations"],
            "last_inspected": r["last_inspected"],
            "is_demonstration": bool(r["is_demonstration"])
        })
    return datasets

@app.post("/api/datasets/upload")
async def upload_dataset(
    file: UploadFile = File(...),
    department: str = Form("Municipal Department"),
    corridor_id: str = Form("blr-corridor-rvce")
):
    try:
        content = await file.read()
        text_content = content.decode("utf-8", errors="replace")
        result = ingest_geospatial_file(
            file_content=text_content,
            filename=file.filename,
            department=department,
            corridor_id=corridor_id
        )
        return result
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.get("/api/datasets/files")
def list_dataset_files():
    datasets_base = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "datasets"))
    benchmarks_dir = os.path.join(datasets_base, "bengaluru_benchmarks")
    uploads_dir = os.path.join(datasets_base, "raw_uploads")

    files_list = []
    for category, directory in [("benchmark", benchmarks_dir), ("upload", uploads_dir)]:
        if os.path.exists(directory):
            for fname in os.listdir(directory):
                fpath = os.path.join(directory, fname)
                if os.path.isfile(fpath):
                    files_list.append({
                        "filename": fname,
                        "category": category,
                        "relative_path": os.path.relpath(fpath, datasets_base).replace("\\", "/"),
                        "size_bytes": os.path.getsize(fpath),
                        "modified_at": os.path.getmtime(fpath)
                    })
    return {
        "datasets_folder": datasets_base.replace("\\", "/"),
        "total_files": len(files_list),
        "files": files_list
    }

@app.get("/api/datasets/download-all")
def download_all_datasets():
    datasets_base = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "datasets"))
    zip_bundle_path = os.path.join(datasets_base, "Bengaluru_Complete_Infrastructure_Datasets.zip")
    if not os.path.exists(zip_bundle_path):
        zip_bundle_path = os.path.join(datasets_base, "bengaluru_infrastructure_datasets.zip")
    from fastapi.responses import FileResponse
    return FileResponse(
        zip_bundle_path,
        media_type="application/zip",
        filename="Bengaluru_Complete_Infrastructure_Datasets.zip"
    )

@app.get("/api/utilities")
def get_utilities(
    corridor_id: Optional[str] = Query(None),
    include_demo: bool = Query(True)
):
    conn = get_db_connection()
    cursor = conn.cursor()

    query = "SELECT * FROM utilities WHERE 1=1"
    params = []

    if corridor_id:
        query += " AND corridor_id = ?"
        params.append(corridor_id)

    if not include_demo:
        query += " AND is_demonstration = 0"

    cursor.execute(query, params)
    rows = cursor.fetchall()
    conn.close()

    utilities = []
    for r in rows:
        coords = json.loads(r["coordinates_json"]) if r["coordinates_json"] else []
        path_3d = json.loads(r["path_3d_json"]) if r["path_3d_json"] else []

        envelope = generate_3d_uncertainty_envelope(
            path_points=path_3d,
            horizontal_unc_m=r["horizontal_uncertainty_m"],
            vertical_unc_m=r["vertical_uncertainty_m"]
        )

        utilities.append({
            "id": r["id"],
            "utility_code": r["utility_code"],
            "category": r["category"],
            "category_name": r["category_name"],
            "source_department": r["source_department"],
            "corridor_id": r["corridor_id"],
            "geometry_type": r["geometry_type"],
            "coordinates": coords,
            "path_3d": path_3d,
            "nominal_depth_m": r["nominal_depth_m"],
            "depth_measurement_status": r["depth_measurement_status"],
            "depth_estimation_source": r["depth_estimation_source"],
            "diameter_mm": r["diameter_mm"],
            "material": r["material"],
            "installation_year": r["installation_year"],
            "data_source_id": r["data_source_id"],
            "acquisition_date": r["acquisition_date"],
            "asce_quality_level": r["asce_quality_level"],
            "confidence_score": r["confidence_score"],
            "confidence_class": r["confidence_class"],
            "horizontal_uncertainty_m": r["horizontal_uncertainty_m"],
            "vertical_uncertainty_m": r["vertical_uncertainty_m"],
            "verification_status": r["verification_status"],
            "hazard_weight": r["hazard_weight"],
            "soil_type": r["soil_type"],
            "nearest_road": r["nearest_road"],
            "is_demonstration": bool(r["is_demonstration"]),
            "uncertainty_envelope": envelope
        })
    return utilities

@app.post("/api/simulate-conflict")
def simulate_excavation_conflict(req: ExcavationSimulationRequest):
    result = run_simulation(req)
    if result["total_utilities_evaluated"] == 0:
        raise HTTPException(
            status_code=404,
            detail=f"No utility records are available for corridor '{req.corridor_id}'."
        )
    return result

@app.post("/api/decision-support")
def get_decision_support(req: ExcavationSimulationRequest):
    return build_decision_support(req)

@app.get("/api/uncertainty/utility/{utility_id}")
def get_uncertainty_for_utility(utility_id: str):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM utilities WHERE id = ?", (utility_id,))
    row = cursor.fetchone()
    if not row:
        conn.close()
        raise HTTPException(status_code=404, detail=f"Utility '{utility_id}' not found.")

    u_dict = dict(row)
    dataset_rel = None
    if u_dict.get("data_source_id"):
        cursor.execute(
            "SELECT reliability_weight FROM dataset_inventory WHERE id = ?",
            (u_dict["data_source_id"],),
        )
        ds_row = cursor.fetchone()
        if ds_row:
            dataset_rel = float(ds_row["reliability_weight"])
    conn.close()

    explanation = explain_confidence(u_dict, dataset_reliability=dataset_rel)
    horiz_unc = float(u_dict.get("horizontal_uncertainty_m") or 0.5)
    vert_unc = float(u_dict.get("vertical_uncertainty_m") or 0.3)
    explanation["envelope_semi_axes_95"] = {
        "dx": round(1.96 * horiz_unc, 3),
        "dy": round(1.96 * horiz_unc, 3),
        "dz": round(1.96 * vert_unc, 3),
    }
    explanation["utility_meta"] = {
        "category": u_dict.get("category"),
        "category_name": u_dict.get("category_name"),
        "nominal_depth_m": u_dict.get("nominal_depth_m"),
        "diameter_mm": u_dict.get("diameter_mm"),
        "horizontal_uncertainty_m": horiz_unc,
        "vertical_uncertainty_m": vert_unc,
        "installation_year": u_dict.get("installation_year"),
        "depth_measurement_status": u_dict.get("depth_measurement_status"),
        "data_source_id": u_dict.get("data_source_id"),
    }
    return explanation

@app.get("/api/uncertainty/ql-specs")
def get_uncertainty_ql_specs():
    return {
        "ql_specs": ASCE_QL_SPECS,
        "confidence_thresholds": CONFIDENCE_THRESHOLDS,
        "weights": CONFIDENCE_WEIGHTS,
    }

@app.post("/api/uncertainty/monte-carlo")
def run_monte_carlo_endpoint(req: MonteCarloRequest):
    return monte_carlo_strike_probability(
        nominal_distance_m=req.nominal_distance_m,
        pipe_radius_m=req.pipe_radius_m,
        clearance_threshold_m=req.clearance_threshold_m,
        horizontal_unc_m=req.horizontal_unc_m,
        vertical_unc_m=req.vertical_unc_m,
        iterations=req.iterations,
        seed=req.seed,
    )

def _agg_stats(items: List[Dict[str, Any]]) -> Dict[str, Any]:
    if not items:
        return {
            "count": 0,
            "mean_horiz_unc_m": 0.0,
            "min_horiz_unc_m": 0.0,
            "max_horiz_unc_m": 0.0,
            "mean_vert_unc_m": 0.0,
            "min_vert_unc_m": 0.0,
            "max_vert_unc_m": 0.0,
            "mean_confidence": 0.0,
            "min_confidence": 0.0,
            "max_confidence": 0.0,
        }
    hs = [float(x["horizontal_uncertainty_m"]) for x in items]
    vs = [float(x["vertical_uncertainty_m"]) for x in items]
    cs = [float(x["confidence_score"]) for x in items]
    return {
        "count": len(items),
        "mean_horiz_unc_m": round(sum(hs) / len(hs), 3),
        "min_horiz_unc_m": round(min(hs), 3),
        "max_horiz_unc_m": round(max(hs), 3),
        "mean_vert_unc_m": round(sum(vs) / len(vs), 3),
        "min_vert_unc_m": round(min(vs), 3),
        "max_vert_unc_m": round(max(vs), 3),
        "mean_confidence": round(sum(cs) / len(cs), 3),
        "min_confidence": round(min(cs), 3),
        "max_confidence": round(max(cs), 3),
    }

@app.get("/api/uncertainty/summary")
def get_uncertainty_summary(corridor_id: Optional[str] = Query(None)):
    conn = get_db_connection()
    cursor = conn.cursor()
    if corridor_id:
        cursor.execute("SELECT * FROM utilities WHERE corridor_id = ?", (corridor_id,))
    else:
        cursor.execute("SELECT * FROM utilities")
    rows = [dict(r) for r in cursor.fetchall()]
    conn.close()

    by_cat: Dict[str, List[Dict[str, Any]]] = {}
    by_ql: Dict[str, List[Dict[str, Any]]] = {}
    for r in rows:
        by_cat.setdefault(r["category"], []).append(r)
        by_ql.setdefault(r["asce_quality_level"], []).append(r)

    return {
        "corridor_id": corridor_id,
        "overall": _agg_stats(rows),
        "by_category": {k: _agg_stats(v) for k, v in by_cat.items()},
        "by_ql": {k: _agg_stats(v) for k, v in sorted(by_ql.items())},
    }

@app.post("/api/predict-risk")
def predict_risk_standalone(req: RiskPredictionRequest):
    return risk_engine.predict_risk(
        utility_category=req.utility_category,
        nominal_distance_m=req.nominal_distance_m,
        excavation_depth_m=req.excavation_depth_m,
        utility_depth_m=req.utility_depth_m,
        horizontal_unc_m=req.horizontal_unc_m,
        vertical_unc_m=req.vertical_unc_m,
        confidence_score=req.confidence_score,
        diameter_mm=req.diameter_mm or 200.0,
        nearby_utilities_count=req.nearby_utilities_count or 3
    )

@app.get("/api/experiments/all")
def get_all_experiments(
    seed: Optional[int] = Query(None),
    corridor_id: str = Query("blr-corridor-rvce"),
):
    return {
        "experiment_1": run_experiment_1_data_fusion_comparison(seed=seed if seed is not None else 101),
        "experiment_2": run_experiment_2_uncertainty_calibration(seed=seed if seed is not None else 202),
        "experiment_3": run_experiment_3_conflict_baseline_comparison(seed=seed if seed is not None else 303),
        "experiment_4": run_experiment_4_model_evaluation(seed=seed if seed is not None else 42),
        "experiment_5": run_experiment_5_sensitivity_analysis(seed=seed if seed is not None else 505),
        "experiment_6": run_experiment_6_missing_records_impact(
            corridor_id=corridor_id, seed=seed if seed is not None else 606
        ),
    }

@app.get("/api/experiments/{exp_id}")
def get_single_experiment(
    exp_id: int,
    seed: Optional[int] = Query(None),
    corridor_id: str = Query("blr-corridor-rvce"),
):
    if exp_id == 1:
        return run_experiment_1_data_fusion_comparison(seed=seed if seed is not None else 101)
    elif exp_id == 2:
        return run_experiment_2_uncertainty_calibration(seed=seed if seed is not None else 202)
    elif exp_id == 3:
        return run_experiment_3_conflict_baseline_comparison(seed=seed if seed is not None else 303)
    elif exp_id == 4:
        return run_experiment_4_model_evaluation(seed=seed if seed is not None else 42)
    elif exp_id == 5:
        return run_experiment_5_sensitivity_analysis(seed=seed if seed is not None else 505)
    elif exp_id == 6:
        return run_experiment_6_missing_records_impact(
            corridor_id=corridor_id, seed=seed if seed is not None else 606
        )
    else:
        raise HTTPException(status_code=404, detail="Invalid experiment ID. Use 1 to 6.")

@app.get("/api/model-benchmarks")
def get_model_benchmarks():
    return risk_engine.get_benchmarks()

# Mount and serve built frontend static assets if available
frontend_dist = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "frontend", "dist"))
if os.path.exists(frontend_dist):
    from fastapi.staticfiles import StaticFiles
    from fastapi.responses import FileResponse

    assets_dir = os.path.join(frontend_dist, "assets")
    if os.path.exists(assets_dir):
        app.mount("/assets", StaticFiles(directory=assets_dir), name="assets")

    _NO_CACHE_HEADERS = {"Cache-Control": "no-store, no-cache, must-revalidate, max-age=0"}

    @app.get("/")
    def serve_root():
        return FileResponse(os.path.join(frontend_dist, "index.html"), headers=_NO_CACHE_HEADERS)

    @app.get("/{full_path:path}")
    def serve_frontend_spa(full_path: str):
        file_path = os.path.join(frontend_dist, full_path)
        if os.path.exists(file_path) and os.path.isfile(file_path):
            return FileResponse(file_path, headers=_NO_CACHE_HEADERS if full_path.endswith(".html") else None)
        return FileResponse(os.path.join(frontend_dist, "index.html"), headers=_NO_CACHE_HEADERS)

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8000)
