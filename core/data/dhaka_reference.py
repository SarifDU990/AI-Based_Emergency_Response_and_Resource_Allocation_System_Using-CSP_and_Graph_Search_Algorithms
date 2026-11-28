"""Curated synthetic Dhaka road topology, stations, and hospitals (simulation model only).

IMPORTANT: Coordinates reflect approximate public zone centroids in Dhaka City for
graph topology plausibility. Road classes, capacities, hospital bed counts, and
station placements are synthetic simulation parameters, NOT real municipal statistics.
"""

from core.models import (
    HospitalCapability,
    NodeType,
    RoadClass,
    RoadNode,
    StationType,
)

# (node_id, name, zone, lat, lon, node_type)
DHAKA_SYNTHETIC_NODES: tuple[tuple[str, str, str, float, float, NodeType], ...] = (
    ("N_UTTARA", "Uttara Sector 7", "Uttara", 23.8680, 90.3980, NodeType.INTERSECTION),
    ("N_AIRPORT", "Hazrat Shahjalal Airport Gate", "Airport", 23.8510, 90.4090, NodeType.INTERSECTION),
    ("N_KURMITOLA", "Kurmitola Medical Junction", "Cantonment", 23.8190, 90.4110, NodeType.HOSPITAL),
    ("N_MIRPUR12", "Mirpur 12 Bus Stand", "Mirpur", 23.8280, 90.3640, NodeType.RESCUE_HUB),
    ("N_MIRPUR10", "Mirpur 10 Circle", "Mirpur", 23.8069, 90.3687, NodeType.FIRE_STATION),
    ("N_MIRPUR1", "Mirpur 1 Sony Square", "Mirpur", 23.7956, 90.3537, NodeType.INTERSECTION),
    ("N_BANANI", "Banani Chairman Bari", "Banani", 23.7937, 90.4066, NodeType.INTERSECTION),
    ("N_GULSHAN2", "Gulshan 2 Circle", "Gulshan", 23.7949, 90.4143, NodeType.INTERSECTION),
    ("N_GULSHAN1", "Gulshan 1 Shooting Club", "Gulshan", 23.7808, 90.4161, NodeType.HOSPITAL),
    ("N_BASHUNDHARA", "Bashundhara Gate", "Badda", 23.8135, 90.4242, NodeType.HOSPITAL),
    ("N_MOHAKHALI", "Mohakhali Flyover", "Mohakhali", 23.7781, 90.3985, NodeType.AMBULANCE_DEPOT),
    ("N_BADDA", "Badda Link Road", "Badda", 23.7805, 90.4265, NodeType.INTERSECTION),
    ("N_TEJGAON", "Tejgaon Industrial Area", "Tejgaon", 23.7638, 90.3992, NodeType.FIRE_STATION),
    ("N_FARMGATE", "Farmgate Overbridge", "Tejgaon", 23.7561, 90.3872, NodeType.INTERSECTION),
    ("N_MOHAMMADPUR", "Mohammadpur Town Hall", "Mohammadpur", 23.7654, 90.3627, NodeType.INTERSECTION),
    ("N_SHYAMOLI", "Shyamoli Square", "Mohammadpur", 23.7745, 90.3653, NodeType.HOSPITAL),
    ("N_DHANMONDI", "Dhanmondi 27", "Dhanmondi", 23.7512, 90.3745, NodeType.INTERSECTION),
    ("N_PANTHAPATH", "Panthapath Square", "Dhanmondi", 23.7529, 90.3818, NodeType.HOSPITAL),
    ("N_RAMPURA", "Rampura Bridge", "Rampura", 23.7623, 90.4209, NodeType.INTERSECTION),
    ("N_MOGHBAZAR", "Moghbazar Mor", "Ramna", 23.7494, 90.4032, NodeType.INTERSECTION),
    ("N_SHAHBAGH", "Shahbagh Intersection", "Shahbagh", 23.7389, 90.3958, NodeType.HOSPITAL),
    ("N_CHANKHARPUL", "Chankharpul / DMCH Gate", "Old Dhaka", 23.7259, 90.3976, NodeType.HOSPITAL),
    ("N_MOTIJHEEL", "Motijheel Shapla Chattar", "Motijheel", 23.7330, 90.4172, NodeType.AMBULANCE_DEPOT),
    ("N_KHILGAON", "Khilgaon Flyover", "Khilgaon", 23.7490, 90.4258, NodeType.INTERSECTION),
    ("N_MUGDA", "Mugda Medical Junction", "Mugda", 23.7324, 90.4310, NodeType.HOSPITAL),
    ("N_JATRABARI", "Jatrabari Intersection", "Jatrabari", 23.7104, 90.4349, NodeType.RESCUE_HUB),
    ("N_LALBAGH", "Lalbagh Fort Gate", "Old Dhaka", 23.7189, 90.3881, NodeType.INTERSECTION),
    ("N_SADARGHAT", "Sadarghat Terminal", "Old Dhaka", 23.7086, 90.4098, NodeType.INTERSECTION),
)

# (u, v, road_class, bidirectional, tortuosity_multiplier)
DHAKA_SYNTHETIC_LINKS: tuple[tuple[str, str, RoadClass, bool, float], ...] = (
    ("N_UTTARA", "N_AIRPORT", RoadClass.HIGHWAY, True, 1.15),
    ("N_AIRPORT", "N_KURMITOLA", RoadClass.HIGHWAY, True, 1.15),
    ("N_KURMITOLA", "N_BANANI", RoadClass.HIGHWAY, True, 1.18),
    ("N_KURMITOLA", "N_BASHUNDHARA", RoadClass.ARTERIAL, True, 1.25),
    ("N_MIRPUR12", "N_MIRPUR10", RoadClass.ARTERIAL, True, 1.20),
    ("N_MIRPUR10", "N_MIRPUR1", RoadClass.ARTERIAL, True, 1.25),
    ("N_MIRPUR10", "N_BANANI", RoadClass.ARTERIAL, True, 1.30),
    ("N_MIRPUR1", "N_SHYAMOLI", RoadClass.ARTERIAL, True, 1.22),
    ("N_BANANI", "N_GULSHAN2", RoadClass.ARTERIAL, True, 1.15),
    ("N_BANANI", "N_MOHAKHALI", RoadClass.HIGHWAY, True, 1.15),
    ("N_GULSHAN2", "N_BASHUNDHARA", RoadClass.ARTERIAL, True, 1.22),
    ("N_GULSHAN2", "N_GULSHAN1", RoadClass.ARTERIAL, True, 1.18),
    ("N_GULSHAN1", "N_BADDA", RoadClass.COLLECTOR, True, 1.20),
    ("N_GULSHAN1", "N_MOHAKHALI", RoadClass.ARTERIAL, True, 1.20),
    ("N_MOHAKHALI", "N_TEJGAON", RoadClass.ARTERIAL, True, 1.22),
    ("N_MOHAKHALI", "N_FARMGATE", RoadClass.HIGHWAY, True, 1.18),
    ("N_BADDA", "N_RAMPURA", RoadClass.ARTERIAL, True, 1.20),
    ("N_TEJGAON", "N_MOGHBAZAR", RoadClass.ARTERIAL, True, 1.25),
    ("N_TEJGAON", "N_FARMGATE", RoadClass.COLLECTOR, True, 1.22),
    ("N_FARMGATE", "N_PANTHAPATH", RoadClass.ARTERIAL, True, 1.15),
    ("N_FARMGATE", "N_SHAHBAGH", RoadClass.HIGHWAY, True, 1.20),
    ("N_SHYAMOLI", "N_MOHAMMADPUR", RoadClass.COLLECTOR, True, 1.22),
    ("N_SHYAMOLI", "N_FARMGATE", RoadClass.ARTERIAL, True, 1.24),
    ("N_MOHAMMADPUR", "N_DHANMONDI", RoadClass.ARTERIAL, True, 1.22),
    ("N_DHANMONDI", "N_PANTHAPATH", RoadClass.COLLECTOR, True, 1.18),
    ("N_DHANMONDI", "N_LALBAGH", RoadClass.COLLECTOR, True, 1.30),
    ("N_PANTHAPATH", "N_SHAHBAGH", RoadClass.ARTERIAL, True, 1.18),
    ("N_RAMPURA", "N_KHILGAON", RoadClass.ARTERIAL, True, 1.22),
    ("N_RAMPURA", "N_MOGHBAZAR", RoadClass.ARTERIAL, True, 1.28),
    ("N_MOGHBAZAR", "N_SHAHBAGH", RoadClass.ARTERIAL, True, 1.20),
    ("N_MOGHBAZAR", "N_MOTIJHEEL", RoadClass.ARTERIAL, True, 1.25),
    ("N_SHAHBAGH", "N_CHANKHARPUL", RoadClass.ARTERIAL, True, 1.18),
    ("N_SHAHBAGH", "N_MOTIJHEEL", RoadClass.ARTERIAL, True, 1.22),
    ("N_CHANKHARPUL", "N_LALBAGH", RoadClass.LOCAL, True, 1.25),
    ("N_CHANKHARPUL", "N_SADARGHAT", RoadClass.COLLECTOR, True, 1.28),
    ("N_MOTIJHEEL", "N_KHILGAON", RoadClass.ARTERIAL, True, 1.24),
    ("N_MOTIJHEEL", "N_MUGDA", RoadClass.ARTERIAL, True, 1.22),
    ("N_MOTIJHEEL", "N_JATRABARI", RoadClass.HIGHWAY, True, 1.20),
    ("N_KHILGAON", "N_MUGDA", RoadClass.COLLECTOR, True, 1.20),
    ("N_MUGDA", "N_JATRABARI", RoadClass.ARTERIAL, True, 1.20),
    ("N_JATRABARI", "N_SADARGHAT", RoadClass.ARTERIAL, True, 1.30),
    ("N_LALBAGH", "N_SADARGHAT", RoadClass.LOCAL, False, 1.25),
)

# (station_id, name, station_type, node_id, capacity)
DHAKA_SYNTHETIC_STATIONS: tuple[tuple[str, str, StationType, str, int], ...] = (
    ("STN_MOHAKHALI", "Mohakhali Central Ambulance Depot (Synthetic)", StationType.AMBULANCE_DEPOT, "N_MOHAKHALI", 12),
    ("STN_MOTIJHEEL", "Motijheel South Dispatch Depot (Synthetic)", StationType.AMBULANCE_DEPOT, "N_MOTIJHEEL", 10),
    ("STN_TEJGAON", "Tejgaon Fire & Emergency Station (Synthetic)", StationType.FIRE_STATION, "N_TEJGAON", 8),
    ("STN_MIRPUR10", "Mirpur 10 Fire Station (Synthetic)", StationType.FIRE_STATION, "N_MIRPUR10", 8),
    ("STN_MIRPUR12", "Mirpur 12 Heavy Rescue Hub (Synthetic)", StationType.RESCUE_HUB, "N_MIRPUR12", 12),
    ("STN_JATRABARI", "Jatrabari Rapid Rescue Hub (Synthetic)", StationType.RESCUE_HUB, "N_JATRABARI", 12),
)

# (hospital_id, name, node_id, total_beds, available_beds, total_icu, available_icu, caps, trauma_level)
DHAKA_SYNTHETIC_HOSPITALS: tuple[
    tuple[str, str, str, int, int, int, int, frozenset[HospitalCapability], int], ...
] = (
    (
        "HOSP_DMCH",
        "Dhaka Medical College Hospital (Synthetic Model)",
        "N_CHANKHARPUL",
        200,
        45,
        24,
        6,
        frozenset({
            HospitalCapability.TRAUMA,
            HospitalCapability.ICU,
            HospitalCapability.BURN,
            HospitalCapability.GENERAL_EMERGENCY,
        }),
        1,
    ),
    (
        "HOSP_BSMMU",
        "BSMMU Emergency Center (Synthetic Model)",
        "N_SHAHBAGH",
        150,
        35,
        20,
        5,
        frozenset({
            HospitalCapability.CARDIAC,
            HospitalCapability.ICU,
            HospitalCapability.GENERAL_EMERGENCY,
            HospitalCapability.PEDIATRIC,
        }),
        1,
    ),
    (
        "HOSP_KURMITOLA",
        "Kurmitola General Hospital (Synthetic Model)",
        "N_KURMITOLA",
        140,
        40,
        16,
        5,
        frozenset({
            HospitalCapability.TRAUMA,
            HospitalCapability.ICU,
            HospitalCapability.GENERAL_EMERGENCY,
        }),
        2,
    ),
    (
        "HOSP_PANTHAPATH",
        "Panthapath Trauma & Care Hospital (Synthetic Model)",
        "N_PANTHAPATH",
        110,
        28,
        18,
        4,
        frozenset({
            HospitalCapability.TRAUMA,
            HospitalCapability.CARDIAC,
            HospitalCapability.ICU,
            HospitalCapability.GENERAL_EMERGENCY,
        }),
        1,
    ),
    (
        "HOSP_GULSHAN",
        "Gulshan Specialty Medical (Synthetic Model)",
        "N_GULSHAN1",
        100,
        25,
        15,
        4,
        frozenset({
            HospitalCapability.CARDIAC,
            HospitalCapability.ICU,
            HospitalCapability.GENERAL_EMERGENCY,
        }),
        2,
    ),
    (
        "HOSP_BASHUNDHARA",
        "Bashundhara Regional Medical (Synthetic Model)",
        "N_BASHUNDHARA",
        120,
        32,
        18,
        5,
        frozenset({
            HospitalCapability.TRAUMA,
            HospitalCapability.ICU,
            HospitalCapability.BURN,
            HospitalCapability.GENERAL_EMERGENCY,
        }),
        1,
    ),
    (
        "HOSP_SHYAMOLI",
        "Shyamoli Emergency & Neuro Hospital (Synthetic Model)",
        "N_SHYAMOLI",
        110,
        30,
        12,
        3,
        frozenset({
            HospitalCapability.TRAUMA,
            HospitalCapability.GENERAL_EMERGENCY,
            HospitalCapability.PEDIATRIC,
        }),
        2,
    ),
    (
        "HOSP_MUGDA",
        "Mugda General Hospital (Synthetic Model)",
        "N_MUGDA",
        130,
        38,
        12,
        4,
        frozenset({
            HospitalCapability.GENERAL_EMERGENCY,
            HospitalCapability.ICU,
            HospitalCapability.TRAUMA,
        }),
        2,
    ),
)


def build_dhaka_nodes() -> list[RoadNode]:
    """Instantiate the curated synthetic Dhaka RoadNode list."""
    return [
        RoadNode(node_id=nid, name=name, zone=zone, lat=lat, lon=lon, node_type=ntype)
        for nid, name, zone, lat, lon, ntype in DHAKA_SYNTHETIC_NODES
    ]
