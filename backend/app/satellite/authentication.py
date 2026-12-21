from dataclasses import dataclass

from app.core.config import Settings


@dataclass(frozen=True)
class EarthEngineStatus:
    enabled: bool
    authenticated: bool
    project_configured: bool
    collections: list[str]
    error: str | None = None


class EarthEngineUnavailable(RuntimeError):
    pass


def initialize_earth_engine(settings: Settings) -> EarthEngineStatus:
    from app.satellite.collections import COLLECTIONS
    if not settings.earth_engine_enabled:
        return EarthEngineStatus(False, False, bool(settings.earth_engine_project), list(COLLECTIONS.values()), "Earth Engine is disabled")
    if not settings.earth_engine_project:
        return EarthEngineStatus(True, False, False, list(COLLECTIONS.values()), "EARTH_ENGINE_PROJECT is not configured")
    try:
        import ee
        try:
            ee.Initialize(project=settings.earth_engine_project)
        except Exception:
            ee.Authenticate()
            ee.Initialize(project=settings.earth_engine_project)
        return EarthEngineStatus(True, True, True, list(COLLECTIONS.values()))
    except Exception as exc:
        return EarthEngineStatus(True, False, True, list(COLLECTIONS.values()), f"Earth Engine initialization failed: {exc}")


def require_earth_engine(settings: Settings):
    status = initialize_earth_engine(settings)
    if not status.enabled or not status.authenticated:
        raise EarthEngineUnavailable(status.error or "Earth Engine is unavailable; configure authentication and project")
    import ee
    return ee
