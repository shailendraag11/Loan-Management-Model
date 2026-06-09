import os
import shutil
from fastapi import APIRouter, Request, Form, Depends, HTTPException, UploadFile, File
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import Collateral, CollateralPhoto, Loan, AuditAction, User
from app.utils.auth import get_current_user
from app.utils.audit import log_audit
from app.utils.helpers import safe_filename
from app.config import COLLATERAL_UPLOAD_DIR, ALLOWED_IMAGE_TYPES, MAX_FILE_SIZE

from app.templates_config import templates

router = APIRouter(prefix="/collateral", tags=["collateral"])


@router.post("/loan/{loan_id}/add", response_class=HTMLResponse)
async def add_collateral(
    request: Request,
    loan_id: int,
    description: str = Form(...),
    estimated_value: str = Form(""),
    notes: str = Form(""),
    photos: list[UploadFile] = File(default=[]),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    loan = db.query(Loan).filter(Loan.id == loan_id, Loan.is_deleted == False).first()
    if not loan:
        raise HTTPException(status_code=404, detail="Loan not found")

    ev = float(estimated_value) if estimated_value else None
    collateral = Collateral(
        loan_id=loan_id,
        description=description.strip(),
        estimated_value=ev,
        notes=notes.strip(),
        created_by=current_user.id,
    )
    db.add(collateral)
    db.commit()
    db.refresh(collateral)

    for photo in photos:
        if photo.filename:
            content = await photo.read()
            if len(content) > MAX_FILE_SIZE:
                continue
            if photo.content_type not in ALLOWED_IMAGE_TYPES:
                continue
            fname = safe_filename(photo.filename)
            fpath = os.path.join(COLLATERAL_UPLOAD_DIR, fname)
            with open(fpath, "wb") as f:
                f.write(content)
            cp = CollateralPhoto(
                collateral_id=collateral.id,
                filename=fname,
                original_filename=photo.filename,
                file_path=fpath,
                file_size=len(content),
                created_by=current_user.id,
            )
            db.add(cp)

    db.commit()
    log_audit(db, AuditAction.CREATE, "collateral", collateral.id,
              user_id=current_user.id, request=request,
              description=f"Added collateral for loan {loan.loan_ref}")
    return RedirectResponse(url=f"/loans/{loan_id}", status_code=302)


@router.post("/{collateral_id}/edit", response_class=HTMLResponse)
async def edit_collateral(
    request: Request,
    collateral_id: int,
    description: str = Form(...),
    estimated_value: str = Form(""),
    notes: str = Form(""),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    collateral = db.query(Collateral).filter(
        Collateral.id == collateral_id, Collateral.is_deleted == False
    ).first()
    if not collateral:
        raise HTTPException(status_code=404, detail="Collateral not found")

    collateral.description = description.strip()
    collateral.estimated_value = float(estimated_value) if estimated_value else None
    collateral.notes = notes.strip()
    db.commit()

    log_audit(db, AuditAction.UPDATE, "collateral", collateral_id,
              user_id=current_user.id, request=request,
              description=f"Updated collateral {collateral_id}")
    return RedirectResponse(url=f"/loans/{collateral.loan_id}", status_code=302)


@router.post("/{collateral_id}/delete")
async def delete_collateral(
    request: Request,
    collateral_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    collateral = db.query(Collateral).filter(
        Collateral.id == collateral_id, Collateral.is_deleted == False
    ).first()
    if not collateral:
        raise HTTPException(status_code=404, detail="Collateral not found")
    loan_id = collateral.loan_id
    collateral.is_deleted = True
    db.commit()
    log_audit(db, AuditAction.DELETE, "collateral", collateral_id,
              user_id=current_user.id, request=request)
    return RedirectResponse(url=f"/loans/{loan_id}", status_code=302)


@router.post("/{collateral_id}/add-photo")
async def add_photo(
    request: Request,
    collateral_id: int,
    photo: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    collateral = db.query(Collateral).filter(
        Collateral.id == collateral_id, Collateral.is_deleted == False
    ).first()
    if not collateral:
        raise HTTPException(status_code=404, detail="Collateral not found")

    content = await photo.read()
    if len(content) > MAX_FILE_SIZE:
        raise HTTPException(status_code=400, detail="File too large")
    if photo.content_type not in ALLOWED_IMAGE_TYPES:
        raise HTTPException(status_code=400, detail="Invalid file type")

    fname = safe_filename(photo.filename)
    fpath = os.path.join(COLLATERAL_UPLOAD_DIR, fname)
    with open(fpath, "wb") as f:
        f.write(content)

    cp = CollateralPhoto(
        collateral_id=collateral_id,
        filename=fname,
        original_filename=photo.filename,
        file_path=fpath,
        file_size=len(content),
        created_by=current_user.id,
    )
    db.add(cp)
    db.commit()

    log_audit(db, AuditAction.CREATE, "collateral_photo", cp.id,
              user_id=current_user.id, request=request)
    return RedirectResponse(url=f"/loans/{collateral.loan_id}", status_code=302)


@router.post("/photo/{photo_id}/delete")
async def delete_photo(
    request: Request,
    photo_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    photo = db.query(CollateralPhoto).filter(
        CollateralPhoto.id == photo_id, CollateralPhoto.is_deleted == False
    ).first()
    if not photo:
        raise HTTPException(status_code=404, detail="Photo not found")
    collateral = db.query(Collateral).filter(Collateral.id == photo.collateral_id).first()
    loan_id = collateral.loan_id if collateral else None
    photo.is_deleted = True
    db.commit()
    log_audit(db, AuditAction.DELETE, "collateral_photo", photo_id,
              user_id=current_user.id, request=request)
    return RedirectResponse(url=f"/loans/{loan_id}", status_code=302)
