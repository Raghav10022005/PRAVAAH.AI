from __future__ import annotations

import io
import math
import re
import zipfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from xml.etree import ElementTree as ET

from shapely.geometry import MultiPolygon, Polygon, mapping
from shapely.ops import unary_union
from shapely.validation import explain_validity

MAX_UPLOAD_BYTES = 25 * 1024 * 1024
MAX_UNCOMPRESSED_BYTES = 50 * 1024 * 1024
MAX_ARCHIVE_ENTRIES = 500
MAX_KML_BYTES = 20 * 1024 * 1024


class BoundaryValidationError(ValueError):
    """The supplied KML/KMZ is unsafe or does not contain valid polygon boundaries."""


@dataclass(frozen=True)
class ParsedBoundary:
    geometry: MultiPolygon
    geojson: dict
    features: list[dict]


def boundary_storage_dir() -> Path:
    return Path(__file__).resolve().parents[3] / "data" / "raw" / "boundaries"


def parse_boundary(data: bytes, filename: str) -> ParsedBoundary:
    if not data:
        raise BoundaryValidationError("The uploaded boundary file is empty")
    if len(data) > MAX_UPLOAD_BYTES:
        raise BoundaryValidationError(f"Upload exceeds the {MAX_UPLOAD_BYTES // (1024 * 1024)} MiB file limit")
    extension = Path(filename).suffix.lower()
    if extension == ".kml":
        documents = [(Path(filename).name, data)]
    elif extension == ".kmz":
        documents = _read_kmz(data)
    else:
        raise BoundaryValidationError("Only .kml and .kmz files are supported")

    features: list[dict] = []
    for source_name, xml_bytes in documents:
        features.extend(_parse_kml(xml_bytes, source_name))
    if not features:
        raise BoundaryValidationError("No Polygon or MultiPolygon features were found in the upload")

    try:
        combined = unary_union([feature["_shape"] for feature in features])
    except Exception as exc:
        raise BoundaryValidationError(f"Could not combine polygon features: {exc}") from None
    if combined.is_empty or not combined.is_valid:
        raise BoundaryValidationError(f"Combined boundary is invalid: {explain_validity(combined)}")
    if combined.geom_type == "Polygon":
        combined = MultiPolygon([combined])
    elif combined.geom_type != "MultiPolygon":
        raise BoundaryValidationError(f"Combined boundary resolved to unsupported {combined.geom_type} geometry")

    metadata = []
    for feature in features:
        metadata.append({"name": feature["name"], "properties": feature["properties"],
                         "source_kml": feature["source_kml"], "polygon_count": len(feature["_shape"].geoms)})
    return ParsedBoundary(geometry=combined, geojson=mapping(combined), features=metadata)


def _read_kmz(data: bytes) -> list[tuple[str, bytes]]:
    try:
        archive = zipfile.ZipFile(io.BytesIO(data))
    except (zipfile.BadZipFile, OSError):
        raise BoundaryValidationError("KMZ is not a valid ZIP archive") from None

    with archive:
        entries = archive.infolist()
        if len(entries) > MAX_ARCHIVE_ENTRIES:
            raise BoundaryValidationError(f"KMZ contains more than {MAX_ARCHIVE_ENTRIES} entries")
        expanded = 0
        kml_entries = []
        for entry in entries:
            name = entry.filename
            path = PurePosixPath(name)
            if "\\" in name or path.is_absolute() or ".." in path.parts or re.match(r"^[A-Za-z]:", name):
                raise BoundaryValidationError("KMZ contains an unsafe archive path")
            if entry.flag_bits & 0x1:
                raise BoundaryValidationError("Encrypted KMZ entries are not supported")
            expanded += entry.file_size
            if expanded > MAX_UNCOMPRESSED_BYTES:
                raise BoundaryValidationError("KMZ uncompressed contents exceed the 50 MiB safety limit")
            if entry.file_size and entry.compress_size == 0:
                raise BoundaryValidationError("KMZ contains an invalid compressed entry")
            if entry.compress_size and entry.file_size / entry.compress_size > 200:
                raise BoundaryValidationError("KMZ contains a suspicious compression ratio")
            if not entry.is_dir() and Path(name).suffix.lower() == ".kml":
                if entry.file_size > MAX_KML_BYTES:
                    raise BoundaryValidationError("A KML document in the KMZ exceeds the 20 MiB limit")
                kml_entries.append(entry)
        if not kml_entries:
            raise BoundaryValidationError("KMZ archive contains no KML document")
        documents = []
        for entry in kml_entries:
            try:
                contents = archive.read(entry)
            except (RuntimeError, zipfile.BadZipFile, OSError):
                raise BoundaryValidationError(f"Could not read KML entry {entry.filename!r}") from None
            documents.append((entry.filename, contents))
        return documents


def _local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].split(":")[-1]


def _parse_kml(xml_bytes: bytes, source_name: str) -> list[dict]:
    if len(xml_bytes) > MAX_KML_BYTES:
        raise BoundaryValidationError("KML document exceeds the 20 MiB limit")
    # Removing NUL bytes also catches declarations in UTF-16/UTF-32 XML encodings.
    if re.search(br"<!\s*(DOCTYPE|ENTITY)\b", xml_bytes.replace(b"\x00", b""), flags=re.IGNORECASE):
        raise BoundaryValidationError("KML document types and entities are not allowed")
    try:
        root = ET.fromstring(xml_bytes)
    except (ET.ParseError, ValueError):
        raise BoundaryValidationError(f"{source_name!r} is not valid KML/XML") from None
    if _local_name(root.tag) != "kml":
        raise BoundaryValidationError(f"{source_name!r} is XML but not a KML document")

    placemarks = [element for element in root.iter() if _local_name(element.tag) == "Placemark"]
    parsed = []
    for index, placemark in enumerate(placemarks, start=1):
        name = next((child.text.strip() for child in placemark if _local_name(child.tag) == "name" and child.text and child.text.strip()), f"Feature {index}")
        properties = _placemark_properties(placemark)
        shapes = []
        for child in placemark:
            if _local_name(child.tag) in {"Polygon", "MultiGeometry", "Point", "LineString", "Track", "MultiTrack", "Model"}:
                shapes.extend(_geometry_from_element(child))
        if not shapes:
            raise BoundaryValidationError(f"Placemark {name!r} contains no supported polygon geometry")
        for shape in shapes:
            if shape.is_empty or not shape.is_valid:
                raise BoundaryValidationError(f"Invalid geometry in Placemark {name!r}: {explain_validity(shape)}")
        merged = unary_union(shapes)
        if merged.geom_type == "Polygon":
            merged = MultiPolygon([merged])
        elif merged.geom_type != "MultiPolygon":
            raise BoundaryValidationError(f"Placemark {name!r} does not resolve to Polygon/MultiPolygon")
        parsed.append({"name": name, "properties": properties, "source_kml": source_name, "_shape": merged})
    if not placemarks:
        raise BoundaryValidationError(f"{source_name!r} contains no KML Placemark features")
    return parsed


def _placemark_properties(placemark: ET.Element) -> dict:
    properties: dict[str, str] = {}
    for child in placemark:
        tag = _local_name(child.tag)
        if tag == "description" and child.text:
            properties["description"] = child.text.strip()
        elif tag == "ExtendedData":
            for item in child.iter():
                item_tag = _local_name(item.tag)
                key = item.attrib.get("name")
                if key and item_tag in {"Data", "SimpleData"}:
                    value = next((value_child.text for value_child in item if _local_name(value_child.tag) == "value"), None)
                    if value is None:
                        value = item.text
                    if value is not None:
                        properties[key] = value.strip()
    return properties


def _geometry_from_element(element: ET.Element) -> list[Polygon]:
    kind = _local_name(element.tag)
    if kind == "MultiGeometry":
        polygons = []
        for child in element:
            child_kind = _local_name(child.tag)
            if child_kind in {"Polygon", "MultiGeometry", "Point", "LineString", "Track", "MultiTrack", "Model"}:
                polygons.extend(_geometry_from_element(child))
        return polygons
    if kind != "Polygon":
        raise BoundaryValidationError(f"Unsupported KML geometry {kind}; only Polygon and MultiGeometry of polygons are accepted")

    rings = []
    for boundary_tag in ("outerBoundaryIs", "innerBoundaryIs"):
        for boundary in element:
            if _local_name(boundary.tag) != boundary_tag:
                continue
            coordinates = next((node.text for node in boundary.iter() if _local_name(node.tag) == "coordinates"), None)
            if not coordinates:
                raise BoundaryValidationError(f"Polygon {boundary_tag} has no coordinates")
            rings.append((boundary_tag, _parse_coordinates(coordinates)))
    outer = [coords for tag, coords in rings if tag == "outerBoundaryIs"]
    holes = [coords for tag, coords in rings if tag == "innerBoundaryIs"]
    if len(outer) != 1:
        raise BoundaryValidationError("Each KML Polygon must have exactly one outer boundary")
    try:
        polygon = Polygon(outer[0], holes)
    except Exception as exc:
        raise BoundaryValidationError(f"Could not construct KML Polygon: {exc}") from None
    return [polygon]


def _parse_coordinates(text: str) -> list[tuple[float, float]]:
    coordinates = []
    for token in text.split():
        parts = token.split(",")
        if len(parts) < 2 or len(parts) > 3:
            raise BoundaryValidationError("KML coordinate must be longitude,latitude[,altitude]")
        try:
            longitude, latitude = float(parts[0]), float(parts[1])
            altitude = float(parts[2]) if len(parts) == 3 and parts[2] else 0.0
        except ValueError:
            raise BoundaryValidationError(f"Invalid numeric KML coordinate {token!r}") from None
        if not all(math.isfinite(value) for value in (longitude, latitude, altitude)):
            raise BoundaryValidationError("KML coordinates must be finite numbers")
        if not -180 <= longitude <= 180 or not -90 <= latitude <= 90:
            raise BoundaryValidationError(f"Coordinate {longitude},{latitude} is outside WGS84 bounds")
        coordinates.append((longitude, latitude))
    if len(coordinates) < 4:
        raise BoundaryValidationError("A polygon ring must contain at least four coordinates")
    if coordinates[0] != coordinates[-1]:
        raise BoundaryValidationError("KML polygon rings must be closed (first and last coordinates must match)")
    return coordinates
