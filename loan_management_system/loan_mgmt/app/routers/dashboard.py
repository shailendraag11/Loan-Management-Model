import datetime
from fastapi import APIRouter, Request, Depends
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import Loan, Borrower, Transaction, AuditLog, LoanStatus, User
from app.utils.auth import get_current_user
from app.utils.interest_engine import (
    calculate_loan_summary, build_rate_segments_from_db, build_transactions_from_db
)

from app.templates_config import templates

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("/", response_class=HTMLResponse)
async def dashboard(
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    active_loans = db.query(Loan).filter(
        Loan.is_deleted == False,
        Loan.status.in_([LoanStatus.ACTIVE, LoanStatus.SUGGESTED_CLOSURE])
    ).all()

    total_principal_outstanding = 0
    total_interest_outstanding = 0
    total_principal_disbursed = 0
    closure_suggestions = []
    loan_summaries = []

    for loan in active_loans:
        rate_segments = build_rate_segments_from_db(loan.rate_history)
        txns = build_transactions_from_db(loan.transactions)
        summary = calculate_loan_summary(loan.loan_date, loan.principal, rate_segments, txns)

        total_principal_outstanding += summary.outstanding_principal
        total_interest_outstanding += summary.outstanding_interest
        total_principal_disbursed += loan.principal

        if summary.suggest_closure or loan.status == LoanStatus.SUGGESTED_CLOSURE:
            closure_suggestions.append({"loan": loan, "summary": summary})

        loan_summaries.append({"loan": loan, "summary": summary})

    total_portfolio = total_principal_outstanding + total_interest_outstanding

    # Recent transactions (last 10)
    recent_txns = db.query(Transaction).filter(
        Transaction.is_deleted == False
    ).order_by(Transaction.created_at.desc()).limit(10).all()

    # Recent audit logs (last 10)
    recent_audit = db.query(AuditLog).order_by(
        AuditLog.created_at.desc()
    ).limit(10).all()

    # Loan count by status
    closed_count = db.query(Loan).filter(
        Loan.is_deleted == False, Loan.status == LoanStatus.CLOSED
    ).count()

    # Alerts: loans with overdue interest (more than 3 months outstanding)
    alerts = []
    for item in loan_summaries:
        if item["summary"].months_elapsed > 3 and item["summary"].outstanding_interest > 0:
            alerts.append(item)

    return templates.TemplateResponse("dashboard/index.html", {
        "request": request,
        "current_user": current_user,
        "active_loan_count": len(active_loans),
        "closed_count": closed_count,
        "total_principal_outstanding": total_principal_outstanding,
        "total_interest_outstanding": total_interest_outstanding,
        "total_portfolio": total_portfolio,
        "total_principal_disbursed": total_principal_disbursed,
        "closure_suggestions": closure_suggestions,
        "recent_txns": recent_txns,
        "recent_audit": recent_audit,
        "alerts": alerts[:5],
        "loan_summaries": loan_summaries[:10],
    })
