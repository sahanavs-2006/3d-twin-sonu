import numpy as np

# Coordinates conversion constants for Bengaluru:
# x = (lon - 77.59) * 111320 * cos(radians(12.97))
# y = (lat - 12.97) * 110574
ORIGIN_LON = 77.59
ORIGIN_LAT = 12.97
LAT_RAD = np.radians(12.97)
METERS_PER_DEG_LON = 111320.0 * np.cos(LAT_RAD)
METERS_PER_DEG_LAT = 110574.0

# Bounding box for Bengaluru: lon 77.3 to 77.9, lat 12.7 to 13.3
BBOX_LON_MIN = 77.3
BBOX_LON_MAX = 77.9
BBOX_LAT_MIN = 12.7
BBOX_LAT_MAX = 13.3

def lonlat_to_xy(lon, lat):
    """
    Convert lon, lat (scalar or numpy array) to local metres (x, y).
    """
    x = (lon - ORIGIN_LON) * METERS_PER_DEG_LON
    y = (lat - ORIGIN_LAT) * METERS_PER_DEG_LAT
    return x, y

def xy_to_lonlat(x, y):
    """
    Convert local metres (x, y) back to lon, lat.
    """
    lon = (x / METERS_PER_DEG_LON) + ORIGIN_LON
    lat = (y / METERS_PER_DEG_LAT) + ORIGIN_LAT
    return lon, lat

def segments_intersect(p1, p2, p3, p4):
    """
    Check if 2D segment (p1->p2) intersects segment (p3->p4).
    p1, p2, p3, p4 are shapes (N, 2) or broadcastable.
    Returns boolean array of shape (N,).
    Uses 2D cross product orientation test.
    """
    # Vector arithmetic:
    # d1 = cross(p2 - p1, p3 - p1)
    # d2 = cross(p2 - p1, p4 - p1)
    # d3 = cross(p4 - p3, p1 - p3)
    # d4 = cross(p4 - p3, p2 - p3)
    def ccw(A, B, C):
        return (C[..., 1] - A[..., 1]) * (B[..., 0] - A[..., 0]) > (B[..., 1] - A[..., 1]) * (C[..., 0] - A[..., 0])

    # Faster cross product orientation:
    v12 = p2 - p1
    v34 = p4 - p3

    cp1 = v12[..., 0] * (p3[..., 1] - p1[..., 1]) - v12[..., 1] * (p3[..., 0] - p1[..., 0])
    cp2 = v12[..., 0] * (p4[..., 1] - p1[..., 1]) - v12[..., 1] * (p4[..., 0] - p1[..., 0])
    cp3 = v34[..., 0] * (p1[..., 1] - p3[..., 1]) - v34[..., 1] * (p1[..., 0] - p3[..., 0])
    cp4 = v34[..., 0] * (p2[..., 1] - p3[..., 1]) - v34[..., 1] * (p2[..., 0] - p3[..., 0])

    # Segments straddle each other if products are negative (or zero within epsilon)
    # Standard strictly or non-strictly straddling:
    straddle1 = ((cp1 > 0) != (cp2 > 0)) | (cp1 == 0) | (cp2 == 0)
    straddle2 = ((cp3 > 0) != (cp4 > 0)) | (cp3 == 0) | (cp4 == 0)

    # Also check bounding box overlap
    bbox_overlap = (
        (np.maximum(p1[..., 0], p2[..., 0]) >= np.minimum(p3[..., 0], p4[..., 0])) &
        (np.maximum(p3[..., 0], p4[..., 0]) >= np.minimum(p1[..., 0], p2[..., 0])) &
        (np.maximum(p1[..., 1], p2[..., 1]) >= np.minimum(p3[..., 1], p4[..., 1])) &
        (np.maximum(p3[..., 1], p4[..., 1]) >= np.minimum(p1[..., 1], p2[..., 1]))
    )

    return straddle1 & straddle2 & bbox_overlap

def point_to_segment_distance_sq(px, py, x0, y0, x1, y1):
    """
    Squared Euclidean distance from point (px, py) to segment (x0, y0)-(x1, y1).
    Can broadcast arrays.
    """
    dx = x1 - x0
    dy = y1 - y0
    len_sq = dx * dx + dy * dy

    # For zero-length segments (x0==x1, y0==y1), distance is to (x0, y0)
    # Project point onto line: t = dot(p - p0, p1 - p0) / len_sq
    # Avoid division by zero
    safe_len_sq = np.where(len_sq > 0, len_sq, 1.0)
    t = ((px - x0) * dx + (py - y0) * dy) / safe_len_sq
    t_clamped = np.clip(t, 0.0, 1.0)
    t_effective = np.where(len_sq > 0, t_clamped, 0.0)

    proj_x = x0 + t_effective * dx
    proj_y = y0 + t_effective * dy

    d_x = px - proj_x
    d_y = py - proj_y
    return d_x * d_x + d_y * d_y

def segment_to_segment_distance(ax0, ay0, ax1, ay1, bx0, by0, bx1, by1):
    """
    Vectorized distance between segment A (ax0, ay0)-(ax1, ay1) and segment B (bx0, by0)-(bx1, by1).
    If they intersect, distance is 0.
    Otherwise min of:
    - distance from A0 to B
    - distance from A1 to B
    - distance from B0 to A
    - distance from B1 to A
    ax0, ay0, ... have shape (N,)
    bx0, by0, ... can have shape (1,) or (M,)
    """
    p1 = np.stack([ax0, ay0], axis=-1)
    p2 = np.stack([ax1, ay1], axis=-1)
    p3 = np.stack([bx0, by0], axis=-1)
    p4 = np.stack([bx1, by1], axis=-1)

    intersect = segments_intersect(p1, p2, p3, p4)

    # 4 point-to-segment distances squared
    d1_sq = point_to_segment_distance_sq(ax0, ay0, bx0, by0, bx1, by1)
    d2_sq = point_to_segment_distance_sq(ax1, ay1, bx0, by0, bx1, by1)
    d3_sq = point_to_segment_distance_sq(bx0, by0, ax0, ay0, ax1, ay1)
    d4_sq = point_to_segment_distance_sq(bx1, by1, ax0, ay0, ax1, ay1)

    min_sq = np.minimum(np.minimum(d1_sq, d2_sq), np.minimum(d3_sq, d4_sq))
    dist = np.sqrt(min_sq)

    return np.where(intersect, 0.0, dist)

def pipe_to_route_distance(pipe_x0, pipe_y0, pipe_x1, pipe_y1, route_x, route_y):
    """
    Calculate minimum distance between N pipe segments and an M-point route polyline (M-1 segments).
    pipe_x0, ...: arrays of shape (N,)
    route_x, route_y: arrays of shape (M,)
    Returns array of shape (N,) with minimum distance to route polyline.
    """
    M = len(route_x)
    N = len(pipe_x0)
    if N == 0:
        return np.empty(0, dtype=np.float64)

    min_distances = np.full(N, np.inf, dtype=np.float64)

    # Route segments:
    # Handle single point or zero-length route segments
    if M == 1:
        rx0, ry0 = route_x[0], route_y[0]
        d_sq = point_to_segment_distance_sq(rx0, ry0, pipe_x0, pipe_y0, pipe_x1, pipe_y1)
        return np.sqrt(d_sq)

    for i in range(M - 1):
        rx0, ry0 = route_x[i], route_y[i]
        rx1, ry1 = route_x[i + 1], route_y[i + 1]

        # Handle zero-length route segment
        if rx0 == rx1 and ry0 == ry1:
            d_sq = point_to_segment_distance_sq(rx0, ry0, pipe_x0, pipe_y0, pipe_x1, pipe_y1)
            dist_seg = np.sqrt(d_sq)
        else:
            dist_seg = segment_to_segment_distance(
                pipe_x0, pipe_y0, pipe_x1, pipe_y1,
                rx0, ry0, rx1, ry1
            )

        min_distances = np.minimum(min_distances, dist_seg)

    return min_distances
