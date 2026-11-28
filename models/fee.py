"""Integer-paise fee structure, ledger, and defaulter dataclasses."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True, slots=True)
class FeeHeadInput:
    """Component line item when defining a class fee structure."""

    head_name: str
    amount_paise: int
    due_date: str
    late_fee_per_day_paise: int = 0
    is_proratable: bool = True


@dataclass(frozen=True, slots=True)
class FeeHead:
    """Persisted fee component inside a FeeStructure."""

    id: int
    structure_id: int
    head_name: str
    amount_paise: int
    due_date: str
    late_fee_per_day_paise: int = 0
    is_proratable: bool = True


@dataclass(frozen=True, slots=True)
class FeeStructure:
    """Class-level fee template for an academic year."""

    id: int
    academic_year_id: int
    class_id: int
    name: str
    heads: tuple[FeeHead, ...] = field(default_factory=tuple)


@dataclass(frozen=True, slots=True)
class FeeLedgerRow:
    """Single student fee head row in integer paise."""

    id: int
    student_id: int
    academic_year_id: int
    head_id: int | None
    head_name: str
    due_date: str
    billed_paise: int
    concession_paise: int
    paid_paise: int
    late_fee_per_day_paise: int = 0
    is_proratable: bool = True
    late_fee_applied_date: str | None = None

    @property
    def balance_paise(self) -> int:
        return self.billed_paise - self.concession_paise - self.paid_paise


@dataclass(frozen=True, slots=True)
class FeeLedger:
    """Complete student fee statement satisfying billed = net_paid + concession + balance - credit."""

    student_id: int
    academic_year_id: int
    rows: tuple[FeeLedgerRow, ...]
    total_billed_paise: int
    total_concession_paise: int
    total_paid_on_heads_paise: int
    total_balance_paise: int
    credit_balance_paise: int
    net_cash_collected_paise: int


@dataclass(frozen=True, slots=True)
class FeeDefaulter:
    """Student with outstanding balance >= min_balance as of a target date."""

    student_id: int
    admission_no: str
    full_name: str
    section_label: str
    due_paise: int
