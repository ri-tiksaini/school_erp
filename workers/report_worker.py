"""Background report worker orchestrating ReportCardService and ReportLab PDF builders."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from core.events import EventBus
from db.engine import ConnectionFactory
from models.user import User
from printing.builders.report_card_pdf import build_report_card_pdf
from services.report_card_service import ReportCardService

ProgressCallback = Callable[[int, str], None]


def generate_report_cards_batch(
    db_factory: ConnectionFactory,
    actor: User | None,
    *,
    exam_id: int,
    academic_year_id: int,
    section_id: int,
    output_dir: Path,
    school_name: str,
    bus: EventBus | None = None,
    on_progress: ProgressCallback | None = None,
) -> list[Path]:
    """Generate one ReportLab report-card PDF per student off the GUI thread."""
    service = ReportCardService(db_factory, bus)
    cards = service.prepare_section_cards(
        actor, exam_id=exam_id, academic_year_id=academic_year_id, section_id=section_id
    )

    target_dir = Path(output_dir)
    target_dir.mkdir(parents=True, exist_ok=True)
    generated: list[Path] = []
    total = len(cards)
    actor_name = actor.username if actor is not None else ""

    for idx, (res, rank) in enumerate(cards, start=1):
        safe_adm = res.admission_no.replace("/", "_")
        pdf_path = target_dir / f"report_card_{safe_adm}.pdf"
        build_report_card_pdf(
            pdf_path,
            school_name=school_name,
            result=res,
            rank=rank,
            generated_by=actor_name,
        )
        generated.append(pdf_path)
        if on_progress and total > 0:
            pct = int((idx / total) * 100)
            on_progress(pct, f"Generated {idx} / {total} report cards...")

    return generated
