import datetime
from fastapi import APIRouter, Request, Form, Depends, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import Transaction, Loan, TransactionType, AuditAction, User, LoanStatus
from app.utils.auth import get_current_user
from app.utils.audit import log_audit

from app.templates_config import templates

router = APIRouter(prefix="/transactions", tags=["transactions"])


@router.post("/loan/{loan_id}/add", response_class=HTMLResponse)
async def add_transaction(
    request: Request,
    loan_id: int,
    transaction_date: str = Form(...),
    transaction_type: str = Form(...),
    amount: float = Form(...),
    notes: str = Form(""),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    loan = db.query(Loan).filter(Loan.id == loan_id, Loan.is_deleted == False).first()
    if not loan:
        raise HTTPException(status_code=404, detail="Loan not found")

    txn = Transaction(
        loan_id=loan_id,
        transaction_date=datetime.date.fromisoformat(transaction_date),
        transaction_type=TransactionType(transaction_type),
        amount=amount,
        notes=notes.strip(),
        created_by=current_user.id,
        updated_by=current_user.id,
    )
    db.add(txn)
    db.commit()
    db.refresh(txn)

    # Check if loan needs status update
    from app.utils.interest_engine import (
        calculate_loan_summary, build_rate_segments_from_db, build_transactions_from_db
    )
    rate_segments = build_rate_segments_from_db(loan.rate_history)
    txns = build_transactions_from_db(loan.transactions)
    summary = calculate_loan_summary(loan.loan_date, loan.principal, rate_segments, txns)
    if summary.suggest_closure and loan.status == LoanStatus.ACTIVE:
        loan.status = LoanStatus.SUGGESTED_CLOSURE
        db.commit()

    log_audit(db, AuditAction.CREATE, "transaction", txn.id,
              new_values={"type": transaction_type, "amount": amount, "date": transaction_date},
              user_id=current_user.id, request=request,
              description=f"Added {transaction_type} of ₹{amount:,.2f} on loan {loan.loan_ref}")
    return RedirectResponse(url=f"/loans/{loan_id}", status_code=302)


@router.get("/loan/{loan_id}/edit/{txn_id}", response_class=HTMLResponse)
async def edit_transaction_form(
    request: Request,
    loan_id: int,
    txn_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    txn = db.query(Transaction).filter(
        Transaction.id == txn_id, Transaction.loan_id == loan_id, Transaction.is_deleted == False
    ).first()
    if not txn:
        raise HTTPException(status_code=404, detail="Transaction not found")
    loan = db.query(Loan).filter(Loan.id == loan_id).first()
    return templates.TemplateResponse("transactions/edit.html", {
        "request": request,
        "txn": txn,
        "loan": loan,
        "current_user": current_user,
        "transaction_types": [t.value for t in TransactionType],
    })


@router.post("/loan/{loan_id}/edit/{txn_id}", response_class=HTMLResponse)
async def update_transaction(
    request: Request,
    loan_id: int,
    txn_id: int,
    transaction_date: str = Form(...),
    transaction_type: str = Form(...),
    amount: float = Form(...),
    notes: str = Form(""),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    txn = db.query(Transaction).filter(
        Transaction.id == txn_id, Transaction.loan_id == loan_id, Transaction.is_deleted == False
    ).first()
    if not txn:
        raise HTTPException(status_code=404, detail="Transaction not found")

    old_vals = {"amount": txn.amount, "type": str(txn.transaction_type), "date": str(txn.transaction_date)}
    txn.transaction_date = datetime.date.fromisoformat(transaction_date)
    txn.transaction_type = TransactionType(transaction_type)
    txn.amount = amount
    txn.notes = notes.strip()
    txn.updated_by = current_user.id
    db.commit()

    log_audit(db, AuditAction.UPDATE, "transaction", txn_id,
              old_values=old_vals, new_values={"amount": amount, "type": transaction_type},
              user_id=current_user.id, request=request,
              description=f"Updated transaction {txn_id} on loan {loan_id}")
    return RedirectResponse(url=f"/loans/{loan_id}", status_code=302)


@router.post("/loan/{loan_id}/delete/{txn_id}")
async def delete_transaction(
    request: Request,
    loan_id: int,
    txn_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    txn = db.query(Transaction).filter(
        Transaction.id == txn_id, Transaction.loan_id == loan_id, Transaction.is_deleted == False
    ).first()
    if not txn:
        raise HTTPException(status_code=404, detail="Transaction not found")

    old_vals = {"amount": txn.amount, "type": str(txn.transaction_type), "date": str(txn.transaction_date)}
    txn.is_deleted = True
    txn.updated_by = current_user.id
    db.commit()

    log_audit(db, AuditAction.DELETE, "transaction", txn_id,
              old_values=old_vals,
              user_id=current_user.id, request=request,
              description=f"Soft-deleted transaction {txn_id} on loan {loan_id}")
    return RedirectResponse(url=f"/loans/{loan_id}", status_code=302)


@router.post("/loan/{loan_id}/restore/{txn_id}")
async def restore_transaction(
    request: Request,
    loan_id: int,
    txn_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    txn = db.query(Transaction).filter(
        Transaction.id == txn_id, Transaction.loan_id == loan_id, Transaction.is_deleted == True
    ).first()
    if not txn:
        raise HTTPException(status_code=404, detail="Transaction not found")
    txn.is_deleted = False
    txn.updated_by = current_user.id
    db.commit()

    log_audit(db, AuditAction.RESTORE, "transaction", txn_id,
              user_id=current_user.id, request=request,
              description=f"Restored transaction {txn_id} on loan {loan_id}")
    return RedirectResponse(url=f"/loans/{loan_id}", status_code=302)
