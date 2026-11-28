"""Encrypted VACUUM INTO backup, USB export, SHA-256 verification, and safe restore service."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
import shutil
import sqlite3
import tempfile
import zipfile

from core.events import EventBus
from core.exceptions import PermissionDenied, ValidationError
from core.permissions import Perm, require
from db.engine import ConnectionFactory
from db.repositories.settings_repository import SettingsRepository
from db.transaction import transaction
from models.user import User
from security.encryption import decrypt_bytes, encrypt_bytes
from security.integrity import sha256_file, verify_sha256
from security.key_manager import KeyManager
from services.audit_service import AuditService


@dataclass(frozen=True, slots=True)
class BackupFile:
    path: Path
    checksum_path: Path
    sha256: str
    size_bytes: int
    label: str
    created_at: str


class BackupService:
    """Creates AES-256-GCM encrypted SQLite VACUUM INTO + files/ archives and verifies restores."""

    def __init__(
        self,
        db_factory: ConnectionFactory,
        *,
        files_dir: Path,
        backups_dir: Path,
        bus: EventBus | None = None,
        key_manager: KeyManager | None = None,
    ) -> None:
        self._db_factory = db_factory
        self._files_dir = Path(files_dir)
        self._backups_dir = Path(backups_dir)
        self._bus = bus
        self._key_manager = key_manager or KeyManager()
        self._repo = SettingsRepository()
        self._audit = AuditService(db_factory, bus)

    def _guard(self, actor: User | None) -> User:
        try:
            require(actor, Perm.BACKUP_RUN)
        except PermissionDenied:
            self._audit.record_denial(
                actor=actor, permission=Perm.BACKUP_RUN, entity_type="backup"
            )
            raise
        assert actor is not None
        return actor

    def run_full(
        self,
        actor: User | None,
        *,
        label: str = "manual",
        destination_dir: Path | None = None,
        skip_auth: bool = False,
    ) -> BackupFile:
        """Snapshot SQLite via VACUUM INTO, zip with files/, encrypt with AES-256-GCM, and write SHA-256."""
        authed = None if skip_auth else self._guard(actor)
        target_dir = Path(destination_dir or self._backups_dir)
        target_dir.mkdir(parents=True, exist_ok=True)

        now_dt = datetime.now(timezone.utc)
        stamp = now_dt.strftime("%Y%m%dT%H%M%SZ")
        safe_label = "".join(ch for ch in label if ch.isalnum() or ch in ("-", "_")) or "backup"
        out_path = target_dir / f"school_erp_{safe_label}_{stamp}.erpbackup"
        checksum_path = target_dir / f"{out_path.name}.sha256"

        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            snap_db = tmp_dir / "school.db"
            raw_zip = tmp_dir / "bundle.zip"

            conn = self._db_factory.open()
            try:
                self._repo.vacuum_into(conn, str(snap_db))
            finally:
                conn.close()

            with zipfile.ZipFile(raw_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
                zf.write(snap_db, "school.db")
                if self._files_dir.exists():
                    for fpath in sorted(self._files_dir.rglob("*")):
                        if fpath.is_file():
                            zf.write(fpath, Path("files") / fpath.relative_to(self._files_dir))

            key = self._key_manager.get_master_key()
            encrypted = encrypt_bytes(raw_zip.read_bytes(), key)
            out_path.write_bytes(encrypted)

        digest = sha256_file(out_path)
        checksum_path.write_text(f"{digest}  {out_path.name}\n", encoding="utf-8")
        size_bytes = out_path.stat().st_size

        if self._db_factory.db_path.exists():
            with transaction(self._db_factory, self._bus) as tx:
                self._repo.record_backup(
                    tx.conn,
                    filename=out_path.name,
                    sha256=digest,
                    size_bytes=size_bytes,
                    label=safe_label,
                    user_id=authed.id if authed else None,
                )
                self._audit.record_in_tx(
                    tx,
                    user_id=authed.id if authed else None,
                    action="BACKUP_CREATED",
                    entity_type="backup",
                    entity_id=out_path.name,
                    after={"sha256": digest, "size_bytes": size_bytes, "label": safe_label},
                )

        return BackupFile(
            path=out_path,
            checksum_path=checksum_path,
            sha256=digest,
            size_bytes=size_bytes,
            label=safe_label,
            created_at=now_dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
        )

    def run_if_overdue(self, *, max_age_hours: int = 24) -> BackupFile | None:
        """Create an automatic startup/shutdown backup when no backup exists within max_age_hours."""
        self._backups_dir.mkdir(parents=True, exist_ok=True)
        existing = sorted(self._backups_dir.glob("*.erpbackup"), key=lambda p: p.stat().st_mtime, reverse=True)
        if existing:
            age = datetime.now(timezone.utc) - datetime.fromtimestamp(existing[0].stat().st_mtime, tz=timezone.utc)
            if age < timedelta(hours=max_age_hours):
                return None
        return self.run_full(None, label="auto", skip_auth=True)

    def export_to_external(self, actor: User | None, *, backup_path: Path, usb_dir: Path) -> Path:
        """Copy an encrypted backup and its SHA-256 sidecar to a USB/external folder and verify."""
        self._guard(actor)
        src = Path(backup_path)
        dst_dir = Path(usb_dir)
        dst_dir.mkdir(parents=True, exist_ok=True)
        dst = dst_dir / src.name
        shutil.copy2(src, dst)

        expected = sha256_file(src)
        if not verify_sha256(dst, expected):
            raise ValidationError("USB copy checksum verification failed.")
        (dst_dir / f"{src.name}.sha256").write_text(f"{expected}  {src.name}\n", encoding="utf-8")
        return dst

    def verify(self, backup_path: Path) -> bool:
        """Verify SHA-256 sidecar, AES-256-GCM authenticity, zip integrity, and SQLite PRAGMA integrity_check."""
        target = Path(backup_path)
        if not target.exists():
            return False

        sidecar = target.parent / f"{target.name}.sha256"
        if sidecar.exists():
            expected_hex = sidecar.read_text(encoding="utf-8").strip().split()[0]
            if not verify_sha256(target, expected_hex):
                return False

        try:
            key = self._key_manager.get_master_key()
            raw_zip_bytes = decrypt_bytes(target.read_bytes(), key)
            with tempfile.TemporaryDirectory() as tmp:
                tmp_dir = Path(tmp)
                zip_path = tmp_dir / "verify.zip"
                zip_path.write_bytes(raw_zip_bytes)
                with zipfile.ZipFile(zip_path, "r") as zf:
                    if "school.db" not in zf.namelist():
                        return False
                    zf.extract("school.db", tmp_dir)

                conn = sqlite3.connect(str(tmp_dir / "school.db"))
                try:
                    check = conn.execute("PRAGMA integrity_check;").fetchone()[0]
                    if str(check).lower() != "ok":
                        return False
                    tables = {
                        r[0]
                        for r in conn.execute(
                            "SELECT name FROM sqlite_master WHERE type = 'table';"
                        ).fetchall()
                    }
                    return {"users", "roles", "audit_log"}.issubset(tables)
                finally:
                    conn.close()
        except Exception:
            return False

    def restore(self, actor: User | None, *, backup_path: Path, confirm_token: str) -> None:
        """Verify backup, take safety snapshot if live DB exists, restore DB + files, and verify integrity."""
        self._guard(actor)
        if confirm_token.strip() != "RESTORE":
            raise ValidationError("Type RESTORE to confirm replacing the live database.")

        target = Path(backup_path)
        if not self.verify(target):
            raise ValidationError("Backup verification failed; restore aborted without modifying live data.")

        if self._db_factory.db_path.exists():
            self.run_full(actor, label="pre_restore_safety")

        key = self._key_manager.get_master_key()
        raw_zip_bytes = decrypt_bytes(target.read_bytes(), key)

        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            zip_path = tmp_dir / "restore.zip"
            zip_path.write_bytes(raw_zip_bytes)
            with zipfile.ZipFile(zip_path, "r") as zf:
                zf.extractall(tmp_dir / "extracted")

            extracted = tmp_dir / "extracted"
            for suffix in ("", "-wal", "-shm"):
                p = Path(f"{self._db_factory.db_path}{suffix}")
                if p.exists():
                    p.unlink()

            self._db_factory.db_path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(extracted / "school.db", self._db_factory.db_path)

            if self._files_dir.exists():
                shutil.rmtree(self._files_dir)
            if (extracted / "files").exists():
                shutil.copytree(extracted / "files", self._files_dir)
            else:
                self._files_dir.mkdir(parents=True, exist_ok=True)

        conn = self._db_factory.open()
        try:
            check = conn.execute("PRAGMA integrity_check;").fetchone()[0]
            if str(check).lower() != "ok":
                raise RuntimeError(f"Restored database failed integrity_check: {check}")
        finally:
            conn.close()

    def list_backups(self) -> list[Path]:
        if not self._backups_dir.exists():
            return []
        return sorted(self._backups_dir.glob("*.erpbackup"), key=lambda p: p.stat().st_mtime, reverse=True)

    def prune(self, actor: User | None, *, retention_days: int = 90) -> int:
        self._guard(actor)
        cutoff = datetime.now(timezone.utc) - timedelta(days=max(1, retention_days))
        removed = 0
        for path in self.list_backups():
            mtime = datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc)
            if mtime < cutoff:
                path.unlink(missing_ok=True)
                (path.parent / f"{path.name}.sha256").unlink(missing_ok=True)
                removed += 1
        return removed
    def delete_backup(self, actor: User | None, filename: str) -> None:
        require(actor, Perm.BACKUP_RUN)
        target = (self._backups_dir / Path(filename).name).resolve()
        if target.parent != self._backups_dir.resolve() or not target.is_file():
            raise ValidationError("Backup file not found.")
        target.unlink()
        with transaction(self._db_factory, self._bus) as tx:
            self._audit.record_in_tx(
                tx,
                user_id=actor.id if actor else None,
                action="BACKUP_DELETED",
                entity_type="backup",
                entity_id=target.name,
            )
