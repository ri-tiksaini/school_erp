"""Leave request, salary structure, payroll run, and immutable payslip models."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class LeaveRequest:
    """Staff leave application record."""

    id: int
    staff_id: int
    staff_name: str
    leave_type: str
    start_date: str
    end_date: str
    days_count: int
    is_paid: bool
    status: str
    reason: str = ""


@dataclass(frozen=True, slots=True)
class SalaryStructure:
    """Active monthly compensation components for a staff member in integer paise."""

    staff_id: int
    basic_paise: int
    allowances_paise: int
    deductions_paise: int


@dataclass(frozen=True, slots=True)
class Payslip:
    """Immutable monthly payslip snapshot guaranteeing identical historical reprints."""

    id: int
    payroll_run_id: int
    month: str
    staff_id: int
    employee_code: str
    full_name: str
    department: str
    designation: str
    basic_paise: int
    allowances_paise: int
    gross_paise: int
    fixed_deductions_paise: int
    unpaid_leave_days: int
    lop_deduction_paise: int
    net_paise: int
    created_at: str


@dataclass(frozen=True, slots=True)
class PayrollRun:
    """Summary of one completed monthly payroll run."""

    id: int
    month: str
    staff_count: int
    total_gross_paise: int
    total_deductions_paise: int
    total_net_paise: int
    created_at: str
