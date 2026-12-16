import os
import json
import logging
from contextlib import asynccontextmanager
from typing import List, Optional
import numpy as np

from fastapi import FastAPI, HTTPException, Query, status
from fastapi.responses import JSONResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator

from backend.geometry import (
    lonlat_to_xy,
    BBOX_LON_MIN,
    BBOX_LON_MAX,
    BBOX_LAT_MIN,
    BBOX_LAT_MAX
)
from backend.data import store
from backend.scenario import run_scenario_analysis

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_PATH = os.path.join(BASE_DIR, "data", "risk_assets_v3.csv")
SUMMARY_PATH = os.path.join(BASE_DIR, "sewer_depth_summary.json")

def load_dataset():
    if os.path.exists(DATA_PATH) and store.rows_loaded == 0:
        logger.info(f"Loading data from {DATA_PATH}")
        store.load_csv(DATA_PATH)

# Load data on module import so it is immediately ready for TestClient or ASGI servers
load_dataset()

@asynccontextmanager
async def lifespan(app: FastAPI):
    load_dataset()
    yield

app = FastAPI(title="ExcavationRisk API", lifespan=lifespan)

# Request Models
class ScenarioRequest(BaseModel):
    route: List[List[float]] = Field(..., description="Polyline coordinates [[lon, lat], ...]")
    trench_depth_m: float = Field(..., ge=0.3, le=10.0, description="Trench depth in metres (0.3 - 10.0)")
    trench_half_width_m: float = Field(0.6, ge=0.1, le=5.0, description="Trench half-width in metres (0.1 - 5.0)")
    clearance_m: float = Field(0.3, ge=0.0, le=2.0, description="Clearance in metres (0.0 - 2.0)")
    n_samples: int = Field(500, ge=100, le=5000, description="Monte Carlo samples (100 - 5000)")

    @field_validator("route")
    @classmethod
    def validate_route(cls, v):
        if not (2 <= len(v) <= 200):
            raise ValueError(f"Route must contain between 2 and 200 points, got {len(v)}.")

        total_length_m = 0.0
        prev_xy = None
        for i, pt in enumerate(v):
            if len(pt) != 2:
                raise ValueError(f"Point at index {i} must be [lon, lat], got {pt}.")
            lon, lat = pt[0], pt[1]
            if np.isnan(lon) or np.isnan(lat) or not np.isfinite(lon) or not np.isfinite(lat):
                raise ValueError(f"Point at index {i} contains NaN or non-finite values.")
            if not (BBOX_LON_MIN <= lon <= BBOX_LON_MAX and BBOX_LAT_MIN <= lat <= BBOX_LAT_MAX):
                raise ValueError(
                    f"Point at index {i} ({lon}, {lat}) is outside Bengaluru bounds "
                    f"({BBOX_LON_MIN}-{BBOX_LON_MAX}, {BBOX_LAT_MIN}-{BBOX_LAT_MAX})."
                )
            cur_xy = lonlat_to_xy(lon, lat)
            if prev_xy is not None:
                dx = cur_xy[0] - prev_xy[0]
                dy = cur_xy[1] - prev_xy[1]
                total_length_m += np.sqrt(dx * dx + dy * dy)
            prev_xy = cur_xy

        if total_length_m <= 0.0:
            raise ValueError(f"Total route length must be > 0 metres, got {total_length_m} m.")
        if total_length_m > 20000.0:
            raise ValueError(f"Total route length must be <= 20 km (20000 m), got {total_length_m:.1f} m.")

        return v

class MeasurementRequest(BaseModel):
    measured_cover_m: float = Field(..., ge=0.05, le=15.0, description="Cover to top (crown) of pipe in metres")
    sigma_m: float = Field(..., ge=0.01, le=2.0, description="Measurement uncertainty standard deviation in metres")

    @field_validator("measured_cover_m", "sigma_m")
    @classmethod
    def validate_finite(cls, v):
        if np.isnan(v) or not np.isfinite(v):
            raise ValueError("Value must be a finite number.")
        return v

# Endpoints
@app.get("/health")
def health():
    return {
        "status": "healthy",
        "rows_loaded": store.rows_loaded,
        "rows_rejected": store.rows_rejected,
        "counts_per_utility": store.utility_counts,
        "counts_per_origin": store.origin_counts,
    }

@app.get("/assets")
def get_assets(
    bbox: str = Query(..., description="minLon,minLat,maxLon,maxLat"),
    utility: Optional[str] = Query("sewer,sewer_trunk,water,electric,gas", description="Comma-separated utilities"),
    min_class: int = Query(0, ge=0, le=3, description="Minimum risk class filter")
):
    try:
        parts = [float(p.strip()) for p in bbox.split(",")]
        if len(parts) != 4:
            raise ValueError("bbox must contain exactly 4 comma-separated numbers.")
        min_lon, min_lat, max_lon, max_lat = parts
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Invalid bbox parameter: {e}"
        )

    # Validate bbox: min < max, inside Bengaluru box
    if not (min_lon < max_lon and min_lat < max_lat):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"bbox min coordinates must be strictly less than max coordinates: ({min_lon}, {min_lat}, {max_lon}, {max_lat})."
        )
    if not (min_lon >= BBOX_LON_MIN and max_lon <= BBOX_LON_MAX and min_lat >= BBOX_LAT_MIN and max_lat <= BBOX_LAT_MAX):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"bbox must be inside Bengaluru bounding box ({BBOX_LON_MIN}-{BBOX_LON_MAX}, {BBOX_LAT_MIN}-{BBOX_LAT_MAX})."
        )

    # Filter utilities using precomputed boolean masks
    utility_list = [u.strip() for u in utility.split(",") if u.strip()]

    # Selection: segment bounding box intersects the view (not midpoint)
    spatial_mask = (
        (store.bbox_lon_max >= min_lon) &
        (store.bbox_lon_min <= max_lon) &
        (store.bbox_lat_max >= min_lat) &
        (store.bbox_lat_min <= max_lat)
    )

    class_mask = store.risk_class >= min_class
    util_mask = np.zeros(store.rows_loaded, dtype=bool)
    for u in utility_list:
        m = store.util_masks.get(u)
        if m is not None:
            util_mask |= m
    combined_mask = spatial_mask & class_mask & util_mask

    matching_indices = np.where(combined_mask)[0]
    total_matching = len(matching_indices)

    truncated = False
    max_features = 5000
    if total_matching > max_features:
        truncated = True
        matched_classes = store.risk_class[matching_indices]
        sorted_order = np.argsort(-matched_classes)[:max_features]
        matching_indices = matching_indices[sorted_order]

    # Batch-extract arrays as Python lists for fast GeoJSON serialization
    ids_l = store.ids[matching_indices].tolist()
    lon0_l = store.lon0[matching_indices].tolist()
    lat0_l = store.lat0[matching_indices].tolist()
    lon1_l = store.lon1[matching_indices].tolist()
    lat1_l = store.lat1[matching_indices].tolist()
    util_l = store.utility[matching_indices].tolist()
    diam_l = store.diameter[matching_indices].tolist()
    dmu_l = np.round(store.depth_mu[matching_indices], 3).tolist()
    dsig_l = np.round(store.depth_sigma[matching_indices], 3).tolist()
    dmeth_l = store.depth_method[matching_indices].tolist()
    orig_l = store.data_origin[matching_indices].tolist()
    cons_l = store.consequence[matching_indices].tolist()
    rc_l = store.risk_class[matching_indices].tolist()
    pc_l = np.round(store.p_conflict[matching_indices], 4).tolist()
    len_l = np.round(store.length_m[matching_indices], 2).tolist()
    cov0_l = np.round(store.cover0[matching_indices], 3).tolist()
    cov1_l = np.round(store.cover1[matching_indices], 3).tolist()
    meas_set = store.in_memory_measurements

    features = [
        {
            "type": "Feature",
            "geometry": {
                "type": "LineString",
                "coordinates": [[x0, y0], [x1, y1]]
            },
            "properties": {
                "id": aid,
                "utility": str(u),
                "diameter": diam,
                "length_m": len_m,
                "cover0": c0,
                "cover1": c1,
                "depth_mu": dmu,
                "depth_sigma": dsig,
                "depth_method": str(dm),
                "data_origin": str(orig),
                "consequence": cons,
                "risk_class": rc,
                "p_conflict": pc,
                "measured": aid in meas_set
            }
        }
        for aid, x0, y0, x1, y1, u, diam, len_m, c0, c1, dmu, dsig, dm, orig, cons, rc, pc in zip(
            ids_l, lon0_l, lat0_l, lon1_l, lat1_l, util_l, diam_l, len_l, cov0_l, cov1_l, dmu_l, dsig_l, dmeth_l, orig_l, cons_l, rc_l, pc_l
        )
    ]

    response_data = {
        "type": "FeatureCollection",
        "features": features,
        "total_matching": total_matching,
        "truncated": truncated
    }
    return JSONResponse(content=response_data)

@app.post("/scenario")
def post_scenario(req: ScenarioRequest):
    result = run_scenario_analysis(
        route=req.route,
        trench_depth_m=req.trench_depth_m,
        trench_half_width_m=req.trench_half_width_m,
        clearance_m=req.clearance_m,
        n_samples=req.n_samples
    )
    return JSONResponse(content=result)

@app.post("/assets/{asset_id}/measurement")
def add_measurement(asset_id: int, req: MeasurementRequest):
    res = store.update_measurement(
        asset_id=asset_id,
        measured_cover_m=req.measured_cover_m,
        sigma_m=req.sigma_m
    )
    if res is None:
        raise HTTPException(status_code=404, detail=f"Asset with id {asset_id} not found.")
    return JSONResponse(content=res)

@app.delete("/measurements")
def delete_measurements():
    res = store.clear_measurements()
    return JSONResponse(content=res)

@app.get("/summary")
def get_summary():
    if os.path.exists(SUMMARY_PATH):
        with open(SUMMARY_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
        return JSONResponse(content=data)
    else:
        raise HTTPException(status_code=404, detail="Summary file sewer_depth_summary.json not found.")

# Serve frontend
FRONTEND_DIR = os.path.join(BASE_DIR, "frontend")
if os.path.exists(FRONTEND_DIR):
    app.mount("/static", StaticFiles(directory=FRONTEND_DIR), name="static")

@app.get("/")
def serve_index():
    index_file = os.path.join(FRONTEND_DIR, "index.html")
    if os.path.exists(index_file):
        return FileResponse(index_file)
    return JSONResponse(content={"message": "Frontend index.html not found"})
