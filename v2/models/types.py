from __future__ import annotations

import math
from typing import Any

from geoalchemy2 import Geography
from sqlalchemy import Text
from sqlalchemy.types import TypeDecorator


class GeoPoint(TypeDecorator):
    """Tipo geoespacial portable: Geography(POINT, 4326) en PostGIS y WKT TEXT en SQLite QA."""

    impl = Text
    cache_ok = True

    def load_dialect_impl(self, dialect: Any):
        if dialect.name == "postgresql":
            return dialect.type_descriptor(Geography(geometry_type="POINT", srid=4326))
        return dialect.type_descriptor(Text())

    def process_bind_param(self, value: str | None, dialect: Any) -> str | None:
        return value

    def process_result_value(self, value: Any, dialect: Any) -> str | None:
        if value is None:
            return None
        return str(value)


def make_wkt_point(lat: float, lng: float) -> str:
    """Devuelve representación WKT estándar `POINT(lng lat)` compatible con PostGIS SRID 4326."""
    return f"POINT({float(lng):.7f} {float(lat):.7f})"


def haversine_meters(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Distancia geodésica en metros (Haversine) para entorno SQLite sin extensión espacial."""
    radius_m = 6_371_000.0
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lng2 - lng1)
    a = (
        math.sin(dphi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2.0) ** 2
    )
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))
    return radius_m * c
