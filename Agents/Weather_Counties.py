"""County weather means on a fixed 1 km equal-area integration grid.

This is a raster approximation of area weights, not an exact polygon integral.
Numerators and valid-area weights are resampled separately: missing pixels never
become zero observations, and partial coverage cannot masquerade as a full county.
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

import numpy as np

from Agents.On_Demand_Weather import RasterGrid

ROOT = Path(__file__).resolve().parent.parent
MIN_COVERAGE = 0.9
BIN_EDGES = {
    "hindex": [0, 0.5, 1, 2, 4, 8], "tmin": [-60, -3.5, 0, 2, 6.5, 12], "cloud": [0, 52, 79, 94, 98, 100], "findex": [0, 1.3, 2.5, 4.8, 6.2, 9],
    "deficit": [0, 0.7, 1.1, 1.5, 1.7, 2.1], "heat": [0, 18, 39, 59, 71, 100], "dindex": [0, 0.5, 1.34, 1.77, 2.78, 4],
    "wind": [0, 8.5, 10.5, 13, 14.5, 18.5, 27.5],
    "precip": [0, 15, 40, 71, 94, 157, 291],
}
COLORS = ["#eff6ff", "#93c5fd", "#34d399", "#facc15", "#f97316", "#b91c1c", "#581c87"]
def bin_index(value, edges):
    if value is None or not np.isfinite(value):
        return None
    return max(0, int(np.searchsorted(edges, value, side="right") - 1))


def display_value(value, edges):
    index = bin_index(value, edges)
    return {"mean": value, "bin": index, "level": index + 1 if index is not None else None}


def display_bins(edges):
    return [{"level": i + 1, "lower": edge,
             "upper": edges[i + 1] if i + 1 < len(edges) else None,
             "color": COLORS[i]} for i, edge in enumerate(edges)]


@lru_cache(maxsize=1)
def county_domain():
    from shapely.geometry import shape, mapping
    from shapely.ops import transform
    from pyproj import Transformer
    from rasterio.features import rasterize
    from rasterio.transform import from_origin

    features = json.loads((ROOT / "web/data/fl_counties.geojson").read_text())["features"]
    land = shape(json.loads((ROOT / "Agents/data/florida_boundary.geojson").read_text())["geometry"])
    project = Transformer.from_crs(4326, 5070, always_xy=True).transform
    shapes = [transform(project, shape(f["geometry"]).intersection(land)) for f in features]
    west = np.floor(min(g.bounds[0] for g in shapes) / 1000) * 1000
    south = np.floor(min(g.bounds[1] for g in shapes) / 1000) * 1000
    east = np.ceil(max(g.bounds[2] for g in shapes) / 1000) * 1000
    north = np.ceil(max(g.bounds[3] for g in shapes) / 1000) * 1000
    affine = from_origin(west, north, 1000, 1000)
    labels = rasterize([(mapping(g), i + 1) for i, g in enumerate(shapes)],
        out_shape=(int((north - south) / 1000), int((east - west) / 1000)),
        transform=affine, fill=0, dtype="uint16")
    return features, labels, affine


def project_moments(grid, shape, affine, values=None, common_valid=None):
    """Return area-averaged (value*valid, valid) without normalizing away gaps."""
    from rasterio.enums import Resampling
    from rasterio.warp import reproject
    a = grid.values if values is None else values
    signed = "°C" in str(getattr(grid, "units", ""))   # temperatures are legitimately negative
    valid = np.isfinite(a) & ((a >= 0) | signed)
    if common_valid is not None:
        valid &= common_valid
    numerator = np.zeros(shape, dtype="float64")
    denominator = np.zeros(shape, dtype="float64")
    kwargs = dict(src_transform=grid.transform, src_crs=grid.crs,
        dst_transform=affine, dst_crs="EPSG:5070", resampling=Resampling.average,
        src_nodata=None, dst_nodata=0, init_dest_nodata=True)
    reproject(np.where(valid, a, 0).astype("float64"), numerator, **kwargs)
    reproject(valid.astype("float64"), denominator, **kwargs)
    return numerator, np.clip(denominator, 0, 1)


def summarize_moments(numerator, denominator, labels, count):
    area = np.bincount(labels.ravel(), minlength=count + 1).astype(float)
    valid_area = np.bincount(labels.ravel(), weights=denominator.ravel(), minlength=count + 1)
    total = np.bincount(labels.ravel(), weights=numerator.ravel(), minlength=count + 1)
    mean = np.divide(total, valid_area, out=np.full(count + 1, np.nan), where=valid_area > 0)
    coverage = np.divide(valid_area, area, out=np.zeros(count + 1), where=area > 0)
    return mean, np.clip(coverage, 0, 1), area


def county_summary(grid: RasterGrid, layer: str, selected_date: str, domain=None):
    features, labels, affine = county_domain() if domain is None else domain
    numerator, denominator = project_moments(grid, labels.shape, affine)
    means, coverages, areas = summarize_moments(numerator, denominator, labels, len(features))
    temporal_complete = not grid.expected_source_samples or len(grid.source_times) == grid.expected_source_samples
    edges = BIN_EDGES[layer]
    result = []
    for i, feature in enumerate(features, 1):
        coverage = float(coverages[i])
        observed = float(means[i]) if np.isfinite(means[i]) else None
        accepted = coverage >= MIN_COVERAGE and temporal_complete and observed is not None
        properties = {**feature["properties"], "fips": "12" + feature["properties"]["COUNTY"],
            **display_value(observed if accepted else None, edges), "available_area_mean": observed,
            "coverage_fraction": coverage, "integration_area_km2": float(areas[i]),
            "status": "complete" if accepted else "incomplete_time" if not temporal_complete else "insufficient_coverage",
            "components": {},
        }
        result.append({"type": "Feature", "geometry": feature["geometry"], "properties": properties})
    bins = display_bins(edges)
    return {"type": "FeatureCollection", "features": result, "layer": layer, "date": selected_date,
        "metadata": {"units": grid.units, "aggregation": grid.aggregation, "bins": bins,
            "level_count": len(COLORS),
            "bin_policy": "fixed across dates; lower inclusive, upper exclusive; display bins, not disaster classes",
            "county_aggregation": "area-weighted mean of source-grid values, approximated on fixed 1 km EPSG:5070 integration cells",
            "minimum_spatial_coverage": MIN_COVERAGE, "temporal_complete": temporal_complete,
            "source_times": list(grid.source_times), "source_urls": list(grid.source_urls),
            "expected_source_samples": grid.expected_source_samples, "collection": grid.collection,
            "data_kind": (grid.extra_metadata or {}).get("data_kind", "historical"),
            "forecast_issue_time": (grid.extra_metadata or {}).get("forecast_issue_time"),
            "warning": grid.warning,
            "persistence": "weather arrays and results in memory only"}}
