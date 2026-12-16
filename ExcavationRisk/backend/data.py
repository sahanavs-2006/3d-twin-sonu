import logging
import numpy as np
import pandas as pd
from typing import Dict, Any, List, Optional
from backend.geometry import (
    lonlat_to_xy,
    BBOX_LON_MIN,
    BBOX_LON_MAX,
    BBOX_LAT_MIN,
    BBOX_LAT_MAX
)

logger = logging.getLogger(__name__)

class AssetStore:
    def __init__(self):
        self.df: Optional[pd.DataFrame] = None
        self.rows_loaded: int = 0
        self.rows_rejected: int = 0
        self.in_memory_measurements: Dict[int, Dict[str, Any]] = {}

        # Precomputed numpy arrays for fast spatial and distance calculations
        self.ids = np.empty(0, dtype=np.int64)
        self.x0 = np.empty(0, dtype=np.float64)
        self.y0 = np.empty(0, dtype=np.float64)
        self.x1 = np.empty(0, dtype=np.float64)
        self.y1 = np.empty(0, dtype=np.float64)
        self.minx = np.empty(0, dtype=np.float64)
        self.maxx = np.empty(0, dtype=np.float64)
        self.miny = np.empty(0, dtype=np.float64)
        self.maxy = np.empty(0, dtype=np.float64)

        # Coordinate bounding boxes (lon/lat)
        self.bbox_lon_min = np.empty(0, dtype=np.float64)
        self.bbox_lon_max = np.empty(0, dtype=np.float64)
        self.bbox_lat_min = np.empty(0, dtype=np.float64)
        self.bbox_lat_max = np.empty(0, dtype=np.float64)

        self.depth_mu = np.empty(0, dtype=np.float64)
        self.depth_sigma = np.empty(0, dtype=np.float64)
        self.h_sigma = np.empty(0, dtype=np.float64)
        self.consequence = np.empty(0, dtype=np.float64)
        self.risk_class = np.empty(0, dtype=np.int32)
        self.p_conflict = np.empty(0, dtype=np.float64)
        self.risk_score = np.empty(0, dtype=np.float64)
        self.utility = np.empty(0, dtype=object)
        self.depth_method = np.empty(0, dtype=object)
        self.data_origin = np.empty(0, dtype=object)
        self.diameter = np.empty(0, dtype=np.float64)
        self.length_m = np.empty(0, dtype=np.float64)
        self.cover0 = np.empty(0, dtype=np.float64)
        self.cover1 = np.empty(0, dtype=np.float64)

        # Map id to index
        self.id_to_idx: Dict[int, int] = {}
        self.utility_counts: Dict[str, int] = {}
        self.origin_counts: Dict[str, int] = {}
        self.util_masks: Dict[str, np.ndarray] = {}

    def load_csv(self, csv_path: str):
        logger.info(f"Loading assets from {csv_path}...")
        df_raw = pd.read_csv(csv_path)
        initial_count = len(df_raw)

        # Reject at load time (log counts, exclude the row):
        # - null geometry (lat, lon, lon0, lat0, lon1, lat1)
        # - lon/lat outside 77.3-77.9 / 12.7-13.3
        # - depth_mu < 0
        # - depth_sigma <= 0 or h_sigma <= 0
        geom_null = df_raw[['lat', 'lon', 'lon0', 'lat0', 'lon1', 'lat1']].isnull().any(axis=1)
        coords_invalid = (
            (df_raw['lon0'] < BBOX_LON_MIN) | (df_raw['lon0'] > BBOX_LON_MAX) |
            (df_raw['lat0'] < BBOX_LAT_MIN) | (df_raw['lat0'] > BBOX_LAT_MAX) |
            (df_raw['lon1'] < BBOX_LON_MIN) | (df_raw['lon1'] > BBOX_LON_MAX) |
            (df_raw['lat1'] < BBOX_LAT_MIN) | (df_raw['lat1'] > BBOX_LAT_MAX) |
            (df_raw['lon'] < BBOX_LON_MIN) | (df_raw['lon'] > BBOX_LON_MAX) |
            (df_raw['lat'] < BBOX_LAT_MIN) | (df_raw['lat'] > BBOX_LAT_MAX)
        )
        depth_mu_invalid = df_raw['depth_mu'] < 0
        depth_sigma_invalid = df_raw['depth_sigma'] <= 0
        h_sigma_invalid = df_raw['h_sigma'] <= 0

        reject_mask = geom_null | coords_invalid | depth_mu_invalid | depth_sigma_invalid | h_sigma_invalid
        self.rows_rejected = int(reject_mask.sum())
        df_valid = df_raw[~reject_mask].copy().reset_index(drop=True)
        self.rows_loaded = len(df_valid)

        logger.info(f"Loaded {self.rows_loaded} rows, rejected {self.rows_rejected} rows (initial: {initial_count}).")

        # Convert every pipe coordinate to local metres:
        # x = (lon - 77.59) * 111320 * cos(radians(12.97)), y = (lat - 12.97) * 110574
        lon0 = df_valid['lon0'].values
        lat0 = df_valid['lat0'].values
        lon1 = df_valid['lon1'].values
        lat1 = df_valid['lat1'].values

        x0, y0 = lonlat_to_xy(lon0, lat0)
        x1, y1 = lonlat_to_xy(lon1, lat1)

        self.ids = df_valid['id'].values.astype(np.int64)
        self.x0 = x0
        self.y0 = y0
        self.x1 = x1
        self.y1 = y1
        self.minx = np.minimum(x0, x1)
        self.maxx = np.maximum(x0, x1)
        self.miny = np.minimum(y0, y1)
        self.maxy = np.maximum(y0, y1)

        self.bbox_lon_min = np.minimum(lon0, lon1)
        self.bbox_lon_max = np.maximum(lon0, lon1)
        self.bbox_lat_min = np.minimum(lat0, lat1)
        self.bbox_lat_max = np.maximum(lat0, lat1)

        self.depth_mu = df_valid['depth_mu'].values.astype(np.float64)
        self.depth_sigma = df_valid['depth_sigma'].values.astype(np.float64)
        self.h_sigma = df_valid['h_sigma'].values.astype(np.float64)
        self.consequence = df_valid['consequence'].values.astype(np.float64)
        self.risk_class = df_valid['risk_class'].values.astype(np.int32)
        self.p_conflict = df_valid['p_conflict'].values.astype(np.float64)
        self.risk_score = df_valid['risk_score'].values.astype(np.float64)
        self.utility = df_valid['utility'].values
        self.depth_method = df_valid['depth_method'].values
        if 'data_origin' in df_valid.columns:
            self.data_origin = df_valid['data_origin'].fillna('derived_from_BWSSB_records').values
        else:
            self.data_origin = np.full(self.rows_loaded, 'derived_from_BWSSB_records', dtype=object)
        self.diameter = df_valid['diameter'].values.astype(np.float64)
        self.length_m = df_valid['length_m'].values.astype(np.float64) if 'length_m' in df_valid.columns else np.zeros(self.rows_loaded, dtype=np.float64)
        self.cover0 = df_valid['cover0'].values.astype(np.float64) if 'cover0' in df_valid.columns else self.depth_mu.copy()
        self.cover1 = df_valid['cover1'].values.astype(np.float64) if 'cover1' in df_valid.columns else self.depth_mu.copy()

        self.lon0 = lon0
        self.lat0 = lat0
        self.lon1 = lon1
        self.lat1 = lat1

        self.id_to_idx = {int(asset_id): idx for idx, asset_id in enumerate(self.ids)}
        self.utility_counts = {str(k): int(v) for k, v in df_valid['utility'].value_counts().items()}
        self.util_masks = {u: (self.utility == u) for u in self.utility_counts}
        if 'data_origin' in df_valid.columns:
            self.origin_counts = {str(k): int(v) for k, v in df_valid['data_origin'].fillna('derived_from_BWSSB_records').value_counts().items()}
        else:
            self.origin_counts = {'derived_from_BWSSB_records': self.rows_loaded}
        self.df = df_valid

    def get_asset(self, asset_id: int):
        idx = self.id_to_idx.get(asset_id)
        if idx is None:
            return None
        return {
            "id": int(self.ids[idx]),
            "idx": idx,
            "utility": str(self.utility[idx]),
            "diameter": float(self.diameter[idx]),
            "depth_mu": float(self.depth_mu[idx]),
            "depth_sigma": float(self.depth_sigma[idx]),
            "h_sigma": float(self.h_sigma[idx]),
            "depth_method": str(self.depth_method[idx]),
            "data_origin": str(self.data_origin[idx]),
            "consequence": float(self.consequence[idx]),
            "risk_class": int(self.risk_class[idx]),
            "p_conflict": float(self.p_conflict[idx]),
            "risk_score": float(self.risk_score[idx]),
            "lon0": float(self.lon0[idx]),
            "lat0": float(self.lat0[idx]),
            "lon1": float(self.lon1[idx]),
            "lat1": float(self.lat1[idx]),
            "measured": asset_id in self.in_memory_measurements
        }

    def update_measurement(self, asset_id: int, measured_cover_m: float, sigma_m: float):
        idx = self.id_to_idx.get(asset_id)
        if idx is None:
            return None

        old_mu = float(self.depth_mu[idx])
        old_sd = float(self.depth_sigma[idx])
        old_method = str(self.depth_method[idx])

        # Normal-normal update:
        # post_var = 1/(1/old_sd^2 + 1/sigma_m^2)
        # post_mu = post_var*(old_mu/old_sd^2 + meas/sigma_m^2)
        inv_old_var = 1.0 / (old_sd ** 2)
        inv_meas_var = 1.0 / (sigma_m ** 2)
        post_var = 1.0 / (inv_old_var + inv_meas_var)
        post_mu = post_var * (old_mu * inv_old_var + measured_cover_m * inv_meas_var)
        post_sd = float(np.sqrt(post_var))

        # Store previous original values if not already recorded
        if asset_id not in self.in_memory_measurements:
            self.in_memory_measurements[asset_id] = {
                "original_mu": old_mu,
                "original_sigma": old_sd,
                "original_method": old_method
            }

        # Update in-memory arrays
        self.depth_mu[idx] = post_mu
        self.depth_sigma[idx] = post_sd
        self.depth_method[idx] = "field_measured"

        return {
            "id": asset_id,
            "old_depth_mu": old_mu,
            "old_depth_sigma": old_sd,
            "old_depth_method": old_method,
            "new_depth_mu": post_mu,
            "new_depth_sigma": post_sd,
            "new_depth_method": "field_measured",
            "measured_cover_m": measured_cover_m,
            "sigma_m": sigma_m,
            "message": "Measurement recorded in memory. Note: update is stored in memory only and will be lost on server restart."
        }

    def clear_measurements(self):
        count = len(self.in_memory_measurements)
        for asset_id, orig in self.in_memory_measurements.items():
            idx = self.id_to_idx.get(asset_id)
            if idx is not None:
                self.depth_mu[idx] = orig["original_mu"]
                self.depth_sigma[idx] = orig["original_sigma"]
                self.depth_method[idx] = orig["original_method"]
        self.in_memory_measurements.clear()
        return {"cleared": count, "message": "All in-memory measurements cleared."}

store = AssetStore()
