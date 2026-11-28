"""Container for a complete, cross-validated emergency response scenario dataset."""

from dataclasses import dataclass

from core.models import (
    EmergencyRequest,
    EmergencyStation,
    Hospital,
    RescueTeam,
    RoadEdge,
    RoadNode,
    ScenarioMetadata,
    Vehicle,
)


@dataclass
class ScenarioDataset:
    """Bundled domain entities for a single reproducible Dhaka scenario."""

    metadata: ScenarioMetadata
    nodes: list[RoadNode]
    edges: list[RoadEdge]
    stations: list[EmergencyStation]
    hospitals: list[Hospital]
    vehicles: list[Vehicle]
    rescue_teams: list[RescueTeam]
    emergencies: list[EmergencyRequest]

    def summary_counts(self) -> dict[str, int]:
        """Return entity counts for logging, UI inspection, and reporting."""
        return {
            "nodes": len(self.nodes),
            "edges": len(self.edges),
            "stations": len(self.stations),
            "hospitals": len(self.hospitals),
            "vehicles": len(self.vehicles),
            "rescue_teams": len(self.rescue_teams),
            "emergencies": len(self.emergencies),
        }
