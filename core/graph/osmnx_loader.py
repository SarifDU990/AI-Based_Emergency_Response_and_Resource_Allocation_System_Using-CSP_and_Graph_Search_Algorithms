"""OSMnx limited Dhaka study-area loader with deterministic offline synthetic fallback."""

from dataclasses import dataclass
from pathlib import Path
import re

import networkx as nx

from core.data import ScenarioGenerator
from core.graph.dhaka_graph import DhakaRoadGraph
from core.models import NodeType, RoadClass, RoadEdge, RoadNode
from utils.exceptions import ValidationError
from utils.logging_config import get_logger
from utils.seed_manager import SeedManager

logger = get_logger("graph.osmnx_loader")

OSM_HIGHWAY_TO_ROAD_CLASS: dict[str, tuple[RoadClass, float, float]] = {
    "motorway": (RoadClass.HIGHWAY, 55.0, 1.25),
    "motorway_link": (RoadClass.HIGHWAY, 45.0, 1.30),
    "trunk": (RoadClass.HIGHWAY, 48.0, 1.35),
    "trunk_link": (RoadClass.HIGHWAY, 40.0, 1.35),
    "primary": (RoadClass.ARTERIAL, 35.0, 1.55),
    "primary_link": (RoadClass.ARTERIAL, 30.0, 1.55),
    "secondary": (RoadClass.ARTERIAL, 32.0, 1.60),
    "secondary_link": (RoadClass.ARTERIAL, 28.0, 1.60),
    "tertiary": (RoadClass.COLLECTOR, 25.0, 1.70),
    "tertiary_link": (RoadClass.COLLECTOR, 22.0, 1.70),
    "residential": (RoadClass.LOCAL, 18.0, 1.50),
    "unclassified": (RoadClass.LOCAL, 20.0, 1.50),
    "living_street": (RoadClass.LOCAL, 15.0, 1.40),
}


@dataclass(frozen=True)
class OsmnxStudyAreaConfig:
    """Bounded study-area configuration around central Dhaka."""

    center_lat: float = 23.7561  # Farmgate / Central Dhaka study anchor
    center_lon: float = 90.3872
    radius_meters: int = 2000
    network_type: str = "drive"
    study_area_label: str = "Central Dhaka Study Area (Farmgate-Shahbagh-Dhanmondi)"
    cache_path: Path | None = None


def _parse_osm_highway(raw_highway: object) -> tuple[RoadClass, float, float]:
    if isinstance(raw_highway, (list, tuple)) and raw_highway:
        tag = str(raw_highway[0]).strip().lower()
    else:
        tag = str(raw_highway or "unclassified").strip().lower()
    return OSM_HIGHWAY_TO_ROAD_CLASS.get(tag, (RoadClass.LOCAL, 20.0, 1.50))


def _parse_osm_maxspeed(raw_speed: object, fallback_kmh: float) -> float:
    if raw_speed is None:
        return fallback_kmh
    if isinstance(raw_speed, (list, tuple)) and raw_speed:
        raw_speed = raw_speed[0]
    match = re.search(r"(\d+(?:\.\d+)?)", str(raw_speed))
    if not match:
        return fallback_kmh
    parsed = float(match.group(1))
    return parsed if parsed > 0.0 else fallback_kmh


def _parse_osm_oneway(raw_oneway: object) -> bool:
    if isinstance(raw_oneway, bool):
        return raw_oneway
    if isinstance(raw_oneway, str):
        return raw_oneway.strip().lower() in ("true", "yes", "1")
    return False


def convert_osmnx_multidigraph(
    osm_graph: nx.MultiDiGraph,
    *,
    study_area_label: str = "Dhaka Limited Study Area",
    data_source: str = "OSMNX_OPENSTREETMAP",
) -> DhakaRoadGraph:
    """Convert an OSMnx MultiDiGraph into a validated DhakaRoadGraph.

    Preserves real coordinates, edge lengths, road classes, and one-way tags.
    Rejects nodes missing coordinates or edges missing valid positive lengths.
    """
    road_graph = DhakaRoadGraph(
        data_source=data_source,
        disclaimer=f"OpenStreetMap road network extract for {study_area_label}.",
    )

    for raw_nid, data in osm_graph.nodes(data=True):
        if "y" not in data or "x" not in data:
            raise ValidationError(f"OSM node {raw_nid!r} is missing required 'x'/'y' coordinates.")
        lat = float(data["y"])
        lon = float(data["x"])
        node_id = f"OSM_{raw_nid}"
        name = str(data.get("name") or f"Junction {raw_nid}")
        road_graph.add_node(
            RoadNode(
                node_id=node_id,
                name=name,
                zone=study_area_label,
                lat=lat,
                lon=lon,
                node_type=NodeType.INTERSECTION,
            )
        )

    # Deduplicate parallel MultiDiGraph edges by keeping the fastest edge per (u, v)
    best_edges: dict[tuple[str, str], RoadEdge] = {}
    edge_counter = 1
    for u_raw, v_raw, _key, data in osm_graph.edges(keys=True, data=True):
        if u_raw == v_raw:
            continue
        if "length" not in data or data["length"] is None:
            raise ValidationError(
                f"OSM edge ({u_raw!r} -> {v_raw!r}) is missing required 'length' attribute."
            )
        length_m = float(data["length"])
        if length_m <= 0.0:
            raise ValidationError(
                f"OSM edge ({u_raw!r} -> {v_raw!r}) has non-positive length: {length_m}"
            )

        road_class, default_speed, default_congestion = _parse_osm_highway(data.get("highway"))
        speed_kmh = _parse_osm_maxspeed(data.get("maxspeed"), default_speed)
        one_way = _parse_osm_oneway(data.get("oneway", False))

        u_id = f"OSM_{u_raw}"
        v_id = f"OSM_{v_raw}"
        candidate = RoadEdge(
            edge_id=f"OSM_E_{edge_counter:05d}",
            u=u_id,
            v=v_id,
            length_km=round(length_m / 1000.0, 4),
            road_class=road_class,
            base_speed_kmh=speed_kmh,
            congestion_factor=default_congestion,
            one_way=one_way,
        )
        edge_counter += 1

        existing = best_edges.get((u_id, v_id))
        if existing is None or candidate.travel_time_minutes < existing.travel_time_minutes:
            best_edges[(u_id, v_id)] = candidate

    for edge in best_edges.values():
        road_graph.add_directed_edge(edge)

    return road_graph


def load_dhaka_study_area_graph(
    config: OsmnxStudyAreaConfig | None = None,
    *,
    prefer_osmnx: bool = True,
    fallback_seed: int = 42,
) -> tuple[DhakaRoadGraph, str]:
    """Load limited Dhaka study-area graph via OSMnx/cache, with synthetic offline fallback."""
    cfg = config or OsmnxStudyAreaConfig()

    if prefer_osmnx:
        try:
            import osmnx as ox

            osm_graph: nx.MultiDiGraph | None = None
            source_tag = "OSMNX_OPENSTREETMAP"

            if cfg.cache_path is not None and cfg.cache_path.exists():
                logger.info("Loading cached OSMnx Dhaka graph from %s", cfg.cache_path)
                osm_graph = ox.load_graphml(cfg.cache_path)
                source_tag = "OSMNX_CACHED"
            else:
                logger.info(
                    "Fetching bounded OSMnx Dhaka study area (lat=%.4f, lon=%.4f, r=%dm)",
                    cfg.center_lat,
                    cfg.center_lon,
                    cfg.radius_meters,
                )
                osm_graph = ox.graph_from_point(
                    (cfg.center_lat, cfg.center_lon),
                    dist=cfg.radius_meters,
                    network_type=cfg.network_type,
                    simplify=True,
                )
                if cfg.cache_path is not None:
                    cfg.cache_path.parent.mkdir(parents=True, exist_ok=True)
                    ox.save_graphml(osm_graph, cfg.cache_path)

            converted = convert_osmnx_multidigraph(
                osm_graph,
                study_area_label=cfg.study_area_label,
                data_source=source_tag,
            )
            return converted, source_tag
        except Exception as exc:  # noqa: BLE001 - intentional graceful offline fallback
            logger.warning(
                "OSMnx study-area load unavailable (%s). Falling back to synthetic Dhaka road graph.",
                exc,
            )

    dataset = ScenarioGenerator(SeedManager(fallback_seed)).generate_scenario(request_count=10)
    fallback_graph = DhakaRoadGraph.from_dataset(dataset)
    return fallback_graph, "SYNTHETIC_FALLBACK"
