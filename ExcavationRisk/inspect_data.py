import pandas as pd
import numpy as np
import os
import sys

csv_path = r"C:\Users\Swati R Vathar\.gemini\antigravity\scratch\ExcavationRisk\data\risk_assets_v3.csv"
out_path = r"C:\Users\Swati R Vathar\.gemini\antigravity\scratch\ExcavationRisk\docs\data_inspection.txt"

print(f"Loading {csv_path}...")
df = pd.read_csv(csv_path)

output_lines = []
output_lines.append(f"DATA INSPECTION REPORT FOR {os.path.basename(csv_path)}")
output_lines.append("=" * 60)
output_lines.append(f"Row count: {len(df)}")
output_lines.append(f"Expected row count: 251932")
output_lines.append(f"Match expected: {len(df) == 251932}\n")

if "utility" in df.columns:
    output_lines.append("Counts per utility:")
    for util, cnt in df["utility"].value_counts(dropna=False).items():
        output_lines.append(f"  - {util}: {cnt}")
    output_lines.append("")

if "data_origin" in df.columns:
    output_lines.append("Counts per data_origin:")
    for orig, cnt in df["data_origin"].value_counts(dropna=False).items():
        output_lines.append(f"  - {orig}: {cnt}")
    output_lines.append("")

if "utility" in df.columns and "consequence" in df.columns:
    output_lines.append("Consequence values per utility:")
    for util, grp in df.groupby("utility", dropna=False):
        vals = sorted(grp["consequence"].dropna().unique().tolist())
        output_lines.append(f"  - {util}: {vals}")
    output_lines.append("")

output_lines.append("Actual columns and dtypes:")
for col, dtype in zip(df.columns, df.dtypes):
    output_lines.append(f"  - {col}: {dtype}")

output_lines.append("\nNull counts per column:")
for col, null_cnt in df.isnull().sum().items():
    output_lines.append(f"  - {col}: {null_cnt}")

required_cols = [
    "id", "utility", "lat", "lon", "lon0", "lat0", "lon1", "lat1", "length_m",
    "diameter", "depth_mu", "depth_sigma", "h_sigma", "depth_method", "src",
    "consequence", "risk_class", "p_conflict", "risk_score"
]
missing_req = [c for c in required_cols if c not in df.columns]
output_lines.append(f"\nMissing required columns: {missing_req if missing_req else 'None (all required columns exist)'}")

stats_cols = ["depth_mu", "depth_sigma", "h_sigma", "length_m"]
output_lines.append("\nMin/Max and summary of key columns:")
for c in stats_cols:
    if c in df.columns:
        output_lines.append(f"  {c}: min={df[c].min()}, max={df[c].max()}, mean={df[c].mean():.4f}, median={df[c].median():.4f}")

# Check rejection criteria:
# Reject at load time:
# - null geometry (lat, lon, lon0, lat0, lon1, lat1)
# - lon/lat outside 77.3-77.9 / 12.7-13.3
# - depth_mu < 0
# - depth_sigma <= 0 or h_sigma <= 0
output_lines.append("\nRejection Criteria Analysis:")
geom_null = df[['lat', 'lon', 'lon0', 'lat0', 'lon1', 'lat1']].isnull().any(axis=1)
output_lines.append(f"  Null geometry rows: {geom_null.sum()}")

# Coordinates bounds
coord_out = (
    (df['lon0'] < 77.3) | (df['lon0'] > 77.9) |
    (df['lat0'] < 12.7) | (df['lat0'] > 13.3) |
    (df['lon1'] < 77.3) | (df['lon1'] > 77.9) |
    (df['lat1'] < 12.7) | (df['lat1'] > 13.3) |
    (df['lon'] < 77.3) | (df['lon'] > 77.9) |
    (df['lat'] < 12.7) | (df['lat'] > 13.3)
)
output_lines.append(f"  Coords outside 77.3-77.9 / 12.7-13.3: {coord_out.sum()}")

depth_mu_invalid = df['depth_mu'] < 0
output_lines.append(f"  depth_mu < 0: {depth_mu_invalid.sum()}")

depth_sigma_invalid = df['depth_sigma'] <= 0
output_lines.append(f"  depth_sigma <= 0: {depth_sigma_invalid.sum()}")

h_sigma_invalid = df['h_sigma'] <= 0
output_lines.append(f"  h_sigma <= 0: {h_sigma_invalid.sum()}")

total_rejected = (geom_null | coord_out | depth_mu_invalid | depth_sigma_invalid | h_sigma_invalid).sum()
output_lines.append(f"  Total rows rejected at load time: {total_rejected}")
output_lines.append(f"  Total valid rows retained: {len(df) - total_rejected}")

zero_len = (df['lon0'] == df['lon1']) & (df['lat0'] == df['lat1'])
output_lines.append(f"  Zero-length segments (treated as points): {zero_len.sum()}")

output_text = "\n".join(output_lines)
print(output_text)

os.makedirs(os.path.dirname(out_path), exist_ok=True)
with open(out_path, "w", encoding="utf-8") as f:
    f.write(output_text + "\n")

print(f"\nSaved inspection report to {out_path}")
