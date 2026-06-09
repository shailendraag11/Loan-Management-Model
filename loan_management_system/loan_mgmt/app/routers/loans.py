import datetime
from fastapi import APIRouter, Request, Form, Depends, HTTPException, Query
from fastapi.responses import HTMLResponse, RedirectResponse, JSONResponse
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import (Loan, Borrower, LoanRateHistory, Transaction,
                        LoanStatus, InterestMethod, AuditAction, User)
from app.utils.auth import get_current_user
from app.utils.audit import log_audit
from app.utils.helpers import generate_loan_ref
from app.utils.interest_engine import (
    calculate_loan_summary, build_rate_segments_from_db, build_transactions_from_db
)

from app.templates_config import templates

router = APIRouter(prefix="/loans", tags=["loans"])


def _recalculate_loan(db: Session, loan: Loan) -> dict:
    rate_segments = build_rate_segments_from_db(loan.rate_history)
    txns = build_transactions_from_db(loan.transactions)
    summary = calculate_loan_summary(loan.loan_date, loan.principal, rate_segments, txns)
    if summary.suggest_closure and loan.status == LoanStatus.ACTIVE:
        loan.status = LoanStatus.SUGGESTED_CLOSURE
        db.commit()
    return summary


@router.get("/", response_class=HTMLResponse)
async def loan_master(
    request: Request,
    search: str = "",
    status: str = "",
    city: str = "",
    method: str = "",
    date_from: str = "",
    date_to: str = "",
    sort_by: str = "loan_date",
    sort_dir: str = "desc",
    page: int = 1,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    q = db.query(Loan).join(Borrower).filter(
        Loan.is_deleted == False, Borrower.is_deleted == False
    )
    if search:
        q = q.filter(
            (Loan.loan_ref.ilike(f"%{search}%")) |
            (Borrower.name.ilike(f"%{search}%")) |
            (Borrower.city.ilike(f"%{search}%")) |
            (Borrower.phone.ilike(f"%{search}%")) |
            (Loan.loan_purpose.ilike(f"%{search}%"))
        )
    if status:
        q = q.filter(Loan.status == status)
    if city:
        q = q.filter(Borrower.city.ilike(f"%{city}%"))
    if method:
        q = q.filter(Loan.interest_method == method)
    if date_from:
        try:
            q = q.filter(Loan.loan_date >= datetime.date.fromisoformat(date_from))
        except ValueError:
            pass
    if date_to:
        try:
            q = q.filter(Loan.loan_date <= datetime.date.fromisoformat(date_to))
        except ValueError:
            pass

    sort_map = {
        "loan_ref": Loan.loan_ref,
        "loan_date": Loan.loan_date,
        "principal": Loan.principal,
        "interest_rate": Loan.interest_rate,
        "borrower_name": Borrower.name,
        "status": Loan.status,
    }
    sort_col = sort_map.get(sort_by, Loan.loan_date)
    if sort_dir == "asc":
        q = q.order_by(sort_col.asc())
    else:
        q = q.order_by(sort_col.desc())

    total = q.count()
    per_page = 50
    loans_raw = q.offset((page - 1) * per_page).limit(per_page).all()

    loans_data = []
    for i, loan in enumerate(loans_raw):
        summary = _recalculate_loan(db, loan)
        loans_data.append({
            "sn": (page - 1) * per_page + i + 1,
            "loan": loan,
            "summary": summary,
        })

    cities = [r[0] for r in db.query(Borrower.city).filter(
        Borrower.is_deleted == False, Borrower.city != None, Borrower.city != ""
    ).distinct().order_by(Borrower.city).all()]

    return templates.TemplateResponse("loans/master.html", {
        "request": request,
        "loans_data": loans_data,
        "search": search,
        "status": status,
        "city": city,
        "method": method,
        "date_from": date_from,
        "date_to": date_to,
        "sort_by": sort_by,
        "sort_dir": sort_dir,
        "page": page,
        "total": total,
        "per_page": per_page,
        "cities": cities,
        "current_user": current_user,
        "loan_statuses": [s.value for s in LoanStatus],
        "interest_methods": [m.value for m in InterestMethod],
    })


@router.get("/new", response_class=HTMLResponse)
async def new_loan_form(
    request: Request,
    borrower_id: int = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    borrowers = db.query(Borrower).filter(Borrower.is_deleted == False).order_by(Borrower.name).all()
    selected_borrower = None
    if borrower_id:
        selected_borrower = db.query(Borrower).filter(Borrower.id == borrower_id).first()
    return templates.TemplateResponse("loans/form.html", {
        "request": request,
        "loan": None,
        "borrowers": borrowers,
        "selected_borrower": selected_borrower,
        "current_user": current_user,
        "action": "Create",
        "today": datetime.date.today().isoformat(),
        "interest_methods": [m.value for m in InterestMethod],
    })


@router.post("/new", response_class=HTMLResponse)
async def create_loan(
    request: Request,
    borrower_id: int = Form(...),
    loan_date: str = Form(...),
    principal: float = Form(...),
    interest_rate: float = Form(...),
    interest_method: str = Form(...),
    loan_purpose: str = Form(""),
    notes: str = Form(""),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    borrower = db.query(Borrower).filter(Borrower.id == borrower_id, Borrower.is_deleted == False).first()
    if not borrower:
        raise HTTPException(status_code=404, detail="Borrower not found")

    loan_ref = generate_loan_ref(db)
    ld = datetime.date.fromisoformat(loan_date)

    loan = Loan(
        loan_ref=loan_ref,
        borrower_id=borrower_id,
        loan_date=ld,
        principal=principal,
        interest_rate=interest_rate,
        interest_method=InterestMethod(interest_method),
        loan_purpose=loan_purpose.strip(),
        notes=notes.strip(),
        status=LoanStatus.ACTIVE,
        created_by=current_user.id,
    )
    db.add(loan)
    db.commit()
    db.refresh(loan)

    # Create initial rate history record
    rate_hist = LoanRateHistory(
        loan_id=loan.id,
        interest_rate=interest_rate,
        effective_from=ld,
        effective_to=None,
        interest_method=InterestMethod(interest_method),
        created_by=current_user.id,
    )
    db.add(rate_hist)
    db.commit()

    log_audit(db, AuditAction.CREATE, "loan", loan.id,
              new_values={"loan_ref": loan_ref, "principal": principal, "rate": interest_rate},
              user_id=current_user.id, request=request,
              description=f"Created loan {loan_ref} for {borrower.name}")
    return RedirectResponse(url=f"/loans/{loan.id}", status_code=302)


@router.get("/{loan_id}", response_class=HTMLResponse)
async def view_loan(
    request: Request,
    loan_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    loan = db.query(Loan).filter(Loan.id == loan_id, Loan.is_deleted == False).first()
    if not loan:
        raise HTTPException(status_code=404, detail="Loan not found")
    summary = _recalculate_loan(db, loan)
    transactions = db.query(Transaction).filter(
        Transaction.loan_id == loan_id, Transaction.is_deleted == False
    ).order_by(Transaction.transaction_date.desc()).all()
    collaterals = [c for c in loan.collaterals if not c.is_deleted]
    documents = [d for d in loan.documents if not d.is_deleted]
    return templates.TemplateResponse("loans/detail.html", {
        "request": request,
        "loan": loan,
        "summary": summary,
        "transactions": transactions,
        "collaterals": collaterals,
        "documents": documents,
        "current_user": current_user,
        "today": datetime.date.today().isoformat(),
    })


@router.get("/{loan_id}/edit", response_class=HTMLResponse)
async def edit_loan_form(
    request: Request,
    loan_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    loan = db.query(Loan).filter(Loan.id == loan_id, Loan.is_deleted == False).first()
    if not loan:
        raise HTTPException(status_code=404, detail="Loan not found")
    borrowers = db.query(Borrower).filter(Borrower.is_deleted == False).order_by(Borrower.name).all()
    return templates.TemplateResponse("loans/form.html", {
        "request": request,
        "loan": loan,
        "borrowers": borrowers,
        "current_user": current_user,
        "action": "Edit",
        "today": datetime.date.today().isoformat(),
        "interest_methods": [m.value for m in InterestMethod],
    })


@router.post("/{loan_id}/edit", response_class=HTMLResponse)
async def update_loan(
    request: Request,
    loan_id: int,
    borrower_id: int = Form(...),
    loan_date: str = Form(...),
    principal: float = Form(...),
    interest_rate: float = Form(...),
    interest_method: str = Form(...),
    loan_purpose: str = Form(""),
    notes: str = Form(""),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    loan = db.query(Loan).filter(Loan.id == loan_id, Loan.is_deleted == False).first()
    if not loan:
        raise HTTPException(status_code=404, detail="Loan not found")

    old_vals = {"principal": loan.principal, "interest_rate": loan.interest_rate,
                "interest_method": str(loan.interest_method)}
    loan.borrower_id = borrower_id
    loan.loan_date = datetime.date.fromisoformat(loan_date)
    loan.principal = principal
    loan.interest_rate = interest_rate
    loan.interest_method = InterestMethod(interest_method)
    loan.loan_purpose = loan_purpose.strip()
    loan.notes = notes.strip()
    db.commit()

    log_audit(db, AuditAction.UPDATE, "loan", loan_id, old_values=old_vals,
              new_values={"principal": principal, "interest_rate": interest_rate},
              user_id=current_user.id, request=request,
              description=f"Updated loan {loan.loan_ref}")
    return RedirectResponse(url=f"/loans/{loan_id}", status_code=302)


@router.post("/{loan_id}/update-rate", response_class=HTMLResponse)
async def update_rate(
    request: Request,
    loan_id: int,
    new_rate: float = Form(...),
    new_method: str = Form(...),
    effective_from: str = Form(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    loan = db.query(Loan).filter(Loan.id == loan_id, Loan.is_deleted == False).first()
    if not loan:
        raise HTTPException(status_code=404, detail="Loan not found")

    eff_date = datetime.date.fromisoformat(effective_from)

    # Close any open rate history
    last_rate = db.query(LoanRateHistory).filter(
        LoanRateHistory.loan_id == loan_id,
        LoanRateHistory.effective_to == None
    ).order_by(LoanRateHistory.effective_from.desc()).first()
    if last_rate:
        last_rate.effective_to = eff_date
        db.commit()

    # Insert new rate
    rate_hist = LoanRateHistory(
        loan_id=loan_id,
        interest_rate=new_rate,
        effective_from=eff_date,
        effective_to=None,
        interest_method=InterestMethod(new_method),
        created_by=current_user.id,
    )
    db.add(rate_hist)
    loan.interest_rate = new_rate
    loan.interest_method = InterestMethod(new_method)
    db.commit()

    log_audit(db, AuditAction.UPDATE, "loan_rate", loan_id,
              old_values={"rate": loan.interest_rate},
              new_values={"rate": new_rate, "effective_from": effective_from},
              user_id=current_user.id, request=request,
              description=f"Rate changed for loan {loan.loan_ref} to {new_rate}%")
    return RedirectResponse(url=f"/loans/{loan_id}", status_code=302)


@router.post("/{loan_id}/close")
async def close_loan(
    request: Request,
    loan_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    loan = db.query(Loan).filter(Loan.id == loan_id, Loan.is_deleted == False).first()
    if not loan:
        raise HTTPException(status_code=404, detail="Loan not found")
    loan.status = LoanStatus.CLOSED
    loan.closure_date = datetime.date.today()
    db.commit()
    log_audit(db, AuditAction.UPDATE, "loan", loan_id,
              user_id=current_user.id, request=request,
              description=f"Manually closed loan {loan.loan_ref}")
    return RedirectResponse(url=f"/loans/{loan_id}", status_code=302)


@router.post("/{loan_id}/reopen")
async def reopen_loan(
    request: Request,
    loan_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    loan = db.query(Loan).filter(Loan.id == loan_id, Loan.is_deleted == False).first()
    if not loan:
        raise HTTPException(status_code=404, detail="Loan not found")
    loan.status = LoanStatus.ACTIVE
    loan.closure_date = None
    db.commit()
    log_audit(db, AuditAction.UPDATE, "loan", loan_id,
              user_id=current_user.id, request=request,
              description=f"Reopened loan {loan.loan_ref}")
    return RedirectResponse(url=f"/loans/{loan_id}", status_code=302)


@router.post("/{loan_id}/delete")
async def delete_loan(
    request: Request,
    loan_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    loan = db.query(Loan).filter(Loan.id == loan_id, Loan.is_deleted == False).first()
    if not loan:
        raise HTTPException(status_code=404, detail="Loan not found")
    loan.is_deleted = True
    db.commit()
    log_audit(db, AuditAction.DELETE, "loan", loan_id,
              user_id=current_user.id, request=request,
              description=f"Deleted loan {loan.loan_ref}")
    return RedirectResponse(url="/loans/", status_code=302)
