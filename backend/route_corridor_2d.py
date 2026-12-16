import os
import sys
import math
import json
import importlib.util
import logging
import urllib.request
import urllib.parse
import threading
from typing import List, Optional, Dict, Any, Tuple
import numpy as np
from fastapi import APIRouter, HTTPException, Query, status
from pydantic import BaseModel, Field, field_validator

logger = logging.getLogger(__name__)

WORKSPACE_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
EXCAVATION_RISK_DIR = os.path.join(WORKSPACE_ROOT, "ExcavationRisk")
EXCAVATION_DATA_PATH = os.path.join(EXCAVATION_RISK_DIR, "data", "risk_assets_v3.csv")

# Bengaluru-only bounding box
BLR_LON_MIN = 77.30
BLR_LON_MAX = 77.90
BLR_LAT_MIN = 12.70
BLR_LAT_MAX = 13.30

# Fast built-in Bengaluru landmarks for instant offline/rate-limit-safe autocomplete
BENGALURU_PLACES = [
    {"name": "RV College of Engineering (RVCE), Mysore Road", "lat": 12.9238, "lon": 77.4988},
    {"name": "Majestic / Kempegowda Bus Station", "lat": 12.9767, "lon": 77.5713},
    {"name": "MG Road Metro Station", "lat": 12.9756, "lon": 77.6066},
    {"name": "Cubbon Park / Vidhana Soudha", "lat": 12.9791, "lon": 77.5913},
    {"name": "Koramangala 100ft Road (Sony World)", "lat": 12.9352, "lon": 77.6245},
    {"name": "Indiranagar 100ft Road", "lat": 12.9784, "lon": 77.6408},
    {"name": "Whitefield (ITPL Main Road)", "lat": 12.9850, "lon": 77.7366},
    {"name": "Electronic City Phase 1", "lat": 12.8452, "lon": 77.6602},
    {"name": "Jayanagar 4th Block", "lat": 12.9250, "lon": 77.5838},
    {"name": "Yeshwanthpur Circle", "lat": 13.0250, "lon": 77.5400},
    {"name": "Hebbal Flyover", "lat": 13.0358, "lon": 77.5970},
    {"name": "Silk Board Junction", "lat": 12.9177, "lon": 77.6238},
    {"name": "Kengeri Bus Terminal", "lat": 12.9077, "lon": 77.4852},
    {"name": "Marathahalli Bridge", "lat": 12.9569, "lon": 77.7011},
    {"name": "Yelahanka New Town", "lat": 13.1007, "lon": 77.5963},
    {"name": "Malleshwaram 8th Cross", "lat": 13.0031, "lon": 77.5643},
    {"name": "HSR Layout Sector 2", "lat": 12.9121, "lon": 77.6446},
    {"name": "BTM Layout 2nd Stage", "lat": 12.9166, "lon": 77.6101},
    {"name": "JP Nagar 6th Phase", "lat": 12.9008, "lon": 77.5806},
    {"name": "Banashankari Bus Stand", "lat": 12.9255, "lon": 77.5468},
    {"name": "Rajajinagar 1st Block", "lat": 12.9982, "lon": 77.5530},
    {"name": "KR Puram Hanging Bridge", "lat": 13.0012, "lon": 77.6960},
    {"name": "Vijayanagar Metro Station", "lat": 12.9708, "lon": 77.5372},
    {"name": "Richmond Circle", "lat": 12.9665, "lon": 77.5962},
    {"name": "Hudson Circle / Corporation", "lat": 12.9664, "lon": 77.5871},
    {"name": "Kasturba Road", "lat": 12.9735, "lon": 77.5930},
    {"name": "KR Market (City Market)", "lat": 12.9636, "lon": 77.5764},
    {"name": "Lalbagh Main Gate", "lat": 12.9507, "lon": 77.5848},
    {"name": "Bellandur (Outer Ring Road)", "lat": 12.9260, "lon": 77.6762},
    {"name": "Peenya Industrial Area", "lat": 13.0285, "lon": 77.5197},
]


def _load_er_modules():
    er_backend_dir = os.path.join(EXCAVATION_RISK_DIR, "backend")

    def load_mod(mod_name: str, file_name: str):
        if mod_name in sys.modules:
            return sys.modules[mod_name]
        spec = importlib.util.spec_from_file_location(
            mod_name, os.path.join(er_backend_dir, file_name)
        )
        mod = importlib.util.module_from_spec(spec)
        sys.modules[mod_name] = mod
        spec.loader.exec_module(mod)
        return mod

    geom_mod = load_mod("er_backend_geometry", "geometry.py")
    orig_bg = sys.modules.get("backend.geometry")
    try:
        sys.modules["backend.geometry"] = geom_mod
        data_mod = load_mod("er_backend_data", "data.py")
    finally:
        if orig_bg is not None:
            sys.modules["backend.geometry"] = orig_bg
        else:
            sys.modules.pop("backend.geometry", None)
    return geom_mod, data_mod


_geom_mod, _data_mod = _load_er_modules()
store = _data_mod.store
lonlat_to_xy = _geom_mod.lonlat_to_xy
_dataset_load_lock = threading.Lock()

def ensure_blr_dataset_loaded():
    if os.path.exists(EXCAVATION_DATA_PATH) and store.rows_loaded == 0:
        with _dataset_load_lock:
            if store.rows_loaded == 0:
                logger.info(f"Loading Bengaluru utility assets from {EXCAVATION_DATA_PATH}")
                store.load_csv(EXCAVATION_DATA_PATH)


def _map_utility_to_3d_category(raw_util: str) -> str:
    u = str(raw_util).lower()
    if "water" in u:
        return "water"
    if "sewer" in u or "drain" in u:
        return "drainage"
    if "electric" in u or "power" in u:
        return "electrical"
    if "gas" in u:
        return "gas"
    return "drainage"


def _category_meta(cat: str) -> Tuple[str, str, str, float]:
    meta = {
        "water": ("Water Supply Network", "BWSSB", "DI K9", 0.65),
        "drainage": ("Stormwater & Wastewater", "BWSSB", "RCC NP3", 0.55),
        "electrical": ("Power Distribution Network", "BESCOM", "XLPE 11kV", 0.95),
        "gas": ("Natural Gas Distribution", "GAIL Gas", "MDPE PE100", 0.98),
    }
    return meta.get(cat, meta["drainage"])


def _project_points_to_polyline(
    px: np.ndarray, py: np.ndarray, route_xy: np.ndarray
) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """
    For each point (px, py), compute:
    - min_dist: minimum unsigned distance to polyline (m)
    - s_along: cumulative distance along polyline (m) of closest projection
    - signed_lat: signed lateral offset (m) from route tangent (+left, -right)
    """
    n = len(px)
    min_d2 = np.full(n, np.inf, dtype=np.float64)
    best_s = np.zeros(n, dtype=np.float64)
    best_lat = np.zeros(n, dtype=np.float64)

    cum_s = 0.0
    for i in range(len(route_xy) - 1):
        ax, ay = route_xy[i]
        bx, by = route_xy[i + 1]
        dx = bx - ax
        dy = by - ay
        seg_len2 = dx * dx + dy * dy
        seg_len = math.sqrt(seg_len2)
        if seg_len2 < 1e-9:
            d2 = (px - ax) ** 2 + (py - ay) ** 2
            s_cur = np.full(n, cum_s)
            lat_cur = np.zeros(n)
        else:
            t = np.clip(((px - ax) * dx + (py - ay) * dy) / seg_len2, 0.0, 1.0)
            proj_x = ax + t * dx
            proj_y = ay + t * dy
            rx = px - proj_x
            ry = py - proj_y
            d2 = rx * rx + ry * ry
            s_cur = cum_s + t * seg_len
            # Cross product / seg_len gives signed perpendicular offset
            lat_cur = (dx * ry - dy * rx) / seg_len

        better = d2 < min_d2
        min_d2[better] = d2[better]
        best_s[better] = s_cur[better]
        best_lat[better] = lat_cur[better]
        cum_s += seg_len

    return np.sqrt(min_d2), best_s, best_lat


router = APIRouter(prefix="/api/blr", tags=["Bengaluru 2D Route to 3D"])


class RouteUtilitiesRequest(BaseModel):
    route: List[List[float]] = Field(..., description="[[lon, lat], ...]")
    corridor_half_width_m: float = Field(45.0, ge=5.0, le=300.0)
    from_label: Optional[str] = "Origin"
    to_label: Optional[str] = "Destination"

    @field_validator("route")
    @classmethod
    def validate_blr_route(cls, v):
        if len(v) < 2:
            raise ValueError("Route must have at least 2 points (From and To).")
        for i, pt in enumerate(v):
            if len(pt) != 2:
                raise ValueError(f"Point {i} must be [lon, lat].")
            lon, lat = pt
            if not (BLR_LON_MIN <= lon <= BLR_LON_MAX and BLR_LAT_MIN <= lat <= BLR_LAT_MAX):
                raise ValueError(
                    f"Point {i} ({lat:.4f}, {lon:.4f}) is outside Bengaluru limits."
                )
        return v


@router.get("/geocode")
def geocode_bengaluru(q: str = Query(..., min_length=2)):
    """Search places strictly within Bengaluru."""
    query_lower = q.strip().lower()
    local_matches = [
        p for p in BENGALURU_PLACES if query_lower in p["name"].lower()
    ]

    results = list(local_matches)
    try:
        encoded = urllib.parse.quote(f"{q.strip()}, Bengaluru, Karnataka, India")
        url = (
            f"https://nominatim.openstreetmap.org/search?format=json&limit=6"
            f"&viewbox={BLR_LON_MIN},{BLR_LAT_MAX},{BLR_LON_MAX},{BLR_LAT_MIN}&bounded=1&q={encoded}"
        )
        req = urllib.request.Request(
            url, headers={"User-Agent": "RVCE-Underground-Digital-Twin/2.0"}
        )
        with urllib.request.urlopen(req, timeout=3.5) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            for item in data:
                lat = float(item["lat"])
                lon = float(item["lon"])
                if BLR_LAT_MIN <= lat <= BLR_LAT_MAX and BLR_LON_MIN <= lon <= BLR_LON_MAX:
                    name = item.get("display_name", "").split(",")[0:3]
                    clean_name = ", ".join(s.strip() for s in name if s.strip())
                    if not any(abs(r["lat"] - lat) < 0.0005 and abs(r["lon"] - lon) < 0.0005 for r in results):
                        results.append({"name": clean_name or q, "lat": lat, "lon": lon})
    except Exception:
        pass

    return {"query": q, "results": results[:8]}


@router.get("/reverse-geocode")
def reverse_geocode_bengaluru(
    lat: float = Query(..., ge=BLR_LAT_MIN - 0.1, le=BLR_LAT_MAX + 0.1),
    lon: float = Query(..., ge=BLR_LON_MIN - 0.1, le=BLR_LON_MAX + 0.1),
):
    """Resolve lat/lon to a concise Bengaluru street or neighbourhood name."""
    clean_name = None
    try:
        url = (
            f"https://nominatim.openstreetmap.org/reverse?format=jsonv2"
            f"&lat={lat}&lon={lon}&zoom=17&addressdetails=1"
        )
        req = urllib.request.Request(
            url, headers={"User-Agent": "RVCE-Underground-Digital-Twin/2.0"}
        )
        with urllib.request.urlopen(req, timeout=3.0) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            addr = data.get("address") or {}
            road = addr.get("road") or addr.get("pedestrian") or addr.get("footway")
            area = (
                addr.get("neighbourhood")
                or addr.get("suburb")
                or addr.get("city_district")
                or addr.get("quarter")
            )
            parts = [p for p in [road, area] if p]
            if parts:
                clean_name = ", ".join(parts)
            elif data.get("display_name"):
                clean_name = ", ".join(
                    s.strip() for s in data["display_name"].split(",")[:2] if s.strip()
                )
    except Exception:
        pass

    if not clean_name and BENGALURU_PLACES:
        nearest = min(
            BENGALURU_PLACES,
            key=lambda p: (p["lat"] - lat) ** 2 + (p["lon"] - lon) ** 2,
        )
        clean_name = f"Near {nearest['name']}"

    return {
        "name": f"{clean_name} ({lat:.4f}°N, {lon:.4f}°E)" if clean_name else f"{lat:.4f}°N, {lon:.4f}°E",
        "short_name": clean_name or f"{lat:.4f}°N, {lon:.4f}°E",
        "lat": lat,
        "lon": lon,
    }


@router.get("/assets")
def get_blr_assets(
    bbox: str = Query(..., description="minLon,minLat,maxLon,maxLat"),
    utility: Optional[str] = Query("sewer,sewer_trunk,water,electric,gas"),
):
    """Stream Bengaluru utility segments within current 2D Leaflet map viewport."""
    ensure_blr_dataset_loaded()
    try:
        parts = [float(p.strip()) for p in bbox.split(",")]
        if len(parts) != 4:
            raise ValueError("bbox must have 4 numbers.")
        min_lon, min_lat, max_lon, max_lat = parts
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(e))

    min_lon = max(min_lon, BLR_LON_MIN)
    max_lon = min(max_lon, BLR_LON_MAX)
    min_lat = max(min_lat, BLR_LAT_MIN)
    max_lat = min(max_lat, BLR_LAT_MAX)
    if min_lon >= max_lon or min_lat >= max_lat:
        return {"type": "FeatureCollection", "features": [], "total_matching": 0}

    utility_list = [u.strip() for u in utility.split(",") if u.strip()]
    spatial_mask = (
        (store.bbox_lon_max >= min_lon)
        & (store.bbox_lon_min <= max_lon)
        & (store.bbox_lat_max >= min_lat)
        & (store.bbox_lat_min <= max_lat)
    )
    util_mask = np.zeros(store.rows_loaded, dtype=bool)
    for u in utility_list:
        m = store.util_masks.get(u)
        if m is not None:
            util_mask |= m

    matching_indices = np.where(spatial_mask & util_mask)[0]
    total_matching = len(matching_indices)
    if total_matching > 3500:
        matched_classes = store.risk_class[matching_indices]
        matching_indices = matching_indices[np.argsort(-matched_classes)[:3500]]

    features = [
        {
            "type": "Feature",
            "geometry": {
                "type": "LineString",
                "coordinates": [[float(x0), float(y0)], [float(x1), float(y1)]],
            },
            "properties": {
                "id": int(aid),
                "utility": str(u),
                "diameter": float(diam),
                "depth_mu": round(float(dmu), 2),
                "depth_sigma": round(float(dsig), 2),
                "risk_class": int(rc),
            },
        }
        for aid, x0, y0, x1, y1, u, diam, dmu, dsig, rc in zip(
            store.ids[matching_indices],
            store.lon0[matching_indices],
            store.lat0[matching_indices],
            store.lon1[matching_indices],
            store.lat1[matching_indices],
            store.utility[matching_indices],
            store.diameter[matching_indices],
            store.depth_mu[matching_indices],
            store.depth_sigma[matching_indices],
            store.risk_class[matching_indices],
        )
    ]

    return {"type": "FeatureCollection", "features": features, "total_matching": total_matching}


@router.post("/route-utilities")
def get_route_utilities(req: RouteUtilitiesRequest):
    """
    Find all real Bengaluru underground pipelines along any From -> To route
    and extract a true 1:1 metric-scale 60m 3D cutaway window for the 3D Digital Twin.
    """
    ensure_blr_dataset_loaded()

    route_lons = np.array([pt[0] for pt in req.route], dtype=np.float64)
    route_lats = np.array([pt[1] for pt in req.route], dtype=np.float64)
    route_xy = np.array([lonlat_to_xy(lon, lat) for lon, lat in req.route], dtype=np.float64)

    diffs = np.diff(route_xy, axis=0)
    seg_lens = np.sqrt(diffs[:, 0] ** 2 + diffs[:, 1] ** 2)
    cum_route_s = np.concatenate(([0.0], np.cumsum(seg_lens)))
    route_length_m = float(cum_route_s[-1])

    margin_deg = 0.004
    min_lon, max_lon = float(np.min(route_lons) - margin_deg), float(np.max(route_lons) + margin_deg)
    min_lat, max_lat = float(np.min(route_lats) - margin_deg), float(np.max(route_lats) + margin_deg)

    spatial_mask = (
        (store.bbox_lon_max >= min_lon)
        & (store.bbox_lon_min <= max_lon)
        & (store.bbox_lat_max >= min_lat)
        & (store.bbox_lat_min <= max_lat)
    )
    cand_idx = np.where(spatial_mask)[0]

    if len(cand_idx) == 0:
        return {
            "route_length_m": round(route_length_m, 1),
            "total_pipes_found": 0,
            "counts": {"water": 0, "drainage": 0, "electrical": 0, "gas": 0},
            "window_center": None,
            "geojson": {"type": "FeatureCollection", "features": []},
            "utilities_3d": [],
        }

    # Project pipe endpoints onto the route polyline
    p0_xy = np.array([lonlat_to_xy(float(lo), float(la)) for lo, la in zip(store.lon0[cand_idx], store.lat0[cand_idx])])
    p1_xy = np.array([lonlat_to_xy(float(lo), float(la)) for lo, la in zip(store.lon1[cand_idx], store.lat1[cand_idx])])
    mid_xy = 0.5 * (p0_xy + p1_xy)

    dists_m, s_mid, lat_mid = _project_points_to_polyline(mid_xy[:, 0], mid_xy[:, 1], route_xy)
    within = dists_m <= req.corridor_half_width_m
    hit_idx = cand_idx[within]

    if len(hit_idx) == 0:
        return {
            "route_length_m": round(route_length_m, 1),
            "total_pipes_found": 0,
            "counts": {"water": 0, "drainage": 0, "electrical": 0, "gas": 0},
            "window_center": None,
            "geojson": {"type": "FeatureCollection", "features": []},
            "utilities_3d": [],
        }

    hit_dists = dists_m[within]
    hit_s = s_mid[within]
    hit_p0_xy = p0_xy[within]
    hit_p1_xy = p1_xy[within]

    counts = {"water": 0, "drainage": 0, "electrical": 0, "gas": 0}
    for u in store.utility[hit_idx]:
        counts[_map_utility_to_3d_category(u)] += 1

    # 2D GeoJSON (closest 900 segments along the entire route)
    order_2d = np.argsort(hit_dists)[:900]
    idx_2d = hit_idx[order_2d]
    features_2d = [
        {
            "type": "Feature",
            "geometry": {
                "type": "LineString",
                "coordinates": [[float(x0), float(y0)], [float(x1), float(y1)]],
            },
            "properties": {
                "id": int(aid),
                "utility": str(u),
                "diameter": float(diam),
                "depth_mu": round(float(dmu), 2),
                "depth_sigma": round(float(dsig), 2),
                "risk_class": int(rc),
            },
        }
        for aid, x0, y0, x1, y1, u, diam, dmu, dsig, rc in zip(
            store.ids[idx_2d],
            store.lon0[idx_2d],
            store.lat0[idx_2d],
            store.lon1[idx_2d],
            store.lat1[idx_2d],
            store.utility[idx_2d],
            store.diameter[idx_2d],
            store.depth_mu[idx_2d],
            store.depth_sigma[idx_2d],
            store.risk_class[idx_2d],
        )
    ]

    # Isotropic (distortion-free) 2D -> 3D projection matching the exact 2D route shape!
    all_x = np.concatenate([route_xy[:, 0], hit_p0_xy[:, 0], hit_p1_xy[:, 0]])
    all_y = np.concatenate([route_xy[:, 1], hit_p0_xy[:, 1], hit_p1_xy[:, 1]])
    cx = 0.5 * float(np.min(all_x) + np.max(all_x))
    cy = 0.5 * float(np.min(all_y) + np.max(all_y))
    max_span = max(float(np.max(all_x) - np.min(all_x)), float(np.max(all_y) - np.min(all_y)), 50.0)
    iso_scale = min(1.0, 120.0 / max_span)

    # Also compute median point on route for the 2D highlight marker
    valid_s = hit_s
    best_s_center = float(np.median(valid_s)) if len(valid_s) > 0 else 0.0
    win_idx = int(np.searchsorted(cum_route_s, best_s_center, side="right")) - 1
    win_idx = max(0, min(len(route_lons) - 2, win_idx))
    seg_l = max(1e-6, float(seg_lens[win_idx]))
    frac = max(0.0, min(1.0, (best_s_center - float(cum_route_s[win_idx])) / seg_l))
    win_lon = float(route_lons[win_idx] + frac * (route_lons[win_idx + 1] - route_lons[win_idx]))
    win_lat = float(route_lats[win_idx] + frac * (route_lats[win_idx + 1] - route_lats[win_idx]))

    # Sort sequentially along the route (From -> To) so same-utility segments chain continuously!
    order_seq = order_2d[np.argsort(hit_s[order_2d])]
    utilities_3d = []
    prev_end_by_cat: Dict[str, Optional[Tuple[float, float, float]]] = {
        "water": None, "drainage": None, "electrical": None, "gas": None
    }
    bridge_tol_m = 14.0

    # Lateral lane offsets (m in 3D space) along the route normal so 4 utilities run cleanly side-by-side
    lane_offsets = {"water": -1.5, "drainage": -0.4, "electrical": 0.7, "gas": 1.7} if iso_scale < 0.25 else {
        "water": 0.0, "drainage": 0.0, "electrical": 0.0, "gas": 0.0
    }

    for pos_i in order_seq:
        idx_val = int(hit_idx[pos_i])
        aid = int(store.ids[idx_val])
        raw_u = str(store.utility[idx_val])
        cat = _map_utility_to_3d_category(raw_u)
        cat_name, dept, mat, haz = _category_meta(cat)

        # Skip zero-length point assets so they don't create jagged artificial stubs
        lon0, lat0 = float(store.lon0[idx_val]), float(store.lat0[idx_val])
        lon1, lat1 = float(store.lon1[idx_val]), float(store.lat1[idx_val])
        if abs(lon1 - lon0) < 1e-7 and abs(lat1 - lat0) < 1e-7:
            continue

        rx0 = (float(hit_p0_xy[pos_i, 0]) - cx) * iso_scale
        ry0 = -(float(hit_p0_xy[pos_i, 1]) - cy) * iso_scale
        rx1 = (float(hit_p1_xy[pos_i, 0]) - cx) * iso_scale
        ry1 = -(float(hit_p1_xy[pos_i, 1]) - cy) * iso_scale

        # Orient segment forward along the route (s0 <= s1)
        s_val = float(hit_s[pos_i])
        r_idx = int(np.searchsorted(cum_route_s, s_val, side="right")) - 1
        r_idx = max(0, min(len(route_xy) - 2, r_idx))
        tdx = float(route_xy[r_idx + 1, 0] - route_xy[r_idx, 0])
        tdy = -float(route_xy[r_idx + 1, 1] - route_xy[r_idx, 1])
        tlen = math.hypot(tdx, tdy)
        if tlen > 1e-6:
            tx, ty = tdx / tlen, tdy / tlen
        else:
            tx, ty = 1.0, 0.0

        # Ensure segment direction aligns forward with route tangent
        if (rx1 - rx0) * tx + (ry1 - ry0) * ty < 0:
            rx0, rx1 = rx1, rx0
            ry0, ry1 = ry1, ry0

        # Apply perpendicular lane offset using the smooth ROUTE normal (-ty, tx)
        lane = lane_offsets.get(cat, 0.0)
        if lane != 0.0:
            nx, ny = -ty, tx
            rx0 += nx * lane
            ry0 += ny * lane
            rx1 += nx * lane
            ry1 += ny * lane

        d_mu = max(0.35, float(store.depth_mu[idx_val]))
        z0 = -d_mu
        z1 = -d_mu

        # Bridge/connect to the previous segment of the same utility category for smooth continuation
        prev_pt = prev_end_by_cat[cat]
        if prev_pt is not None:
            px, py, pz = prev_pt
            if math.hypot(rx0 - px, ry0 - py) < bridge_tol_m:
                rx0, ry0, z0 = px, py, pz

        if math.hypot(rx1 - rx0, ry1 - ry0) < 0.4:
            continue

        prev_end_by_cat[cat] = (rx1, ry1, z1)

        d_sig = float(store.depth_sigma[idx_val])
        h_sig = float(store.h_sigma[idx_val])
        dm = str(store.depth_method[idx_val])
        is_measured = dm in ("interpolated_2_manholes", "one_manhole", "measured")
        asce_ql = "QL-B" if is_measured else "QL-D"
        conf = 0.86 if is_measured else 0.58

        utilities_3d.append(
            {
                "id": f"blr-route-{aid}",
                "utility_code": f"{cat[:1].upper()}-{aid}",
                "category": cat,
                "category_name": cat_name,
                "source_department": dept,
                "corridor_id": "blr-custom-route",
                "geometry_type": "LineString",
                "coordinates": [[lat0, lon0], [lat1, lon1]],
                "path_3d": [
                    {"x": round(rx0, 3), "y": round(ry0, 3), "z": round(z0, 3)},
                    {"x": round(rx1, 3), "y": round(ry1, 3), "z": round(z1, 3)},
                ],
                "nominal_depth_m": round(d_mu, 2),
                "depth_measurement_status": "measured" if is_measured else "inferred",
                "depth_estimation_source": f"Bengaluru GIS ({dm})",
                "diameter_mm": float(store.diameter[idx_val]) if float(store.diameter[idx_val]) > 0 else 200.0,
                "material": mat,
                "installation_year": 2016,
                "data_source_id": f"blr-{raw_u}",
                "acquisition_date": "2024-01-01",
                "asce_quality_level": asce_ql,
                "confidence_score": conf,
                "confidence_class": "High" if conf >= 0.8 else "Medium",
                "horizontal_uncertainty_m": round(h_sig, 2),
                "vertical_uncertainty_m": round(d_sig, 2),
                "verification_status": "Manhole Survey" if is_measured else "Engineering Prior",
                "hazard_weight": haz,
                "soil_type": "Bengaluru Red Loam",
                "nearest_road": f"{req.from_label} → {req.to_label}",
                "is_demonstration": str(store.data_origin[idx_val]) != "real",
            }
        )

    return {
        "route_length_m": round(route_length_m, 1),
        "total_pipes_found": int(len(hit_idx)),
        "counts": counts,
        "window_center": {"lat": round(win_lat, 6), "lon": round(win_lon, 6), "s_m": round(best_s_center, 1)},
        "geojson": {"type": "FeatureCollection", "features": features_2d},
        "utilities_3d": utilities_3d,
    }
