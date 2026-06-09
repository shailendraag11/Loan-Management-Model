"""
Interest Engine — implements custom month-counting and interest calculation.

Month counting rule:
  1 Jan → 1 Feb = 1 month  (day equal, no overshoot)
  1 Jan → 2 Feb = 2 months (day 2 > day 1, +1)
  5 Jun → 5 Dec = 6 months (day equal, no overshoot)
  5 Jun → 6 Dec = 7 months (day 6 > day 5, +1)

Formula: months = calendar_months + (1 if end.day > start.day else 0)

Interest methods:
  simple         — interest on working_principal every month, never compounds
  annual_compound — at every 12-month boundary, outstanding interest folds into principal

Principal repayments: reduce working_principal from the NEXT month onward.
Interest repayments:  reduce accrued_interest in the SAME month.
"""
from __future__ import annotations
import datetime
from decimal import Decimal, ROUND_HALF_UP
from dataclasses import dataclass, field
from typing import List, Optional


# ──────────────────────────────────────────────────────────────────────────────
# Month counting
# ──────────────────────────────────────────────────────────────────────────────

def months_between(start: datetime.date, end: datetime.date) -> int:
    """Custom month counter per the approved business rule."""
    if end <= start:
        return 0
    m = (end.year - start.year) * 12 + (end.month - start.month)
    if end.day > start.day:
        m += 1
    return max(0, m)


def month_start_date(loan_date: datetime.date, month_index: int) -> datetime.date:
    """Return the date that marks the start of month_index (1-based)."""
    # month 1 starts at loan_date, month 2 starts one calendar month later, etc.
    m = loan_date.month + (month_index - 1)
    y = loan_date.year + (m - 1) // 12
    m = ((m - 1) % 12) + 1
    # Clamp day to valid range for that month
    import calendar
    max_day = calendar.monthrange(y, m)[1]
    d = min(loan_date.day, max_day)
    return datetime.date(y, m, d)


# ──────────────────────────────────────────────────────────────────────────────
# Data structures
# ──────────────────────────────────────────────────────────────────────────────

@dataclass
class RateSegment:
    effective_from: datetime.date
    effective_to: Optional[datetime.date]
    rate: float          # percentage, e.g. 2.0 = 2% per month
    method: str          # "simple" or "annual_compound"


@dataclass
class TxRecord:
    date: datetime.date
    tx_type: str         # "principal_repayment" or "interest_repayment"
    amount: float
    tx_id: int = 0


@dataclass
class LoanSummary:
    principal: float
    principal_repaid: float
    interest_accrued: float
    interest_repaid: float
    outstanding_principal: float
    outstanding_interest: float
    total_balance: float
    months_elapsed: int
    suggest_closure: bool
    monthly_breakdown: List[dict] = field(default_factory=list)


# ──────────────────────────────────────────────────────────────────────────────
# Rate lookup
# ──────────────────────────────────────────────────────────────────────────────

def _rate_at(segments: List[RateSegment], date: datetime.date) -> Optional[RateSegment]:
    best = None
    for seg in sorted(segments, key=lambda s: s.effective_from):
        if seg.effective_from <= date:
            if seg.effective_to is None or date < seg.effective_to:
                best = seg
    return best


# ──────────────────────────────────────────────────────────────────────────────
# Core calculation engine
# ──────────────────────────────────────────────────────────────────────────────

def calculate_loan_summary(
    loan_date: datetime.date,
    principal: float,
    rate_segments: List[RateSegment],
    transactions: List[TxRecord],
    as_of: Optional[datetime.date] = None,
) -> LoanSummary:
    """
    Full recalculation from loan_date to as_of date.
    Walks month by month, applying transactions in chronological order.
    """
    if as_of is None:
        as_of = datetime.date.today()

    total_months = months_between(loan_date, as_of)

    # Sort non-deleted transactions by date, then by ID for determinism
    sorted_txns = sorted(transactions, key=lambda t: (t.date, t.tx_id))

    # State variables
    working_principal = Decimal(str(principal))
    accrued_interest = Decimal("0")
    principal_repaid = Decimal("0")
    interest_repaid = Decimal("0")
    monthly_breakdown = []

    # Assign each transaction to a month index
    # month_index 0 = before month 1 (same month as loan_date by our rule)
    # month_index 1 = first month, etc.
    def txn_month(txn: TxRecord) -> int:
        return months_between(loan_date, txn.date)

    for month_idx in range(1, total_months + 1):
        # ── Step A: Compound if annual_compound and completed a full year ──
        # Year boundary fires at start of month 13, 25, 37, ...
        if month_idx > 1 and (month_idx - 1) % 12 == 0:
            # Check if any segment in play uses annual_compound
            seg_check = _rate_at(rate_segments, month_start_date(loan_date, month_idx))
            if seg_check and seg_check.method == "annual_compound":
                working_principal = working_principal + accrued_interest
                working_principal = max(Decimal("0"), working_principal)
                accrued_interest = Decimal("0")

        # ── Step B: Apply principal repayments from PREVIOUS month ──
        for txn in sorted_txns:
            if txn.tx_type == "principal_repayment" and txn_month(txn) == month_idx - 1:
                amt = Decimal(str(txn.amount))
                reduction = min(amt, working_principal)
                working_principal -= reduction
                principal_repaid += reduction

        working_principal = max(Decimal("0"), working_principal)

        # ── Step C: Calculate interest for this month ──
        seg = _rate_at(rate_segments, month_start_date(loan_date, month_idx))
        if seg:
            rate_decimal = Decimal(str(seg.rate)) / Decimal("100")
            interest_this_month = (working_principal * rate_decimal).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )
        else:
            interest_this_month = Decimal("0")

        # ── Step D: Apply interest repayments IN this month ──
        for txn in sorted_txns:
            if txn.tx_type == "interest_repayment" and txn_month(txn) == month_idx:
                amt = Decimal(str(txn.amount))
                paid = min(amt, accrued_interest)
                accrued_interest -= paid
                interest_repaid += paid

        accrued_interest = max(Decimal("0"), accrued_interest)

        # ── Step E: Accrue this month's interest ──
        accrued_interest += interest_this_month

        monthly_breakdown.append({
            "month": month_idx,
            "interest_accrued": float(interest_this_month),
            "outstanding_principal": float(working_principal),
            "outstanding_interest": float(accrued_interest),
        })

    # Apply any principal repayments from the LAST month (month = total_months)
    for txn in sorted_txns:
        if txn.tx_type == "principal_repayment" and txn_month(txn) == total_months:
            amt = Decimal(str(txn.amount))
            reduction = min(amt, working_principal)
            working_principal -= reduction
            principal_repaid += reduction

    # Apply any interest repayments from after the last month boundary
    for txn in sorted_txns:
        if txn.tx_type == "interest_repayment" and txn_month(txn) > total_months:
            amt = Decimal(str(txn.amount))
            paid = min(amt, accrued_interest)
            accrued_interest -= paid
            interest_repaid += paid

    working_principal = max(Decimal("0"), working_principal)
    accrued_interest = max(Decimal("0"), accrued_interest)
    total_balance = working_principal + accrued_interest
    suggest = total_balance <= Decimal("0.01")

    return LoanSummary(
        principal=float(principal),
        principal_repaid=float(principal_repaid),
        interest_accrued=float(accrued_interest + interest_repaid),
        interest_repaid=float(interest_repaid),
        outstanding_principal=float(working_principal),
        outstanding_interest=float(accrued_interest),
        total_balance=float(total_balance),
        months_elapsed=total_months,
        suggest_closure=suggest,
        monthly_breakdown=monthly_breakdown,
    )


# ──────────────────────────────────────────────────────────────────────────────
# ORM → engine adapters
# ──────────────────────────────────────────────────────────────────────────────

def build_rate_segments_from_db(rate_history_rows) -> List[RateSegment]:
    rows = sorted(rate_history_rows, key=lambda r: r.effective_from)
    segments = []
    for i, row in enumerate(rows):
        eff_to = rows[i + 1].effective_from if i + 1 < len(rows) else None
        method = row.interest_method.value if hasattr(row.interest_method, 'value') else str(row.interest_method)
        segments.append(RateSegment(
            effective_from=row.effective_from,
            effective_to=eff_to,
            rate=float(row.interest_rate),
            method=method,
        ))
    return segments


def build_transactions_from_db(transaction_rows) -> List[TxRecord]:
    result = []
    for txn in transaction_rows:
        if not txn.is_deleted:
            tx_type = txn.transaction_type.value if hasattr(txn.transaction_type, 'value') else str(txn.transaction_type)
            result.append(TxRecord(
                date=txn.transaction_date,
                tx_type=tx_type,
                amount=float(txn.amount),
                tx_id=txn.id,
            ))
    return sorted(result, key=lambda x: (x.date, x.tx_id))
