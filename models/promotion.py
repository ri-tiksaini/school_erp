"""Promotion dry-run preview and batch execution dataclasses."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class PromotionItemPreview:
    student_id: int
    admission_no: str
    full_name: str
    old_enrollment_id: int
    from_section_id: int
    from_section_label: str
    action: str  # "PROMOTED", "HELD_BACK", "GRADUATED"
    to_section_id: int | None
    to_section_label: str
    carry_forward_paise: int


@dataclass(frozen=True, slots=True)
class PromotionPlan:
    from_year_id: int
    to_year_id: int
    items: tuple[PromotionItemPreview, ...]
    promoted_count: int
    graduated_count: int
    held_back_count: int
    carry_forward_total_paise: int


@dataclass(frozen=True, slots=True)
class PromotionBatchResult:
    batch_id: int
    from_year_id: int
    to_year_id: int
    promoted_count: int
    graduated_count: int
    held_back_count: int
    carry_forward_total_paise: int
    executed_at: str
