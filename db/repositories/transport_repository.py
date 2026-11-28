"""SQLite repository for bus routes, stops, and capacity-checked student assignments."""

from __future__ import annotations

import sqlite3

from db.repositories.base_repository import utc_now_iso
from models.transport import BusRoute, BusStop


class TransportRepository:
    def insert_route(
        self,
        conn: sqlite3.Connection,
        *,
        route_code: str,
        name: str,
        vehicle_no: str,
        driver_name: str,
        driver_phone: str,
        capacity: int,
        monthly_fee_paise: int,
    ) -> int:
        cur = conn.execute(
            """
            INSERT INTO transport_routes (
                route_code, name, vehicle_no, driver_name, driver_phone,
                capacity, monthly_fee_paise, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?);
            """,
            (route_code, name, vehicle_no, driver_name, driver_phone, capacity, monthly_fee_paise, utc_now_iso()),
        )
        return int(cur.lastrowid)

    def get_route(self, conn: sqlite3.Connection, route_id: int) -> BusRoute | None:
        r = conn.execute("SELECT * FROM transport_routes WHERE id = ?;", (route_id,)).fetchone()
        if r is None:
            return None
        return BusRoute(
            id=int(r["id"]),
            route_code=str(r["route_code"]),
            name=str(r["name"]),
            vehicle_no=str(r["vehicle_no"]),
            driver_name=str(r["driver_name"]),
            driver_phone=str(r["driver_phone"]),
            capacity=int(r["capacity"]),
            monthly_fee_paise=int(r["monthly_fee_paise"]),
        )

    def count_assigned(
        self, conn: sqlite3.Connection, *, academic_year_id: int, route_id: int
    ) -> int:
        row = conn.execute(
            """
            SELECT COUNT(*) AS cnt
            FROM transport_assignments
            WHERE academic_year_id = ? AND route_id = ? AND status = 'ACTIVE';
            """,
            (academic_year_id, route_id),
        ).fetchone()
        return int(row["cnt"])

    def list_routes(self, conn: sqlite3.Connection, *, academic_year_id: int | None = None) -> list[BusRoute]:
        rows = conn.execute("SELECT * FROM transport_routes ORDER BY route_code ASC;").fetchall()
        result: list[BusRoute] = []
        for r in rows:
            cnt = (
                self.count_assigned(conn, academic_year_id=academic_year_id, route_id=int(r["id"]))
                if academic_year_id is not None
                else 0
            )
            result.append(
                BusRoute(
                    id=int(r["id"]),
                    route_code=str(r["route_code"]),
                    name=str(r["name"]),
                    vehicle_no=str(r["vehicle_no"]),
                    driver_name=str(r["driver_name"]),
                    driver_phone=str(r["driver_phone"]),
                    capacity=int(r["capacity"]),
                    monthly_fee_paise=int(r["monthly_fee_paise"]),
                    assigned_count=cnt,
                )
            )
        return result

    def insert_stop(
        self, conn: sqlite3.Connection, *, route_id: int, stop_name: str, stop_order: int, pickup_time: str
    ) -> BusStop:
        cur = conn.execute(
            """
            INSERT INTO transport_stops (route_id, stop_name, stop_order, pickup_time)
            VALUES (?, ?, ?, ?);
            """,
            (route_id, stop_name, stop_order, pickup_time),
        )
        return BusStop(int(cur.lastrowid), route_id, stop_name, stop_order, pickup_time)

    def insert_assignment(
        self,
        conn: sqlite3.Connection,
        *,
        academic_year_id: int,
        student_id: int,
        route_id: int,
        stop_id: int | None,
        assigned_on: str,
    ) -> int:
        cur = conn.execute(
            """
            INSERT INTO transport_assignments (
                academic_year_id, student_id, route_id, stop_id, status, assigned_on, created_at
            )
            VALUES (?, ?, ?, ?, 'ACTIVE', ?, ?);
            """,
            (academic_year_id, student_id, route_id, stop_id, assigned_on, utc_now_iso()),
        )
        return int(cur.lastrowid)
    def delete_route(self, conn: sqlite3.Connection, route_id: int) -> bool:
        conn.execute("DELETE FROM transport_stops WHERE route_id = ?;", (route_id,))
        cur = conn.execute("DELETE FROM transport_routes WHERE id = ?;", (route_id,))
        return cur.rowcount > 0
