"""Seismological reference definitions, finite-fault distance, and ShakeMap integration."""

from .mmi_reference import LocalMMIReference, MMIReferenceDocument, validate_scale_completeness
from .rrup_calculator import (
    RrupCalculator,
    extract_rupture_geometry,
    extract_rupture_mesh_triangles,
    point_segment_distance_3d,
    point_triangle_distance_3d,
)
from .shakemap_exporter import ShakeMapExporter, UncertaintyStrategy, validate_shakemap_geojson
from .usgs_products import USGSProductProvider

__all__ = [
    "LocalMMIReference",
    "MMIReferenceDocument",
    "validate_scale_completeness",
    "RrupCalculator",
    "extract_rupture_geometry",
    "extract_rupture_mesh_triangles",
    "point_segment_distance_3d",
    "point_triangle_distance_3d",
    "ShakeMapExporter",
    "UncertaintyStrategy",
    "validate_shakemap_geojson",
    "USGSProductProvider",
]
