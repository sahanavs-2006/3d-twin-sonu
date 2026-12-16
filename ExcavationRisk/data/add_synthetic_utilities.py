"""
Adds SYNTHETIC gas and electrical layers to risk_assets_v2.csv  ->  risk_assets_v3.csv

These layers are DEMONSTRATION DATA. They are NOT surveyed, NOT from BESCOM / gas distributors,
and must never be presented as real network records.

Method (transparent, reproducible):
  1. Take real BWSSB water segments (a proxy for the road corridors utilities share), keeping those
     5-300 m long so a straight end-to-end chord is a fair approximation of the pipe.
  2. Randomly select a share of them (electric 25 %, gas 12 %) with a fixed seed.
  3. Offset each selected segment sideways by a fixed distance (electric 2.0 m one side, gas 2.5 m other side).
  4. Give each a cover depth drawn around a placeholder value, with a wide uncertainty.
All numbers in the PLACEHOLDERS block must be replaced with BESCOM / gas-distributor standards when available.

    python add_synthetic_utilities.py  [INPUT_DIR]  [OUTPUT_DIR]
"""
import sys, json
import numpy as np, pandas as pd

IN_DIR  = sys.argv[1] if len(sys.argv) > 1 else "/content/outputs"
OUT_DIR = sys.argv[2] if len(sys.argv) > 2 else IN_DIR
SEED = 7
rng = np.random.default_rng(SEED)
LAT0, LON0 = 12.97, 77.59
KX, KY = 111320.0 * np.cos(np.radians(LAT0)), 110574.0

# ------------------------------------------------------------------ PLACEHOLDERS (NOT real standards)
SPEC = {
    "electric": dict(share=0.25, offset_m=+2.0, cover_mu=0.90, cover_gen_sd=0.15, cover_sigma=0.25,
                     diameters=[100, 150], consequence=4, h_sigma=1.0),
    "gas":      dict(share=0.12, offset_m=-2.5, cover_mu=0.80, cover_gen_sd=0.12, cover_sigma=0.25,
                     diameters=[63, 90, 110, 160], consequence=5, h_sigma=1.0),
}
CLEAR, HALF_W, N_MC, REF_TRENCH = 0.30, 0.60, 500, 0.8     # same reference scenario as the water/sewer rows

def to_xy(lon, lat): return (lon - LON0) * KX, (lat - LAT0) * KY
def to_ll(x, y):     return x / KX + LON0, y / KY + LAT0

def p_conflict(mu, sd, hsd, trench=REF_TRENCH, chunk=20000):
    out = np.zeros(len(mu))
    for s in range(0, len(mu), chunk):
        sl = slice(s, s + chunk); n = len(mu[sl])
        d = np.clip(mu[sl][:, None] + sd[sl][:, None] * rng.standard_normal((n, N_MC)), 0, None)
        h = hsd[sl][:, None] * rng.standard_normal((n, N_MC))              # directly above (offset 0)
        out[sl] = ((np.abs(h) <= HALF_W + CLEAR) & (d <= trench + CLEAR)).mean(1)
    return out

R = pd.read_csv(f"{IN_DIR}/risk_assets_v2.csv")
R["data_origin"] = "derived_from_BWSSB_records"
water = R[(R.utility == "water") & R.length_m.between(5, 300)]
print(f"water corridor candidates: {len(water):,} of {int((R.utility=='water').sum()):,} water segments")

new = []
for util, sp in SPEC.items():
    pick = water.sample(frac=sp["share"], random_state=SEED + len(new)).copy()
    x0, y0 = to_xy(pick.lon0.values, pick.lat0.values); x1, y1 = to_xy(pick.lon1.values, pick.lat1.values)
    dx, dy = x1 - x0, y1 - y0; L = np.hypot(dx, dy); ok = L > 1.0
    pick, x0, y0, x1, y1, dx, dy, L = pick[ok], x0[ok], y0[ok], x1[ok], y1[ok], dx[ok], dy[ok], L[ok]
    nx, ny = -dy / L, dx / L                                                  # unit normal
    o = sp["offset_m"]
    X0, Y0, X1, Y1 = x0 + nx * o, y0 + ny * o, x1 + nx * o, y1 + ny * o
    lon0, lat0 = to_ll(X0, Y0); lon1, lat1 = to_ll(X1, Y1); lonm, latm = to_ll((X0 + X1) / 2, (Y0 + Y1) / 2)
    cover = np.clip(rng.normal(sp["cover_mu"], sp["cover_gen_sd"], len(pick)), 0.45, 1.6)
    n = len(pick)
    df = pd.DataFrame({
        "utility": util, "lat": latm, "lon": lonm, "diameter": rng.choice(sp["diameters"], n),
        "depth_mu": cover, "depth_sigma": sp["cover_sigma"], "h_sigma": sp["h_sigma"],
        "depth_method": "synthetic_demo", "src": f"synthetic_{util}", "length_m": L,
        "cover0": cover, "cover1": cover, "lon0": lon0, "lat0": lat0, "lon1": lon1, "lat1": lat1,
        "consequence": sp["consequence"], "trench_depth": REF_TRENCH, "offset": 0.0,
        "depth_basis": "cover_to_crown_m", "data_origin": "synthetic_demo"})
    df["p_conflict"] = p_conflict(df.depth_mu.values, df.depth_sigma.values, df.h_sigma.values)
    df["risk_score"] = df.p_conflict * df.consequence
    df["risk_class"] = pd.cut(df.risk_score, [-1, 0.25, 0.75, 1.5, 99], labels=[0, 1, 2, 3]).astype(int)
    new.append(df)

S = pd.concat(new, ignore_index=True)
V3 = pd.concat([R, S], ignore_index=True)
V3["id"] = np.arange(len(V3))                                  # unique ids (real rows keep their original id order)
V3.round(5).to_csv(f"{OUT_DIR}/risk_assets_v3.csv", index=False)
summary = {"total_rows": int(len(V3)), "by_utility": V3.utility.value_counts().to_dict(),
           "by_origin": V3.data_origin.value_counts().to_dict(),
           "synthetic_class_share_pct": (S.risk_class.value_counts(normalize=True).sort_index() * 100).round(1).to_dict(),
           "placeholders": SPEC, "seed": SEED,
           "warning": "gas and electric rows are SYNTHETIC demonstration data, not real network records"}
json.dump(summary, open(f"{OUT_DIR}/synthetic_summary.json", "w"), indent=2)
print(json.dumps(summary, indent=1))
