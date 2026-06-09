import os
from fastapi import APIRouter, Request, Form, Depends, HTTPException, UploadFile, File
from fastapi.responses import HTMLResponse, RedirectResponse, FileResponse
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import LoanDocument, Loan, AuditAction, User
from app.utils.auth import get_current_user
from app.utils.audit import log_audit
from app.utils.helpers import safe_filename
from app.config import DOCUMENT_UPLOAD_DIR, ALLOWED_DOCUMENT_TYPES, MAX_FILE_SIZE

from app.templates_config import templates

router = APIRouter(prefix="/documents", tags=["documents"])


@router.post("/loan/{loan_id}/upload")
async def upload_document(
    request: Request,
    loan_id: int,
    document_name: str = Form(...),
    document_type: str = Form(""),
    notes: str = Form(""),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    loan = db.query(Loan).filter(Loan.id == loan_id, Loan.is_deleted == False).first()
    if not loan:
        raise HTTPException(status_code=404, detail="Loan not found")

    content = await file.read()
    if len(content) > MAX_FILE_SIZE:
        raise HTTPException(status_code=400, detail="File too large (max 10MB)")
    if file.content_type not in ALLOWED_DOCUMENT_TYPES:
        raise HTTPException(status_code=400, detail="Invalid file type")

    fname = safe_filename(file.filename)
    fpath = os.path.join(DOCUMENT_UPLOAD_DIR, fname)
    with open(fpath, "wb") as f:
        f.write(content)

    doc = LoanDocument(
        loan_id=loan_id,
        document_name=document_name.strip(),
        filename=fname,
        original_filename=file.filename,
        file_path=fpath,
        file_size=len(content),
        document_type=document_type.strip(),
        notes=notes.strip(),
        created_by=current_user.id,
    )
    db.add(doc)
    db.commit()

    log_audit(db, AuditAction.CREATE, "document", doc.id,
              new_values={"name": document_name, "file": file.filename},
              user_id=current_user.id, request=request,
              description=f"Uploaded document '{document_name}' for loan {loan.loan_ref}")
    return RedirectResponse(url=f"/loans/{loan_id}", status_code=302)


@router.get("/{doc_id}/download")
async def download_document(
    request: Request,
    doc_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    doc = db.query(LoanDocument).filter(
        LoanDocument.id == doc_id, LoanDocument.is_deleted == False
    ).first()
    if not doc or not os.path.exists(doc.file_path):
        raise HTTPException(status_code=404, detail="Document not found")
    return FileResponse(
        path=doc.file_path,
        filename=doc.original_filename or doc.filename,
        media_type="application/octet-stream"
    )


@router.post("/{doc_id}/delete")
async def delete_document(
    request: Request,
    doc_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    doc = db.query(LoanDocument).filter(
        LoanDocument.id == doc_id, LoanDocument.is_deleted == False
    ).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    loan_id = doc.loan_id
    doc.is_deleted = True
    db.commit()
    log_audit(db, AuditAction.DELETE, "document", doc_id,
              user_id=current_user.id, request=request)
    return RedirectResponse(url=f"/loans/{loan_id}", status_code=302)
