"""Phase 11 exit tests: 100 book issue/returns with fines, 800-student bus capacity enforcement, inventory."""

from __future__ import annotations

from pathlib import Path
import secrets
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.events import EventBus
from core.exceptions import ConflictError, ValidationError
from db.engine import ConnectionFactory
from db.migrator import run_migrations
from db.seed.seed_admin import DEFAULT_ADMIN_PASSWORD, DEFAULT_ADMIN_USERNAME, seed_admin
from security.key_manager import KeyManager
from services.academic_setup_service import AcademicSetupService
from services.auth_service import AuthService
from services.inventory_service import InventoryService
from services.library_service import LibraryService
from services.student_service import StudentService
from services.transport_service import TransportService


class TestPhase11OperationsExitCriteria(unittest.TestCase):
    """Verify 100 book loans + fines, 800-student bus route capacity limits, and inventory stock."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp_dir = Path(self._tmp.name)
        self.db_factory = ConnectionFactory(self.tmp_dir / "phase11.db")
        self.bus = EventBus()
        self.key_mgr = KeyManager(master_key=secrets.token_bytes(32))

        run_migrations(self.db_factory)
        seed_admin(self.db_factory)
        self.auth = AuthService(self.db_factory, self.bus)
        self.admin = self.auth.authenticate(DEFAULT_ADMIN_USERNAME, DEFAULT_ADMIN_PASSWORD)

        self.academics = AcademicSetupService(self.db_factory, self.bus)
        self.students = StudentService(
            self.db_factory, files_dir=self.tmp_dir / "files", bus=self.bus, key_manager=self.key_mgr
        )
        self.library = LibraryService(self.db_factory, self.bus)
        self.transport = TransportService(self.db_factory, self.bus)
        self.inventory = InventoryService(self.db_factory, self.bus)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_exit_100_books_issue_return_with_overdue_fines(self) -> None:
        self.students.bulk_create(
            self.admin, [{"first_name": f"Reader{i}", "last_name": "One"} for i in range(1, 101)]
        )
        all_students = self.students.list_students(self.admin)
        book = self.library.add_book(
            self.admin, title="NCERT Physics", total_copies=100, daily_fine_paise=500
        )

        loans = [
            self.library.issue_book(
                self.admin,
                book_id=book.id,
                student_id=s.id,
                issued_on="2026-10-01",
                loan_days=14,  # due 2026-10-15
            )
            for s in all_students
        ]
        # 101st issue must fail (0 available copies)
        with self.assertRaises(ConflictError):
            self.library.issue_book(self.admin, book_id=book.id, student_id=all_students[0].id)

        total_fines = 0
        for idx, loan in enumerate(loans):
            # Half returned 5 days late (2500 paise fine), half on time (0 fine)
            ret_date = "2026-10-20" if idx < 50 else "2026-10-15"
            closed = self.library.return_book(self.admin, loan_id=loan.id, returned_on=ret_date)
            total_fines += closed.fine_paise

        self.assertEqual(total_fines, 50 * 2500)
        books_after = self.library.list_books(self.admin)
        self.assertEqual(books_after[0].available_copies, 100)

    def test_exit_800_students_assigned_to_bus_routes_with_capacity_enforced(self) -> None:
        ay = self.academics.create_academic_year(
            self.admin, name="2026-27", start_date="2026-04-01", end_date="2027-03-31"
        )
        self.students.bulk_create(
            self.admin, [{"first_name": f"Rider{i}", "last_name": "Bus"} for i in range(1, 802)]
        )
        all_students = self.students.list_students(self.admin)

        routes = [
            self.transport.create_route(
                self.admin, route_code=f"BUS-{i:02d}", name=f"Route {i}", capacity=40
            )
            for i in range(1, 21)  # 20 buses x 40 seats = 800 seats
        ]
        for idx in range(800):
            route = routes[idx // 40]
            self.transport.assign_student(
                self.admin,
                academic_year_id=ay.id,
                student_id=all_students[idx].id,
                route_id=route.id,
            )

        # 801st student onto full BUS-01 must be rejected!
        with self.assertRaises(ConflictError):
            self.transport.assign_student(
                self.admin,
                academic_year_id=ay.id,
                student_id=all_students[800].id,
                route_id=routes[0].id,
            )

        summary = self.transport.list_routes(self.admin, academic_year_id=ay.id)
        self.assertEqual(sum(r.assigned_count for r in summary), 800)

    def test_inventory_stock_adjustments_and_low_stock_alert(self) -> None:
        item = self.inventory.add_item(
            self.admin, item_code="MRK-01", name="Whiteboard Markers", quantity=10, min_stock=4
        )
        updated = self.inventory.adjust_stock(
            self.admin, item_id=item.id, delta_qty=-7, reason="Issued to departments"
        )
        self.assertEqual(updated.quantity, 3)
        self.assertEqual([i.id for i in self.inventory.low_stock_items(self.admin)], [item.id])

        with self.assertRaises(ValidationError):
            self.inventory.adjust_stock(self.admin, item_id=item.id, delta_qty=-5, reason="Overdraw")


if __name__ == "__main__":
    unittest.main()
