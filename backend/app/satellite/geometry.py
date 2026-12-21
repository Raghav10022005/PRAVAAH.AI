from geoalchemy2.shape import to_shape
from shapely.geometry import mapping
from shapely.validation import explain_validity


def geometry_to_geojson(geometry) -> dict:
    if geometry is None:
        raise ValueError("Water body has no verified boundary geometry; supply a valid GeoJSON boundary first")
    shape = to_shape(geometry)
    if shape.is_empty or not shape.is_valid:
        raise ValueError(f"Water body geometry is invalid: {explain_validity(shape)}")
    if shape.geom_type not in ("Polygon", "MultiPolygon"):
        raise ValueError("Water body boundary must be Polygon or MultiPolygon")
    return mapping(shape)
