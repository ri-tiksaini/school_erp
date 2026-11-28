"""Comprehensive CRUD/Delete verification tests across all School ERP modules."""

from __future__ import annotations

from pathlib import Path
import tempfile
import unittest

from config.settings import load_settings
from core.exceptions import ValidationError
from db.engine import ConnectionFactory
from db.migrator import run_migrations
from db.seed.seed_admin import DEFAULT_ADMIN_PASSWORD, DEFAULT_ADMIN_USERNAME, seed_admin
from models.enums import RoleCode
from models.fee import FeeHeadInput
from models.staff import StaffCreate
from models.student import StudentCreate
from models.user import UserCreate
from services.academic_setup_service import AcademicSetupService
from services.auth_service import AuthService
from services.backup_service import BackupService
from services.calendar_service import CalendarService
from services.exam_service import ExamService
from services.fee_service import FeeService
from services.health_service import HealthService
from services.inventory_service import InventoryService
from services.leave_service import LeaveService
from services.library_service import LibraryService
from services.notice_service import NoticeService
from services.staff_service import StaffService
from services.student_service import StudentService
from services.transport_service import TransportService
from services.user_service import UserService


class TestFullCrudDeleteCoverage(unittest.TestCase):
    def test_all_module_delete_and_edit_operations(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg = load_settings(base_dir=Path(tmp))
            db = ConnectionFactory(cfg.db_path)
            run_migrations(db)
            seed_admin(db)
            admin = AuthService(db).authenticate(DEFAULT_ADMIN_USERNAME, DEFAULT_ADMIN_PASSWORD)

            # 1. Academics: year, class, section, subject delete
            acad = AcademicSetupService(db)
            ay = acad.create_academic_year(admin, name="2026-27", start_date="2026-04-01", end_date="2027-03-31", is_current=True)
            cls = acad.create_class(admin, name="Class 1", grade_order=1)
            sec = acad.create_section(admin, class_id=cls.id, name="A")
            subj = acad.create_subject(admin, code="ENG", name="English")
            acad.delete_section(admin, sec.id)
            acad.delete_subject(admin, subj.id)

            # 2. Student delete
            students = StudentService(db, files_dir=cfg.files_dir)
            st = students.create(
                admin,
                StudentCreate(
                    admission_no="DEL-001",
                    first_name="Temp",
                    last_name="Student",
                    dob="2015-01-01",
                    gender="M",
                    admission_date="2026-04-01",
                ),
            )
            # 3. Health record add + list_all + delete
            health = HealthService(db)
            hid = health.add_record(admin, student_id=st.id, record_type="CHECKUP", summary="Mild fever")
            all_h = health.list_all(admin)
            self.assertEqual(len(all_h), 1)
            self.assertEqual(all_h[0]["summary"], "Mild fever")
            health.delete_record(admin, hid)
            self.assertEqual(len(health.list_all(admin)), 0)
            students.delete(admin, st.id)

            # 4. Staff update, deactivate, delete
            staff_svc = StaffService(db, files_dir=cfg.files_dir)
            sf = staff_svc.create(
                admin,
                StaffCreate(
                    full_name="Old Name",
                    designation="Teacher",
                    department="Science",
                    phone="9999999999",
                    email="old@school.local",
                    joining_date="2026-04-01",
                ),
            )
            sf2 = staff_svc.update(
                admin, sf.id, full_name="New Name", designation="Senior Teacher", department="Science", phone="8888888888", email="new@school.local"
            )
            self.assertEqual(sf2.full_name, "New Name")
            # Leave request apply + delete
            leave_svc = LeaveService(db)
            lr_id = leave_svc.apply_leave(admin, staff_id=sf.id, leave_type="CL", start_date="2026-05-01", end_date="2026-05-01", reason="Personal")
            leave_svc.delete_request(admin, lr_id)
            staff_svc.deactivate(admin, sf.id)
            staff_svc.delete(admin, sf.id)

            # 5. Exam delete
            exam_svc = ExamService(db)
            ex = exam_svc.create_exam(admin, academic_year_id=ay.id, name="Unit 1", term="Term 1")
            exam_svc.delete_exam(admin, ex.id)

            # 6. Fee structure delete
            fee_svc = FeeService(db)
            fs = fee_svc.build_structure(
                admin, academic_year_id=ay.id, class_id=cls.id, name="Temp Structure", components=[FeeHeadInput(head_name="Tuition", amount_paise=100000, due_date="2026-04-10")]
            )
            fee_svc.delete_structure(admin, fs.id)

            # 7. Library book delete
            lib_svc = LibraryService(db)
            bk = lib_svc.add_book(admin, isbn="978-0-0000-0001-1", title="Temp Book", author="Author", total_copies=2)
            lib_svc.delete_book(admin, bk.id)

            # 8. Transport route delete
            tr_svc = TransportService(db)
            rt = tr_svc.create_route(admin, route_code="R-TMP", name="Temp Route", vehicle_no="UP21-0001", driver_name="Driver", capacity=30)
            tr_svc.delete_route(admin, rt.id)

            # 9. Inventory item delete
            inv_svc = InventoryService(db)
            it = inv_svc.add_item(admin, item_code="TMP-1", name="Chalk Box", quantity=10, min_stock=2)
            inv_svc.delete_item(admin, it.id)

            # 10. Notice & Calendar event delete
            notice_svc = NoticeService(db)
            nt = notice_svc.publish(admin, title="Temp Notice", body="Hello", audience="ALL")
            notice_svc.delete_notice(admin, nt)
            cal_svc = CalendarService(db)
            ev_id = cal_svc.add_event(admin, academic_year_id=ay.id, title="Holiday", event_type="HOLIDAY", start_date="2026-08-15")
            cal_svc.delete_event(admin, ev_id)

            # 11. User delete (self-delete blocked, unused user allowed)
            user_svc = UserService(db)
            with self.assertRaises(ValidationError):
                user_svc.delete_user(admin, admin.id)
            u2 = user_svc.create_user(
                admin,
                UserCreate(username="tempclerk", full_name="Temp Clerk", password="TempUser@1234", role_code=RoleCode.CLERK),
            )
            user_svc.delete_user(admin, u2.id)

            # 12. Backup delete
            bk_svc = BackupService(db, files_dir=cfg.files_dir, backups_dir=cfg.backups_dir)
            meta = bk_svc.run_full(admin)
            bk_svc.delete_backup(admin, meta.path.name)
            self.assertEqual(len(bk_svc.list_backups()), 0)

            # Finally clean up class & year
            acad.delete_class(admin, cls.id)
            acad.delete_academic_year(admin, ay.id)


if __name__ == "__main__":
    unittest.main()
