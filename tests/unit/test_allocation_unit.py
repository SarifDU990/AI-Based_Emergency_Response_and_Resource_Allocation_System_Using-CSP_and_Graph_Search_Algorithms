"""Unit tests for EmergencyPriorityEngine and HospitalAllocationEngine."""

import math

import pytest

from config.weights import PriorityWeights
from core.allocation import EmergencyPriorityEngine, HospitalAllocationEngine
from core.data import ScenarioGenerator
from core.graph import DhakaRoadGraph
from core.models import (
    EmergencyRequest,
    EmergencyType,
    Hospital,
    HospitalCapability,
    SeverityLevel,
)
from utils.exceptions import AllocationError
from utils.seed_manager import SeedManager


def test_priority_engine_normalization_and_ordering() -> None:
    engine = EmergencyPriorityEngine(
        PriorityWeights(
            severity_weight=0.5,
            casualty_weight=0.25,
            deadline_slack_weight=0.25,
            incident_type_weight=0.0,
        ),
        max_affected_ref=10,
        horizon_ref_min=120.0,
    )

    crit = EmergencyRequest(
        "E_CRIT", EmergencyType.MEDICAL, "N_FARMGATE", 23.75, 90.38,
        SeverityLevel.CRITICAL, affected_people=5, deadline_min=20.0,
    )
    low = EmergencyRequest(
        "E_LOW", EmergencyType.FLOOD, "N_UTTARA", 23.86, 90.39,
        SeverityLevel.LOW, affected_people=1, deadline_min=110.0,
        requires_hospital=False,
    )

    bd_crit = engine.evaluate(crit, current_time_min=0.0)
    bd_low = engine.evaluate(low, current_time_min=0.0)

    assert math.isclose(bd_crit.severity_norm, 1.0)
    assert math.isclose(bd_crit.casualty_norm, 0.5)
    assert math.isclose(bd_crit.deadline_urgency_norm, 1.0 - (20.0 / 120.0), rel_tol=1e-5)
    assert 0.0 <= bd_low.final_score < bd_crit.final_score <= 1.0

    ordered, _ = engine.prioritize([low, crit], current_time_min=0.0)
    assert [e.emergency_id for e in ordered] == ["E_CRIT", "E_LOW"]


def test_hospital_selection_recommendations_and_atomic_capacity() -> None:
    dataset = ScenarioGenerator(SeedManager(42)).generate_scenario(request_count=5)
    graph = DhakaRoadGraph.from_dataset(dataset)
    hosp_engine = HospitalAllocationEngine()

    emg = EmergencyRequest(
        "E_ICU", EmergencyType.MEDICAL, "N_FARMGATE", 23.7561, 90.3872,
        SeverityLevel.CRITICAL, affected_people=2, deadline_min=45.0,
        requires_hospital=True,
        requires_icu=True,
        required_hospital_capability=HospitalCapability.CARDIAC,
    )

    recs = hosp_engine.recommend_hospitals(
        emg, dataset.hospitals, graph, search_algorithm="dijkstra", metric="time"
    )
    assert len(recs) == len(dataset.hospitals)
    eligible = [r for r in recs if r.is_eligible]
    ineligible = [r for r in recs if not r.is_eligible]
    assert len(eligible) >= 1
    assert len(ineligible) >= 1
    # Eligible recommendations come first and are sorted ascending by recommendation_score
    assert recs[0].is_eligible
    assert all(
        eligible[i].recommendation_score <= eligible[i + 1].recommendation_score
        for i in range(len(eligible) - 1)
    )

    # Atomic reserve and release
    target = next(h for h in dataset.hospitals if h.hospital_id == eligible[0].hospital_id)
    orig_beds, orig_icu = target.available_beds, target.available_icu_beds
    hosp_engine.reserve_capacity(target, emg)
    assert target.available_beds == orig_beds - 2
    assert target.available_icu_beds == orig_icu - 2

    hosp_engine.release_capacity(target, emg)
    assert target.available_beds == orig_beds
    assert target.available_icu_beds == orig_icu

    # Over-reserving raises AllocationError
    small_hosp = Hospital(
        "H_TINY", "Tiny", "N_FARMGATE", "Tejgaon", 23.75, 90.38,
        total_beds=5, available_beds=1, total_icu_beds=2, available_icu_beds=1,
        supported_capabilities=frozenset({HospitalCapability.CARDIAC}),
    )
    with pytest.raises(AllocationError):
        hosp_engine.reserve_capacity(small_hosp, emg)
