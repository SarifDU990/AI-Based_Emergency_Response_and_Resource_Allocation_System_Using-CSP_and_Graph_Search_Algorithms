"""Centralized Streamlit session-state management synchronizing backend engines."""

from dataclasses import replace

import streamlit as st

from config.settings import AppSettings
from core.allocation import DetailedAllocationOutcome
from core.data import ScenarioDataset, ScenarioGenerator
from core.evaluation import ExperimentSuiteReport
from core.graph import DhakaRoadGraph
from core.models import RouteResult
from core.simulation import DynamicScenarioBuilder, SimulationConfig, SimulationEngine
from utils.seed_manager import SeedManager


def initialize_session_state(settings: AppSettings) -> None:
    """Populate session_state on first load with a deterministic Dhaka scenario."""
    if "app_initialized" in st.session_state:
        return

    st.session_state["theme_mode"] = "dark"
    st.session_state["settings"] = settings
    st.session_state["scenario_seed"] = settings.default_random_seed
    st.session_state["scenario_request_count"] = settings.assumptions.default_request_count
    st.session_state["last_allocation_outcome"] = None
    st.session_state["last_csp_comparison"] = None
    st.session_state["last_graph_comparison"] = None
    st.session_state["last_route_result"] = None
    st.session_state["last_route_comparisons"] = None
    st.session_state["last_experiment_report"] = None
    st.session_state["confirm_cancel_id"] = None
    st.session_state["confirm_reset_sim"] = False

    load_new_scenario(
        request_count=settings.assumptions.default_request_count,
        ambulance_count=settings.assumptions.ambulance_count,
        fire_brigade_count=settings.assumptions.fire_brigade_count,
        rescue_vehicle_count=settings.assumptions.rescue_vehicle_count,
        deadline_minutes=settings.assumptions.default_deadline_minutes,
        seed=settings.default_random_seed,
    )
    st.session_state["app_initialized"] = True


def load_new_scenario(
    *,
    request_count: int,
    ambulance_count: int,
    fire_brigade_count: int,
    rescue_vehicle_count: int,
    deadline_minutes: float,
    seed: int,
) -> None:
    """Generate a reproducible ScenarioDataset, DhakaRoadGraph, and SimulationEngine."""
    seed_mgr = SeedManager(seed)
    dataset = ScenarioGenerator(seed_mgr).generate_scenario(
        request_count=request_count,
        ambulance_count=ambulance_count,
        fire_brigade_count=fire_brigade_count,
        rescue_vehicle_count=rescue_vehicle_count,
        deadline_minutes=deadline_minutes,
        horizon_minutes=deadline_minutes,
    )
    graph = DhakaRoadGraph.from_dataset(dataset)
    events = DynamicScenarioBuilder(seed_mgr).build_standard_disruption_events(
        dataset, horizon_minutes=deadline_minutes
    )
    sim_engine = SimulationEngine(
        dataset,
        initial_events=events,
        config=SimulationConfig(horizon_minutes=deadline_minutes, default_step_minutes=10.0),
    )

    st.session_state["dataset"] = dataset
    st.session_state["road_graph"] = graph
    st.session_state["simulation_engine"] = sim_engine
    st.session_state["scenario_seed"] = seed
    st.session_state["scenario_request_count"] = request_count
    st.session_state["last_allocation_outcome"] = None
    st.session_state["last_route_result"] = None
    st.session_state["last_route_comparisons"] = None


def sync_graph_from_dataset() -> None:
    """Rebuild DhakaRoadGraph after emergency mutations while preserving blockages."""
    dataset: ScenarioDataset = st.session_state["dataset"]
    old_graph: DhakaRoadGraph | None = st.session_state.get("road_graph")
    blocked_pairs = (
        [(e.u, e.v, e.blockage_reason or "Road blocked") for e in old_graph.blocked_edges()]
        if old_graph is not None
        else []
    )
    new_graph = DhakaRoadGraph.from_dataset(dataset)
    for u, v, reason in blocked_pairs:
        if new_graph.has_edge(u, v):
            new_graph.block_road(u, v, reason=reason, both_directions=False)
    st.session_state["road_graph"] = new_graph


def get_dataset() -> ScenarioDataset:
    return st.session_state["dataset"]


def get_graph() -> DhakaRoadGraph:
    return st.session_state["road_graph"]


def get_simulation() -> SimulationEngine:
    return st.session_state["simulation_engine"]


def get_last_outcome() -> DetailedAllocationOutcome | None:
    return st.session_state.get("last_allocation_outcome")


def get_last_route() -> RouteResult | None:
    return st.session_state.get("last_route_result")


def get_last_experiment() -> ExperimentSuiteReport | None:
    return st.session_state.get("last_experiment_report")
