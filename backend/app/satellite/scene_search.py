from datetime import date

from app.satellite.collections import COLLECTIONS


def search_scenes(ee, collection_key: str, geometry: dict, start_date: date, end_date: date, limit: int, *, max_cloud_percentage: float | None = None, orbit_direction: str | None = None) -> list[dict]:
    collection_id = COLLECTIONS[collection_key]
    collection = ee.ImageCollection(collection_id).filterBounds(ee.Geometry(geometry)).filterDate(start_date.isoformat(), end_date.isoformat())
    if collection_key == "sentinel-2" and max_cloud_percentage is not None:
        collection = collection.filter(ee.Filter.lte("CLOUDY_PIXEL_PERCENTAGE", max_cloud_percentage))
    if collection_key == "sentinel-1" and orbit_direction:
        collection = collection.filter(ee.Filter.eq("orbitProperties_pass", orbit_direction.upper()))
    collection = collection.limit(limit)
    count = collection.size().getInfo()
    images = collection.toList(limit)
    results = []
    for index in range(count):
        image = ee.Image(images.get(index))
        props = image.toDictionary().getInfo()
        props["scene_id"] = image.id().getInfo()
        props["bands"] = image.bandNames().getInfo()
        props["footprint"] = image.geometry().getInfo()
        props["satellite_name"] = collection_key
        results.append(props)
    return results
