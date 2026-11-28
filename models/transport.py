"""Transport route, stop, and student assignment dataclasses."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class BusRoute:
    id: int
    route_code: str
    name: str
    vehicle_no: str
    driver_name: str
    driver_phone: str
    capacity: int
    monthly_fee_paise: int
    assigned_count: int = 0


@dataclass(frozen=True, slots=True)
class BusStop:
    id: int
    route_id: int
    stop_name: str
    stop_order: int
    pickup_time: str = ""
