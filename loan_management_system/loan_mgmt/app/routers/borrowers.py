from fastapi import APIRouter, Request, Form, Depends, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse, JSONResponse
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import Borrower, AuditAction
from app.utils.auth import get_current_user
from app.utils.audit import log_audit
from app.models import User

from app.templates_config import templates

router = APIRouter(prefix="/borrowers", tags=["borrowers"])


@router.get("/", response_class=HTMLResponse)
async def list_borrowers(
    request: Request,
    search: str = "",
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    q = db.query(Borrower).filter(Borrower.is_deleted == False)
    if search:
        q = q.filter(
            (Borrower.name.ilike(f"%{search}%")) |
            (Borrower.city.ilike(f"%{search}%")) |
            (Borrower.phone.ilike(f"%{search}%"))
        )
    borrowers = q.order_by(Borrower.name).all()
    return templates.TemplateResponse("borrowers/list.html", {
        "request": request,
        "borrowers": borrowers,
        "search": search,
        "current_user": current_user,
    })


@router.get("/new", response_class=HTMLResponse)
async def new_borrower_form(
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    return templates.TemplateResponse("borrowers/form.html", {
        "request": request,
        "borrower": None,
        "current_user": current_user,
        "action": "Create",
    })


@router.post("/new", response_class=HTMLResponse)
async def create_borrower(
    request: Request,
    name: str = Form(...),
    city: str = Form(""),
    phone: str = Form(""),
    address: str = Form(""),
    notes: str = Form(""),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    borrower = Borrower(
        name=name.strip(),
        city=city.strip(),
        phone=phone.strip(),
        address=address.strip(),
        notes=notes.strip(),
        created_by=current_user.id,
    )
    db.add(borrower)
    db.commit()
    db.refresh(borrower)
    log_audit(db, AuditAction.CREATE, "borrower", borrower.id,
              new_values={"name": name, "city": city, "phone": phone},
              user_id=current_user.id, request=request,
              description=f"Created borrower: {name}")
    return RedirectResponse(url=f"/borrowers/{borrower.id}", status_code=302)


@router.get("/{borrower_id}", response_class=HTMLResponse)
async def view_borrower(
    request: Request,
    borrower_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    borrower = db.query(Borrower).filter(
        Borrower.id == borrower_id, Borrower.is_deleted == False
    ).first()
    if not borrower:
        raise HTTPException(status_code=404, detail="Borrower not found")
    from app.models import Loan
    loans = db.query(Loan).filter(Loan.borrower_id == borrower_id, Loan.is_deleted == False).all()
    return templates.TemplateResponse("borrowers/detail.html", {
        "request": request,
        "borrower": borrower,
        "loans": loans,
        "current_user": current_user,
    })


@router.get("/{borrower_id}/edit", response_class=HTMLResponse)
async def edit_borrower_form(
    request: Request,
    borrower_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    borrower = db.query(Borrower).filter(
        Borrower.id == borrower_id, Borrower.is_deleted == False
    ).first()
    if not borrower:
        raise HTTPException(status_code=404, detail="Borrower not found")
    return templates.TemplateResponse("borrowers/form.html", {
        "request": request,
        "borrower": borrower,
        "current_user": current_user,
        "action": "Edit",
    })


@router.post("/{borrower_id}/edit", response_class=HTMLResponse)
async def update_borrower(
    request: Request,
    borrower_id: int,
    name: str = Form(...),
    city: str = Form(""),
    phone: str = Form(""),
    address: str = Form(""),
    notes: str = Form(""),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    borrower = db.query(Borrower).filter(
        Borrower.id == borrower_id, Borrower.is_deleted == False
    ).first()
    if not borrower:
        raise HTTPException(status_code=404, detail="Borrower not found")

    old_vals = {"name": borrower.name, "city": borrower.city, "phone": borrower.phone}
    borrower.name = name.strip()
    borrower.city = city.strip()
    borrower.phone = phone.strip()
    borrower.address = address.strip()
    borrower.notes = notes.strip()
    db.commit()

    log_audit(db, AuditAction.UPDATE, "borrower", borrower_id,
              old_values=old_vals, new_values={"name": name, "city": city, "phone": phone},
              user_id=current_user.id, request=request,
              description=f"Updated borrower: {name}")
    return RedirectResponse(url=f"/borrowers/{borrower_id}", status_code=302)


@router.post("/{borrower_id}/delete")
async def delete_borrower(
    request: Request,
    borrower_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    borrower = db.query(Borrower).filter(
        Borrower.id == borrower_id, Borrower.is_deleted == False
    ).first()
    if not borrower:
        raise HTTPException(status_code=404, detail="Borrower not found")
    borrower.is_deleted = True
    db.commit()
    log_audit(db, AuditAction.DELETE, "borrower", borrower_id,
              user_id=current_user.id, request=request,
              description=f"Deleted borrower: {borrower.name}")
    return RedirectResponse(url="/borrowers/", status_code=302)
