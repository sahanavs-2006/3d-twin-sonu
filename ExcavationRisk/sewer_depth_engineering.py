"""
Sewer / water depth from ENGINEERING (no ML)

  invert depth at a segment end  = BWSSB manhole 'Depth' at that end   (ASSUMPTION A1: Depth = ground -> pipe invert)
  invert depth along the segment = straight-line interpolation between its two end manholes
  cover to pipe crown (what the excavator hits first) = invert depth - inside diameter - wall thickness

Run after train_gis_pipeline.py is in the same folder (it re-uses its loaders). Needs numpy, pandas, scipy only.
    DATA_DIR=/content/keep OUT_DIR=/content/outputs python sewer_depth_engineering.py
"""
import os, sys, json, time
import numpy as np, pandas as pd
from scipy.spatial import cKDTree
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import train_gis_pipeline as p            # loaders only; its __main__ block does not run on import

OUT = p.OUT_DIR
rng = np.random.default_rng(42)

# ----------------------------------------------------------------- ASSUMPTIONS (edit with BWSSB specs when you have them)
MATCH_TOL_M      = 3.0    # segment end <-> manhole match distance. Chosen from data: >75 % of ends sit at 0.0 m
SIGMA_MANHOLE_M  = 0.15   # 1-sigma error of a surveyed manhole depth (ASSUMED, not in the data)
SIGMA_ONE_END_M  = 0.30   # extra sigma when only one end has a manhole (depth assumed constant along the pipe)
WALL_M           = 0.03   # pipe wall thickness (ASSUMED single value; replace by material/size table from BWSSB)
SIGMA_WALL_M     = 0.01
WATER_COVER_MU   = 1.20   # water pipes: no depth data at all -> code-based prior of cover to crown (ASSUMED)
WATER_COVER_SD   = 0.30
H_SIGMA = {0: 1.0, 1: 0.5}   # horizontal position sigma: Old (as-built) / New  (ASSUMED)
STD_TRENCH_DEPTH = 0.8    # reference screening scenario: 0.8 m trench directly above the asset (the app lets users set their own)
CLEARANCE, HALF_W, N_MC = 0.30, 0.60, 500

def log(*a): print(time.strftime("%H:%M:%S"), *a, flush=True)

# ----------------------------------------------------------------- 1. segments
def seg_table(V, src_diam_default):
    """One row per segment: first / last vertex, middle vertex, length."""
    V = V.reset_index(drop=True)
    V["dx"] = V.groupby("seg").x.diff(); V["dy"] = V.groupby("seg").y.diff()
    V["step"] = np.hypot(V.dx, V.dy).fillna(0.0)
    g = V.groupby("seg", sort=True)
    first, last = g.head(1).set_index("seg"), g.tail(1).set_index("seg")
    V["k"] = g.cumcount(); V["n"] = g.x.transform("size")
    mid = V[V.k == V.n // 2].drop_duplicates("seg").set_index("seg")[["x", "y"]]
    T = pd.DataFrame({"x0": first.x, "y0": first.y, "x1": last.x, "y1": last.y,
                      "xm": mid.x, "ym": mid.y, "length_m": g.step.sum(),
                      "diameter_mm": first.diameter, "material": first.material, "src": first.src})
    d = T.diameter_mm.where(T.diameter_mm > 0)
    T["diameter_mm"] = d.fillna(T.src.map(src_diam_default))
    return T.reset_index()

def derive_sewer_depth(S, mh):
    tree = cKDTree(mh[["x", "y"]].values); dep = mh.depth.values
    d0, i0 = tree.query(S[["x0", "y0"]].values); d1, i1 = tree.query(S[["x1", "y1"]].values)
    ok0, ok1 = d0 <= MATCH_TOL_M, d1 <= MATCH_TOL_M
    S["inv_start"] = np.where(ok0, dep[i0], np.nan); S["inv_end"] = np.where(ok1, dep[i1], np.nan)
    both, one = ok0 & ok1, ok0 ^ ok1
    inv_mid = np.where(both, (S.inv_start + S.inv_end) / 2, np.where(ok0, S.inv_start, np.where(ok1, S.inv_end, np.nan)))
    # interpolation uncertainty: a quarter of the end-to-end depth difference (linear model on a curved ground surface)
    interp = np.abs(S.inv_start - S.inv_end) / 4
    sig = np.where(both, np.sqrt(SIGMA_MANHOLE_M ** 2 / 2 + np.nan_to_num(interp) ** 2),
                   np.where(one, np.sqrt(SIGMA_MANHOLE_M ** 2 + SIGMA_ONE_END_M ** 2), np.nan))
    S["depth_method"] = np.where(both, "interpolated_2_manholes", np.where(one, "one_manhole", "no_manhole"))
    S["invert_mid_m"] = inv_mid
    D = S.diameter_mm / 1000.0
    S["cover_start_m"] = S.inv_start - D - WALL_M
    S["cover_end_m"] = S.inv_end - D - WALL_M
    S["cover_mid_m"] = inv_mid - D - WALL_M
    S["cover_min_m"] = np.fmin(S.cover_start_m, S.cover_end_m)          # shallowest point = what the excavator meets first
    S["cover_min_m"] = np.where(one | both, np.where(both, S.cover_min_m, S.cover_mid_m), np.nan)
    S["cover_sigma_m"] = np.sqrt(sig ** 2 + SIGMA_WALL_M ** 2)
    S["flag_cover_negative"] = (S.cover_min_m < 0)                      # depth < diameter: Depth is not an invert, or a data error
    S["nearest_mh_idx"] = np.where(ok0, i0, np.where(ok1, i1, -1))
    return S

# ----------------------------------------------------------------- 2. screening risk
def consequence(dia_mm, water):
    c = np.select([dia_mm > 600, dia_mm > 300, dia_mm > 150], [5, 4, 3], 2)
    return np.where(water, np.minimum(c + 1, 5), c)

def p_conflict(depth_mu, depth_sd, h_sd, trench_depth=STD_TRENCH_DEPTH, offset=0.0, chunk=20000):
    out = np.zeros(len(depth_mu))
    for s in range(0, len(out), chunk):
        sl = slice(s, s + chunk); n = len(depth_mu[sl])
        d = depth_mu[sl][:, None] + depth_sd[sl][:, None] * rng.standard_normal((n, N_MC))
        h = offset + h_sd[sl][:, None] * rng.standard_normal((n, N_MC))
        out[sl] = ((np.abs(h) <= HALF_W + CLEARANCE) & (d <= trench_depth + CLEARANCE)).mean(1)
    return out

def to_lonlat(x, y):
    return x / (111320.0 * np.cos(np.radians(p.LAT0))) + p.LON0, y / 110574.0 + p.LAT0

# ----------------------------------------------------------------- main
if __name__ == "__main__":
    mh = p.load_manholes()
    log("loading sewer segments ...")
    a = p.load_kml_lines(f"{p.CORE}/BWSSB_Sewerage_Lines_Up_To_150mm_Diameter.kml"); a["src"] = "sewer_le150"
    b = p.load_kml_lines(f"{p.CORE}/BWSSB_Sewerage_Lines_150mm_to_300mm_Diameter.kml"); b["src"] = "sewer_150_300"; b["seg"] += a.seg.max() + 1
    t = p.load_kml_lines(f"{p.CORE}/BWSSB_Sewerage_Lines_Detailed_Trunk_Lines_Above_300mm.kml"); t["src"] = "sewer_trunk"; t["seg"] += b.seg.max() + 1
    S = seg_table(pd.concat([a, b, t], ignore_index=True), {"sewer_le150": 150, "sewer_150_300": 225, "sewer_trunk": 450})
    S = derive_sewer_depth(S, mh)
    S["lon"], S["lat"] = to_lonlat(S.xm.values, S.ym.values)
    S.drop(columns=["seg"]).to_csv(OUT + "/sewer_segments_depth.csv", index=False, float_format="%.4f")

    # ---- sanity statistics (these tell you whether assumption A1 is plausible)
    usable = S[S.depth_method != "no_manhole"]
    st = {"segments": int(len(S)),
          "method_share_pct": (S.depth_method.value_counts(normalize=True) * 100).round(1).to_dict(),
          "invert_depth_m_quantiles": usable.invert_mid_m.quantile([.05, .25, .5, .75, .95]).round(2).to_dict(),
          "cover_min_m_quantiles": usable.cover_min_m.quantile([.05, .25, .5, .75, .95]).round(2).to_dict(),
          "cover_negative_share_pct": float(usable.flag_cover_negative.mean() * 100),
          "cover_negative_share_by_source_pct": (usable.groupby("src").flag_cover_negative.mean() * 100).round(1).to_dict(),
          "cover_negative_by_diameter_pct": {str(k): float(v) for k, v in (usable.groupby(pd.cut(usable.diameter_mm, [0, 150, 225, 300, 600, 3000]), observed=True).flag_cover_negative.mean() * 100).round(1).items()}}
    log("SEWER DEPTH:", json.dumps(st, indent=1, default=str))

    # ---- screening risk table (sewer by engineering, water by prior)
    ok = S[(S.depth_method != "no_manhole") & (~S.flag_cover_negative)].copy()
    ok["status_new"] = mh.status_new.values[ok.nearest_mh_idx.values]
    R1 = pd.DataFrame({"utility": np.where(ok.src == "sewer_trunk", "sewer_trunk", "sewer"), "lat": ok.lat.values, "lon": ok.lon.values,
                       "diameter": ok.diameter_mm.values, "depth_mu": ok.cover_min_m.values, "depth_sigma": ok.cover_sigma_m.values,
                       "h_sigma": ok.status_new.map(H_SIGMA).values, "depth_method": ok.depth_method.values, "src": ok.src.values})
    log("loading water lines (prior only) ...")
    w1 = p.load_kml_lines(f"{p.CORE}/BWSSB_Water_Supply_Lines_Up_To_300mm_Diameter.kml"); w1["src"] = "water_le300"
    w2 = p.load_kml_lines(f"{p.CORE}/BWSSB_Water_Supply_Lines_Above_300mm_Diameter.kml"); w2["src"] = "water_gt300"; w2["seg"] += w1.seg.max() + 1
    W = seg_table(pd.concat([w1, w2], ignore_index=True), {"water_le300": 150, "water_gt300": 450})
    W["diameter_mm"] = np.where(W.src == "water_gt300", 450, 150)     # water layers carry NO diameter: only the <=300 / >300 split is known
    tm = cKDTree(mh[["x", "y"]].values); _, jw = tm.query(W[["xm", "ym"]].values)
    wlon, wlat = to_lonlat(W.xm.values, W.ym.values)
    R2 = pd.DataFrame({"utility": "water", "lat": wlat, "lon": wlon, "diameter": W.diameter_mm.values,
                       "depth_mu": WATER_COVER_MU, "depth_sigma": WATER_COVER_SD,
                       "h_sigma": pd.Series(mh.status_new.values[jw]).map(H_SIGMA).values, "depth_method": "prior_assumed", "src": W.src.values})
    R = pd.concat([R1, R2], ignore_index=True)
    R["consequence"] = consequence(R.diameter.values, (R.utility == "water").values)
    R["trench_depth"] = STD_TRENCH_DEPTH; R["offset"] = 0.0
    R["p_conflict"] = p_conflict(R.depth_mu.values, R.depth_sigma.values, R.h_sigma.values)
    R["risk_score"] = R.p_conflict * R.consequence
    R["risk_class"] = pd.cut(R.risk_score, [-1, 0.25, 0.75, 1.5, 99], labels=[0, 1, 2, 3]).astype(int)
    R["depth_basis"] = "cover_to_crown_m"
    R.insert(0, "id", np.arange(len(R)))
    R.round(5).to_csv(OUT + "/risk_assets_v2.csv", index=False)
    st["risk_v2"] = {"rows": int(len(R)), "by_utility": R.utility.value_counts().to_dict(),
                     "class_share_pct": (R.risk_class.value_counts(normalize=True).sort_index() * 100).round(1).to_dict(),
                     "segments_without_depth_excluded": int((S.depth_method == "no_manhole").sum()),
                     "segments_with_negative_cover_excluded": int(S.flag_cover_negative.sum())}
    st["assumptions"] = dict(MATCH_TOL_M=MATCH_TOL_M, SIGMA_MANHOLE_M=SIGMA_MANHOLE_M, SIGMA_ONE_END_M=SIGMA_ONE_END_M, WALL_M=WALL_M,
                             WATER_COVER_MU=WATER_COVER_MU, WATER_COVER_SD=WATER_COVER_SD, H_SIGMA=H_SIGMA, STD_TRENCH_DEPTH=STD_TRENCH_DEPTH,
                             CLEARANCE=CLEARANCE, HALF_W=HALF_W)
    json.dump(st, open(OUT + "/sewer_depth_summary.json", "w"), indent=2, default=str)
    log("DONE ->", OUT, json.dumps(st["risk_v2"], default=str))
