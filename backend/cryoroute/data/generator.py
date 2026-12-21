"""Synthetic but realistic bulk-gas network for the North West and Yorkshire.

Everything about the *customers* is invented: names, tank sizes, consumption and telemetry.
The towns and their coordinates are real, and road distances come from OpenStreetMap
routing (see ``matrix.py``), so the travel geography is genuine.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from cryoroute.data.matrix import load_matrix
from cryoroute.domain.models import Customer, Depot, Network, Product, Tanker, VehicleClass

TOWNS: list[tuple[str, float, float]] = [
    ("Manchester", 53.4808, -2.2426), ("Salford", 53.4875, -2.2901), ("Bolton", 53.5769, -2.4282),
    ("Wigan", 53.5450, -2.6325), ("Warrington", 53.3900, -2.5970), ("St Helens", 53.4539, -2.7375),
    ("Liverpool", 53.4084, -2.9916), ("Birkenhead", 53.3934, -3.0148), ("Chester", 53.1934, -2.8931),
    ("Crewe", 53.0979, -2.4416), ("Stoke-on-Trent", 53.0027, -2.1794), ("Macclesfield", 53.2587, -2.1270),
    ("Stockport", 53.4106, -2.1575), ("Oldham", 53.5409, -2.1114), ("Rochdale", 53.6097, -2.1561),
    ("Bury", 53.5933, -2.2966), ("Blackburn", 53.7486, -2.4875), ("Preston", 53.7632, -2.7031),
    ("Blackpool", 53.8175, -3.0357), ("Lancaster", 54.0466, -2.8007), ("Burnley", 53.7893, -2.2405),
    ("Huddersfield", 53.6458, -1.7850), ("Halifax", 53.7260, -1.8630), ("Bradford", 53.7960, -1.7594),
    ("Leeds", 53.8008, -1.5491), ("Wakefield", 53.6830, -1.4977), ("Sheffield", 53.3811, -1.4701),
    ("Rotherham", 53.4326, -1.3635), ("Barnsley", 53.5526, -1.4797), ("Doncaster", 53.5228, -1.1285),
    ("Derby", 52.9225, -1.4746), ("Chesterfield", 53.2350, -1.4210), ("Runcorn", 53.3416, -2.7290),
    ("Widnes", 53.3610, -2.7330), ("Ellesmere Port", 53.2786, -2.9022), ("Northwich", 53.2587, -2.5184),
    ("Skelmersdale", 53.5500, -2.7760), ("Leyland", 53.6970, -2.6880), ("Kendal", 54.3280, -2.7460),
    ("Buxton", 53.2591, -1.9150), ("Glossop", 53.4430, -1.9490), ("Trafford Park", 53.4660, -2.3180),
    ("Speke", 53.3450, -2.8530), ("Knowsley", 53.4545, -2.8530), ("Middlewich", 53.1920, -2.4440),
    ("Nantwich", 53.0670, -2.5210), ("Altrincham", 53.3838, -2.3527), ("Ashton-under-Lyne", 53.4880, -2.0980),
    ("Wrexham", 53.0460, -2.9930), ("Harrogate", 53.9921, -1.5418),
]

DEPOTS = [
    ("W", "Depot W (synthetic site, Warrington area)", 53.4200, -2.5480),
    ("E", "Depot E (synthetic site, Wakefield area)", 53.6600, -1.4400),
]


@dataclass(frozen=True)
class SectorProfile:
    name: str
    products: tuple[Product, ...]
    cap_range: tuple[float, float]
    days_cover: tuple[float, float]
    weekend_factor: float
    access: tuple[int, int]
    rigid_share: float
    priority: str = "standard"


SECTORS = [
    SectorProfile("Hospital", (Product.LOX,), (6000, 18000), (6, 11), 0.92, (0, 24 * 60), 0.6, "critical"),
    SectorProfile("Food processing", (Product.LIN,), (12000, 30000), (5, 9), 0.4, (6 * 60, 18 * 60), 0.2),
    SectorProfile("Metal fabrication", (Product.LAR, Product.LOX), (4000, 14000), (7, 14), 0.3,
                  (7 * 60, 16 * 60), 0.5),
    SectorProfile("Pharma and labs", (Product.LIN,), (3000, 9000), (8, 14), 0.6, (8 * 60, 17 * 60), 0.7),
    SectorProfile("Glass and water treatment", (Product.LOX,), (10000, 26000), (6, 10), 0.85,
                  (6 * 60, 20 * 60), 0.1),
]
SECTOR_WEIGHTS = [0.22, 0.26, 0.24, 0.14, 0.14]

HISTORY_DAYS = 56
NOISE_CV = 0.14


@dataclass
class Telemetry:
    """Daily consumption history (kg/day), most recent day last; index 0 is a Monday."""

    daily_kg: dict[str, list[float]]
    weekday_of_today: int  # 0 = Monday
    true_profile: dict[str, list[float]] | None = None  # hidden ground truth, used only by the twin


def _weekday_factors(weekend_factor: float) -> list[float]:
    raw = [1.0, 1.04, 1.02, 1.0, 0.96, weekend_factor, weekend_factor * 0.9]
    mean = sum(raw) / 7
    return [r / mean for r in raw]


def build_network(seed: int = 7, n_customers: int = 54) -> tuple[Network, Telemetry, dict[str, float]]:
    """Return the network, its telemetry history and each customer's true mean daily use."""
    rng = np.random.default_rng(seed)
    depots = [Depot(i, n, la, lo, node=k) for k, (i, n, la, lo) in enumerate(DEPOTS)]

    customers: list[Customer] = []
    history: dict[str, list[float]] = {}
    profiles: dict[str, list[float]] = {}
    true_rate: dict[str, float] = {}
    town_order = rng.permutation(len(TOWNS))
    for k in range(n_customers):
        town, lat, lon = TOWNS[int(town_order[k % len(TOWNS)])]
        # jitter so two sites in one town are not on top of each other (~2 km)
        lat += float(rng.normal(0, 0.012))
        lon += float(rng.normal(0, 0.018))
        sector = SECTORS[int(rng.choice(len(SECTORS), p=SECTOR_WEIGHTS))]
        product = sector.products[int(rng.integers(len(sector.products)))]
        cap = float(round(rng.uniform(*sector.cap_range), -2))
        cover = float(rng.uniform(*sector.days_cover))
        rate = cap * 0.72 / cover
        factors = _weekday_factors(sector.weekend_factor)
        days = [
            max(0.0, rate * factors[d % 7] * float(rng.normal(1.0, NOISE_CV))) for d in range(HISTORY_DAYS)
        ]
        safety = round(max(0.15 * cap, 1.5 * rate), -1)
        # stagger current levels so the planner sees a realistic spread of urgency
        level = float(rng.uniform(safety + 0.4 * rate, 0.86 * cap))
        cid = f"C{k + 1:02d}"
        customers.append(
            Customer(
                id=cid,
                name=f"{sector.name} site, {town}",
                sector=sector.name,
                town=town,
                lat=round(lat, 5),
                lon=round(lon, 5),
                node=len(depots) + k,
                product=product,
                capacity_kg=cap,
                safety_kg=float(safety),
                max_fill=0.9,
                level_kg=round(level, 0),
                open_min=sector.access[0],
                close_min=sector.access[1],
                max_vehicle=VehicleClass.RIGID if rng.random() < sector.rigid_share else VehicleClass.ARTIC,
                priority=sector.priority,
            )
        )
        history[cid] = [round(x, 1) for x in days]
        true_rate[cid] = rate
        profiles[cid] = factors

    tankers = [
        Tanker("W-LIN-1", "W", Product.LIN, 20000, VehicleClass.ARTIC),
        Tanker("W-LIN-2", "W", Product.LIN, 20000, VehicleClass.ARTIC),
        Tanker("W-LIN-R", "W", Product.LIN, 11000, VehicleClass.RIGID),
        Tanker("W-LOX-1", "W", Product.LOX, 20000, VehicleClass.ARTIC),
        Tanker("W-LOX-R", "W", Product.LOX, 10000, VehicleClass.RIGID),
        Tanker("W-LAR-1", "W", Product.LAR, 18000, VehicleClass.ARTIC),
        Tanker("E-LIN-1", "E", Product.LIN, 20000, VehicleClass.ARTIC),
        Tanker("E-LOX-1", "E", Product.LOX, 20000, VehicleClass.ARTIC),
        Tanker("E-LOX-R", "E", Product.LOX, 10000, VehicleClass.RIGID),
        Tanker("E-LAR-R", "E", Product.LAR, 10000, VehicleClass.RIGID),
    ]

    points = [(d.lat, d.lon) for d in depots] + [(c.lat, c.lon) for c in customers]
    dist, time, source = load_matrix(points)
    net = Network(depots, customers, tankers, dist, time, source)
    telemetry = Telemetry(history, weekday_of_today=HISTORY_DAYS % 7, true_profile=profiles)
    return net, telemetry, true_rate


def haversine_km(a: tuple[float, float], b: tuple[float, float]) -> float:
    lat1, lon1 = map(math.radians, a)
    lat2, lon2 = map(math.radians, b)
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 2 * 6371.0 * math.asin(math.sqrt(h))
