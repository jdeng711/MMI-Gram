"""
Finite-Fault Rupture Distance (Rrup) Calculator.

Computes the closest three-dimensional distance from an observation site to the
earthquake rupture surface (Rrup) using USGS ShakeMap finite-fault rupture geometry (rupture.json).

Seismological & Methodological Foundations:
1. Definition: Rrup is the minimum 3D Euclidean distance from the observation site
   (typically at Earth's surface, depth = 0.0 km) to any point on the fault rupture surface
   or fault trace (NGA-West2 GMPE standard; Abrahamson et al., 2014; Boore et al., 2014).
2. Geometry:
   - Polygon / MultiPolygon fault ribbons are triangulated into 3D ENU planar triangles.
   - LineString / MultiLineString fault traces (>= 2 vertices) are evaluated via exact 3D
     point-to-segment distance (never dropped on 2 vertices and never filled into a triangle).
   - Degenerate / zero-area triangles safely fall back to exact edge/vertex distance.
3. Scientific Guardrails:
   - NEVER substitute epicentral distance (Repi) for Rrup while calling it Rrup.
   - If finite-fault geometry is unavailable, preserve rrup_km: None and report repi_km separately.
   - NEVER substitute the event epicenter for a missing observation site.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Tuple

EARTH_RADIUS_KM = 6371.0088  # Mean Earth radius (IUGG standard)

Point3D = Tuple[float, float, float]
Triangle3D = Tuple[Point3D, Point3D, Point3D]
Segment3D = Tuple[Point3D, Point3D]


def geodetic_to_enu_point(
    lon: float, lat: float, depth_km: float, lon0: float, lat0: float
) -> Point3D:
    """
    Project geodetic coordinates (lon, lat in degrees, depth in km positive down)
    into a local Cartesian East-North-Up (ENU) frame (in km) centered at (lon0, lat0).
    Up is negative depth (Earth interior is -Z).
    """
    lat0_rad = math.radians(lat0)
    dlon_rad = math.radians(lon - lon0)
    dlat_rad = math.radians(lat - lat0)

    east = EARTH_RADIUS_KM * math.cos(lat0_rad) * dlon_rad
    north = EARTH_RADIUS_KM * dlat_rad
    up = -depth_km
    return (east, north, up)


def _dist3d(p: Point3D, q: Point3D) -> float:
    return math.sqrt((p[0] - q[0]) ** 2 + (p[1] - q[1]) ** 2 + (p[2] - q[2]) ** 2)


def point_segment_distance_3d(p: Point3D, a: Point3D, b: Point3D) -> float:
    """Compute exact minimum 3D Euclidean distance from point p to line segment [a, b]."""
    ab = (b[0] - a[0], b[1] - a[1], b[2] - a[2])
    ap = (p[0] - a[0], p[1] - a[1], p[2] - a[2])
    ab_len_sq = ab[0] * ab[0] + ab[1] * ab[1] + ab[2] * ab[2]
    if ab_len_sq <= 1e-18:
        return _dist3d(p, a)
    t = (ap[0] * ab[0] + ap[1] * ab[1] + ap[2] * ab[2]) / ab_len_sq
    t = max(0.0, min(1.0, t))
    closest = (a[0] + t * ab[0], a[1] + t * ab[1], a[2] + t * ab[2])
    return _dist3d(p, closest)


def point_triangle_distance_3d(
    p: Point3D,
    a: Point3D,
    b: Point3D,
    c: Point3D,
) -> float:
    """
    Compute the minimum Euclidean distance from a 3D point p to a 3D triangle (a, b, c).
    Uses Ericson (2005) Section 5.1.5 with explicit protection for degenerate or collinear triangles.
    """
    ab = (b[0] - a[0], b[1] - a[1], b[2] - a[2])
    ac = (c[0] - a[0], c[1] - a[1], c[2] - a[2])

    # Check for degenerate / collinear / repeated-vertex triangles
    cross_x = ab[1] * ac[2] - ab[2] * ac[1]
    cross_y = ab[2] * ac[0] - ab[0] * ac[2]
    cross_z = ab[0] * ac[1] - ab[1] * ac[0]
    area_sq_4 = cross_x * cross_x + cross_y * cross_y + cross_z * cross_z
    if area_sq_4 <= 1e-18:
        return min(
            point_segment_distance_3d(p, a, b),
            point_segment_distance_3d(p, b, c),
            point_segment_distance_3d(p, c, a),
        )

    ap = (p[0] - a[0], p[1] - a[1], p[2] - a[2])

    d1 = ab[0] * ap[0] + ab[1] * ap[1] + ab[2] * ap[2]
    d2 = ac[0] * ap[0] + ac[1] * ap[1] + ac[2] * ap[2]
    if d1 <= 0.0 and d2 <= 0.0:
        return _dist3d(p, a)

    bp = (p[0] - b[0], p[1] - b[1], p[2] - b[2])
    d3 = ab[0] * bp[0] + ab[1] * bp[1] + ab[2] * bp[2]
    d4 = ac[0] * bp[0] + ac[1] * bp[1] + ac[2] * bp[2]
    if d3 >= 0.0 and d4 <= d3:
        return _dist3d(p, b)

    vc = d1 * d4 - d3 * d2
    if vc <= 0.0 and d1 >= 0.0 and d3 <= 0.0:
        edge_denom = d1 - d3
        if abs(edge_denom) <= 1e-18:
            return point_segment_distance_3d(p, a, b)
        v = d1 / edge_denom
        closest = (a[0] + v * ab[0], a[1] + v * ab[1], a[2] + v * ab[2])
        return _dist3d(p, closest)

    cp = (p[0] - c[0], p[1] - c[1], p[2] - c[2])
    d5 = ab[0] * cp[0] + ab[1] * cp[1] + ab[2] * cp[2]
    d6 = ac[0] * cp[0] + ac[1] * cp[1] + ac[2] * cp[2]
    if d6 >= 0.0 and d5 <= d6:
        return _dist3d(p, c)

    vb = d5 * d2 - d1 * d6
    if vb <= 0.0 and d2 >= 0.0 and d6 <= 0.0:
        edge_denom = d2 - d6
        if abs(edge_denom) <= 1e-18:
            return point_segment_distance_3d(p, a, c)
        w = d2 / edge_denom
        closest = (a[0] + w * ac[0], a[1] + w * ac[1], a[2] + w * ac[2])
        return _dist3d(p, closest)

    va = d3 * d6 - d5 * d4
    if va <= 0.0 and (d4 - d3) >= 0.0 and (d5 - d6) >= 0.0:
        edge_denom = (d4 - d3) + (d5 - d6)
        if abs(edge_denom) <= 1e-18:
            return point_segment_distance_3d(p, b, c)
        w = (d4 - d3) / edge_denom
        closest = (b[0] + w * (c[0] - b[0]), b[1] + w * (c[1] - b[1]), b[2] + w * (c[2] - b[2]))
        return _dist3d(p, closest)

    total = va + vb + vc
    if abs(total) <= 1e-18:
        return min(
            point_segment_distance_3d(p, a, b),
            point_segment_distance_3d(p, b, c),
            point_segment_distance_3d(p, c, a),
        )

    denom = 1.0 / total
    v = vb * denom
    w = vc * denom
    closest = (
        a[0] + ab[0] * v + ac[0] * w,
        a[1] + ab[1] * v + ac[1] * w,
        a[2] + ab[2] * v + ac[2] * w,
    )
    return _dist3d(p, closest)


def extract_rupture_geometry(
    rupture_geojson: Dict[str, Any],
) -> Tuple[List[Triangle3D], List[Segment3D], float, float]:
    """
    Parse a ShakeMap rupture.json GeoJSON FeatureCollection into:
      - ``triangles_enu``: 3D ENU triangles from Polygon / MultiPolygon fault surfaces
      - ``segments_enu``: 3D ENU line segments from LineString / MultiLineString traces
      - ``lon0, lat0``: local ENU projection origin
    """
    polygon_rings: List[List[List[float]]] = []
    line_chains: List[List[List[float]]] = []

    for feat in rupture_geojson.get("features", []):
        geom = feat.get("geometry") or {}
        gtype = geom.get("type")
        coords = geom.get("coordinates") or []

        if gtype == "MultiPolygon":
            for poly in coords:
                for ring in poly:
                    if ring:
                        polygon_rings.append(ring)
        elif gtype == "Polygon":
            for ring in coords:
                if ring:
                    polygon_rings.append(ring)
        elif gtype == "LineString":
            if len(coords) >= 2:
                line_chains.append(coords)
        elif gtype == "MultiLineString":
            for chain in coords:
                if len(chain) >= 2:
                    line_chains.append(chain)

    all_geoms = polygon_rings + line_chains
    if not all_geoms:
        return ([], [], 0.0, 0.0)

    meta = rupture_geojson.get("metadata") or {}
    if "lon" in meta and "lat" in meta:
        lon0 = float(meta["lon"])
        lat0 = float(meta["lat"])
    else:
        all_lons = [float(pt[0]) for g in all_geoms for pt in g if len(pt) >= 2]
        all_lats = [float(pt[1]) for g in all_geoms for pt in g if len(pt) >= 2]
        if not all_lons or not all_lats:
            return ([], [], 0.0, 0.0)
        lon0 = sum(all_lons) / len(all_lons)
        lat0 = sum(all_lats) / len(all_lats)

    triangles_enu: List[Triangle3D] = []
    segments_enu: List[Segment3D] = []

    for ring in polygon_rings:
        pts = list(ring)
        if len(pts) < 3:
            continue
        if len(pts) > 3 and abs(pts[0][0] - pts[-1][0]) < 1e-9 and abs(pts[0][1] - pts[-1][1]) < 1e-9:
            pts = pts[:-1]

        n_total = len(pts)
        if n_total >= 4 and n_total % 2 == 0:
            n = n_total // 2
            top_edge = pts[:n]
            bottom_edge = list(reversed(pts[n:]))
            for i in range(n - 1):
                p0_g, p1_g, p2_g, p3_g = top_edge[i], top_edge[i + 1], bottom_edge[i + 1], bottom_edge[i]
                p0 = geodetic_to_enu_point(p0_g[0], p0_g[1], p0_g[2] if len(p0_g) > 2 else 0.0, lon0, lat0)
                p1 = geodetic_to_enu_point(p1_g[0], p1_g[1], p1_g[2] if len(p1_g) > 2 else 0.0, lon0, lat0)
                p2 = geodetic_to_enu_point(p2_g[0], p2_g[1], p2_g[2] if len(p2_g) > 2 else 0.0, lon0, lat0)
                p3 = geodetic_to_enu_point(p3_g[0], p3_g[1], p3_g[2] if len(p3_g) > 2 else 0.0, lon0, lat0)
                triangles_enu.append((p0, p1, p2))
                triangles_enu.append((p0, p2, p3))
        else:
            pts_enu = [
                geodetic_to_enu_point(pt[0], pt[1], pt[2] if len(pt) > 2 else 0.0, lon0, lat0)
                for pt in pts
            ]
            for i in range(1, len(pts_enu) - 1):
                triangles_enu.append((pts_enu[0], pts_enu[i], pts_enu[i + 1]))

    for chain in line_chains:
        pts_enu = [
            geodetic_to_enu_point(pt[0], pt[1], pt[2] if len(pt) > 2 else 0.0, lon0, lat0)
            for pt in chain
            if len(pt) >= 2
        ]
        for i in range(len(pts_enu) - 1):
            segments_enu.append((pts_enu[i], pts_enu[i + 1]))

    return (triangles_enu, segments_enu, lon0, lat0)


def extract_rupture_mesh_triangles(
    rupture_geojson: Dict[str, Any],
) -> Tuple[List[Triangle3D], float, float]:
    """
    Backward-compatible helper returning only surface triangles from Polygon/MultiPolygon
    ruptures. LineString traces are intentionally NOT filled into triangles.
    """
    triangles, _segments, lon0, lat0 = extract_rupture_geometry(rupture_geojson)
    return (triangles, lon0, lat0)


class RrupCalculator:
    """Calculates Rrup, Repi, and Rhypo for observation sites."""

    def __init__(
        self,
        rupture_geojson: Optional[Dict[str, Any]] = None,
        epicenter: Optional[Tuple[float, float, Optional[float]]] = None,
        origin_lat: Optional[float] = None,
        origin_lon: Optional[float] = None,
        origin_depth_km: Optional[float] = 10.0,
    ):
        self.rupture_geojson = rupture_geojson
        self.triangles_enu: List[Triangle3D] = []
        self.segments_enu: List[Segment3D] = []
        self.lon0 = 0.0
        self.lat0 = 0.0
        self.has_rupture_mesh = False  # True ONLY for 3D finite-fault surface polygons
        self.has_fault_trace = False   # True for 1D LineString / MultiLineString fault traces

        if rupture_geojson:
            self._build_mesh(rupture_geojson)

        self.epicenter_lat: Optional[float] = None
        self.epicenter_lon: Optional[float] = None
        self.hypocenter_depth_km: Optional[float] = None

        if origin_lat is not None and origin_lon is not None:
            self.epicenter_lat = float(origin_lat)
            self.epicenter_lon = float(origin_lon)
            self.hypocenter_depth_km = float(origin_depth_km) if origin_depth_km is not None else 10.0
        elif epicenter:
            self.epicenter_lat = float(epicenter[0])
            self.epicenter_lon = float(epicenter[1])
            self.hypocenter_depth_km = float(epicenter[2]) if len(epicenter) > 2 and epicenter[2] is not None else 10.0
        elif rupture_geojson and "metadata" in rupture_geojson:
            meta = rupture_geojson["metadata"]
            if "lat" in meta and "lon" in meta:
                self.epicenter_lat = float(meta["lat"])
                self.epicenter_lon = float(meta["lon"])
                self.hypocenter_depth_km = float(meta.get("depth", 10.0))

    @property
    def has_rupture(self) -> bool:
        """True only when a 3D finite-fault rupture surface mesh is available."""
        return self.has_rupture_mesh

    @property
    def has_any_rupture_geometry(self) -> bool:
        """True when either a 3D finite-fault surface OR a 1D fault trace is available."""
        return self.has_rupture_mesh or self.has_fault_trace

    @property
    def mesh_triangles(self) -> List[Triangle3D]:
        return self.triangles_enu

    def _build_mesh(self, rupture_geojson: Dict[str, Any]) -> None:
        triangles, segments, lon0, lat0 = extract_rupture_geometry(rupture_geojson)
        self.triangles_enu = triangles
        self.segments_enu = segments
        self.lon0 = lon0
        self.lat0 = lat0
        self.has_rupture_mesh = bool(triangles)
        self.has_fault_trace = bool(segments)

    def calculate_rrup(
        self,
        lat: Optional[float],
        lon: Optional[float],
        depth_km: float = 0.0,
        site_depth_km: Optional[float] = None,
    ) -> Optional[float]:
        """
        Calculate minimum 3D distance Rrup (km) from observation site to a 3D finite-fault
        rupture surface (Polygon / MultiPolygon triangles).

        Returns None when coordinates or a 3D finite-fault surface are unavailable.
        NEVER substitutes epicentral distance (Repi) or 1D LineString trace distance for Rrup.
        """
        if lat is None or lon is None:
            return None
        if not self.has_rupture_mesh or not self.triangles_enu:
            return None

        effective_depth = site_depth_km if site_depth_km is not None else depth_km
        site_enu = geodetic_to_enu_point(lon, lat, effective_depth, self.lon0, self.lat0)

        min_dist = float("inf")
        for a, b, c in self.triangles_enu:
            d = point_triangle_distance_3d(site_enu, a, b, c)
            if d < min_dist:
                min_dist = d

        if not math.isfinite(min_dist):
            return None
        return round(min_dist, 3)

    def calculate_trace_distance(
        self,
        lat: Optional[float],
        lon: Optional[float],
        depth_km: float = 0.0,
        site_depth_km: Optional[float] = None,
    ) -> Optional[float]:
        """
        Calculate exact minimum 3D Euclidean distance (km) from observation site to
        1D fault trace LineString / MultiLineString segments.
        Distinguished strictly from 3D finite-fault surface Rrup.
        """
        if lat is None or lon is None:
            return None
        if not self.has_fault_trace or not self.segments_enu:
            return None

        effective_depth = site_depth_km if site_depth_km is not None else depth_km
        site_enu = geodetic_to_enu_point(lon, lat, effective_depth, self.lon0, self.lat0)

        min_dist = float("inf")
        for a, b in self.segments_enu:
            d = point_segment_distance_3d(site_enu, a, b)
            if d < min_dist:
                min_dist = d

        if not math.isfinite(min_dist):
            return None
        return round(min_dist, 3)

    def calculate_repi(
        self,
        lat: Optional[float],
        lon: Optional[float],
    ) -> Optional[float]:
        """Calculate horizontal epicentral distance Repi (km) using Haversine formula."""
        if lat is None or lon is None or self.epicenter_lat is None or self.epicenter_lon is None:
            return None

        lat1_rad = math.radians(lat)
        lon1_rad = math.radians(lon)
        lat2_rad = math.radians(self.epicenter_lat)
        lon2_rad = math.radians(self.epicenter_lon)

        dlat = lat2_rad - lat1_rad
        dlon = lon2_rad - lon1_rad

        a = math.sin(dlat / 2.0) ** 2 + math.cos(lat1_rad) * math.cos(lat2_rad) * math.sin(dlon / 2.0) ** 2
        c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))
        return round(EARTH_RADIUS_KM * c, 3)

    def calculate_rhypo(
        self,
        lat: Optional[float],
        lon: Optional[float],
        depth_km: float = 0.0,
    ) -> Optional[float]:
        """Calculate slant hypocentral distance Rhypo (km)."""
        repi = self.calculate_repi(lat, lon)
        if repi is None or self.hypocenter_depth_km is None:
            return None
        dz = depth_km - self.hypocenter_depth_km
        return round(math.sqrt(repi ** 2 + dz ** 2), 3)

    def calculate_distances(
        self,
        lat: Optional[float],
        lon: Optional[float],
        depth_km: float = 0.0,
    ) -> Dict[str, Any]:
        """Compute complete suite of seismological distances with explicit geometry provenance."""
        rrup = self.calculate_rrup(lat, lon, depth_km)
        rtrace = self.calculate_trace_distance(lat, lon, depth_km)
        repi = self.calculate_repi(lat, lon)
        rhypo = self.calculate_rhypo(lat, lon, depth_km)

        if rrup is not None:
            source = "finite_fault_mesh"
            primary_dist = rrup
            primary_type = "rrup_km"
        elif rtrace is not None:
            source = "fault_trace_linestring"
            primary_dist = rtrace
            primary_type = "rtrace_km"
        elif repi is not None:
            source = "hypocenter_alternative"
            primary_dist = repi
            primary_type = "repi_km"
        else:
            source = "unavailable"
            primary_dist = None
            primary_type = "none"

        return {
            "rrup_km": rrup,
            "rtrace_km": rtrace,
            "repi_km": repi,
            "rhypo_km": rhypo,
            "primary_distance_km": primary_dist,
            "primary_distance_type": primary_type,
            "distance_source": source,
            "has_finite_fault": self.has_rupture_mesh,
            "has_fault_trace": self.has_fault_trace,
            "triangle_count": len(self.triangles_enu),
            "segment_count": len(self.segments_enu),
        }
