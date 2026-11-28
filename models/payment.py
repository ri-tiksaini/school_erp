"""Receipt, allocation, and daily cashier DayBook dataclasses."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True, slots=True)
class ReceiptAllocation:
    """Amount applied to a single ledger head on a receipt."""

    ledger_id: int
    head_name: str
    amount_paise: int


@dataclass(frozen=True, slots=True)
class Receipt:
    """Immutable payment, reversal, or refund voucher."""

    id: int
    receipt_no: str
    student_id: int
    academic_year_id: int
    amount_paise: int
    credit_delta_paise: int
    mode: str
    reference_no: str
    entry_type: str
    reversed_payment_id: int | None
    reason: str | None
    collected_by_user_id: int
    collected_at: str
    allocations: tuple[ReceiptAllocation, ...] = field(default_factory=tuple)


@dataclass(frozen=True, slots=True)
class DayBook:
    """Cashier closing summary grouped by payment mode for a calendar date."""

    date: str
    by_mode_paise: dict[str, int]
    total_net_paise: int
    receipt_count: int
