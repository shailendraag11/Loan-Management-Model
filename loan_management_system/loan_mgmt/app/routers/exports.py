import io
import datetime
from fastapi import APIRouter, Request, Depends, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import Loan, Borrower, Transaction, AuditLog, LoanStatus, User
from app.utils.auth import get_current_user
from app.utils.audit import log_audit
from app.models import AuditAction
from app.utils.interest_engine import (
    calculate_loan_summary, build_rate_segments_from_db, build_transactions_from_db
)

router = APIRouter(prefix="/exports", tags=["exports"])


def _get_loans_with_summaries(db: Session, status: str = None):
    q = db.query(Loan).join(Borrower).filter(
        Loan.is_deleted == False, Borrower.is_deleted == False
    )
    if status:
        q = q.filter(Loan.status == status)
    loans = q.order_by(Loan.loan_date.desc()).all()
    result = []
    for i, loan in enumerate(loans):
        rate_segments = build_rate_segments_from_db(loan.rate_history)
        txns = build_transactions_from_db(loan.transactions)
        summary = calculate_loan_summary(loan.loan_date, loan.principal, rate_segments, txns)
        result.append((i + 1, loan, summary))
    return result


@router.get("/excel/loans")
async def export_loans_excel(
    request: Request,
    status: str = "",
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    import openpyxl
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    from openpyxl.utils import get_column_letter

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Loan Master"

    header_fill = PatternFill("solid", fgColor="1a3a5c")
    header_font = Font(color="FFFFFF", bold=True, size=11)
    alt_fill = PatternFill("solid", fgColor="EBF3FB")
    border = Border(
        left=Side(style="thin"), right=Side(style="thin"),
        top=Side(style="thin"), bottom=Side(style="thin")
    )

    headers = [
        "S.No", "Loan Ref", "Borrower Name", "City", "Phone",
        "Principal (₹)", "Interest Rate (%)", "Interest Method",
        "Loan Date", "Months Elapsed", "Principal Repaid (₹)",
        "Interest Repaid (₹)", "Outstanding Principal (₹)",
        "Outstanding Interest (₹)", "Total Balance (₹)", "Loan Purpose", "Status"
    ]

    for col_idx, h in enumerate(headers, 1):
        cell = ws.cell(row=1, column=col_idx, value=h)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = border

    ws.row_dimensions[1].height = 30
    col_widths = [6, 14, 22, 15, 14, 16, 16, 18, 12, 14, 18, 16, 22, 20, 16, 22, 12]
    for i, w in enumerate(col_widths, 1):
        ws.column_dimensions[get_column_letter(i)].width = w

    data = _get_loans_with_summaries(db, status if status else None)

    for row_idx, (sn, loan, summary) in enumerate(data, 2):
        row_fill = PatternFill("solid", fgColor="F8FBFF") if row_idx % 2 == 0 else None
        row_data = [
            sn, loan.loan_ref, loan.borrower.name,
            loan.borrower.city or "", loan.borrower.phone or "",
            round(loan.principal, 2), loan.interest_rate,
            loan.interest_method.value.replace("_", " ").title(),
            loan.loan_date.isoformat(), summary.months_elapsed,
            round(summary.principal_repaid, 2),
            round(summary.interest_repaid, 2),
            round(summary.outstanding_principal, 2),
            round(summary.outstanding_interest, 2),
            round(summary.total_balance, 2),
            loan.loan_purpose or "", loan.status.value.replace("_", " ").title()
        ]
        for col_idx, val in enumerate(row_data, 1):
            cell = ws.cell(row=row_idx, column=col_idx, value=val)
            cell.border = border
            cell.alignment = Alignment(horizontal="center" if col_idx in [1, 9, 10, 17] else "left")
            if row_fill:
                cell.fill = row_fill

    # Add totals row
    if data:
        total_row = len(data) + 2
        ws.cell(row=total_row, column=1, value="TOTAL")
        ws.cell(row=total_row, column=1).font = Font(bold=True)
        numeric_cols = {6: sum(l.principal for _, l, _ in data),
                        11: sum(s.principal_repaid for _, _, s in data),
                        12: sum(s.interest_repaid for _, _, s in data),
                        13: sum(s.outstanding_principal for _, _, s in data),
                        14: sum(s.outstanding_interest for _, _, s in data),
                        15: sum(s.total_balance for _, _, s in data)}
        for col, val in numeric_cols.items():
            cell = ws.cell(row=total_row, column=col, value=round(val, 2))
            cell.font = Font(bold=True)
            cell.fill = PatternFill("solid", fgColor="FFE57F")
            cell.border = border

    log_audit(db, AuditAction.EXPORT, "loan", description="Exported loans to Excel",
              user_id=current_user.id, request=request)

    output = io.BytesIO()
    wb.save(output)
    output.seek(0)

    filename = f"loans_{datetime.date.today().isoformat()}.xlsx"
    return StreamingResponse(
        output,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename={filename}"}
    )


@router.get("/excel/transactions/{loan_id}")
async def export_loan_transactions_excel(
    request: Request,
    loan_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    import openpyxl
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    from openpyxl.utils import get_column_letter

    loan = db.query(Loan).filter(Loan.id == loan_id).first()
    if not loan:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="Loan not found")

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = f"Transactions - {loan.loan_ref}"

    header_fill = PatternFill("solid", fgColor="1a3a5c")
    header_font = Font(color="FFFFFF", bold=True)
    border = Border(
        left=Side(style="thin"), right=Side(style="thin"),
        top=Side(style="thin"), bottom=Side(style="thin")
    )

    headers = ["S.No", "Date", "Type", "Amount (₹)", "Notes", "Status"]
    for col_idx, h in enumerate(headers, 1):
        cell = ws.cell(row=1, column=col_idx, value=h)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal="center")
        cell.border = border

    txns = db.query(Transaction).filter(
        Transaction.loan_id == loan_id
    ).order_by(Transaction.transaction_date).all()

    for i, txn in enumerate(txns, 2):
        row_data = [
            i - 1,
            txn.transaction_date.isoformat(),
            txn.transaction_type.value.replace("_", " ").title(),
            round(txn.amount, 2),
            txn.notes or "",
            "Deleted" if txn.is_deleted else "Active"
        ]
        for col_idx, val in enumerate(row_data, 1):
            cell = ws.cell(row=i, column=col_idx, value=val)
            cell.border = border
            if txn.is_deleted:
                cell.font = Font(color="999999", italic=True)

    widths = [6, 14, 24, 16, 30, 10]
    for i, w in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(i)].width = w

    output = io.BytesIO()
    wb.save(output)
    output.seek(0)

    filename = f"transactions_{loan.loan_ref}_{datetime.date.today().isoformat()}.xlsx"
    return StreamingResponse(
        output,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename={filename}"}
    )


@router.get("/pdf/loan/{loan_id}")
async def export_loan_pdf(
    request: Request,
    loan_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import cm
    from reportlab.platypus import (
        SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, HRFlowable
    )
    from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT

    loan = db.query(Loan).filter(Loan.id == loan_id).first()
    if not loan:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="Loan not found")

    rate_segments = build_rate_segments_from_db(loan.rate_history)
    txns = build_transactions_from_db(loan.transactions)
    summary = calculate_loan_summary(loan.loan_date, loan.principal, rate_segments, txns)

    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4,
                             rightMargin=1.5*cm, leftMargin=1.5*cm,
                             topMargin=2*cm, bottomMargin=2*cm)

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle('title', parent=styles['Title'],
                                  fontSize=18, textColor=colors.HexColor("#1a3a5c"),
                                  spaceAfter=6)
    heading_style = ParagraphStyle('heading', parent=styles['Heading2'],
                                    fontSize=12, textColor=colors.HexColor("#1a3a5c"),
                                    spaceBefore=12, spaceAfter=6)
    normal = styles['Normal']

    story = []
    story.append(Paragraph("LOAN MANAGEMENT SYSTEM", title_style))
    story.append(Paragraph(f"Loan Statement — {loan.loan_ref}", heading_style))
    story.append(HRFlowable(width="100%", thickness=2, color=colors.HexColor("#1a3a5c")))
    story.append(Spacer(1, 12))

    # Loan Details
    loan_details_data = [
        ["Loan Reference", loan.loan_ref, "Borrower Name", loan.borrower.name],
        ["Loan Date", loan.loan_date.isoformat(), "City", loan.borrower.city or "—"],
        ["Principal (₹)", f"₹{loan.principal:,.2f}", "Phone", loan.borrower.phone or "—"],
        ["Interest Rate", f"{loan.interest_rate}% p.a.", "Interest Method",
         loan.interest_method.value.replace("_", " ").title()],
        ["Status", loan.status.value.replace("_", " ").title(), "Loan Purpose", loan.loan_purpose or "—"],
    ]
    t = Table(loan_details_data, colWidths=[4*cm, 5*cm, 4*cm, 5*cm])
    t.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (0, -1), colors.HexColor("#EBF3FB")),
        ('BACKGROUND', (2, 0), (2, -1), colors.HexColor("#EBF3FB")),
        ('FONTNAME', (0, 0), (0, -1), 'Helvetica-Bold'),
        ('FONTNAME', (2, 0), (2, -1), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, -1), 9),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
        ('ROWBACKGROUNDS', (0, 0), (-1, -1), [colors.white, colors.HexColor("#F8FBFF")]),
        ('PADDING', (0, 0), (-1, -1), 6),
    ]))
    story.append(t)
    story.append(Spacer(1, 16))

    # Summary
    story.append(Paragraph("Outstanding Summary", heading_style))
    summary_data = [
        ["Principal Disbursed", f"₹{summary.principal:,.2f}",
         "Months Elapsed", str(summary.months_elapsed)],
        ["Principal Repaid", f"₹{summary.principal_repaid:,.2f}",
         "Interest Repaid", f"₹{summary.interest_repaid:,.2f}"],
        ["Outstanding Principal", f"₹{summary.outstanding_principal:,.2f}",
         "Outstanding Interest", f"₹{summary.outstanding_interest:,.2f}"],
        ["Total Balance Due", f"₹{summary.total_balance:,.2f}", "", ""],
    ]
    st = Table(summary_data, colWidths=[5*cm, 4.5*cm, 5*cm, 4.5*cm])
    st.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (0, -1), colors.HexColor("#EBF3FB")),
        ('BACKGROUND', (2, 0), (2, -1), colors.HexColor("#EBF3FB")),
        ('FONTNAME', (0, 0), (0, -1), 'Helvetica-Bold'),
        ('FONTNAME', (2, 0), (2, -1), 'Helvetica-Bold'),
        ('FONTNAME', (0, 3), (1, 3), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, -1), 9),
        ('BACKGROUND', (0, 3), (1, 3), colors.HexColor("#FFE57F")),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
        ('PADDING', (0, 0), (-1, -1), 6),
    ]))
    story.append(st)
    story.append(Spacer(1, 16))

    # Transactions
    story.append(Paragraph("Transaction History", heading_style))
    db_txns = db.query(Transaction).filter(
        Transaction.loan_id == loan_id
    ).order_by(Transaction.transaction_date).all()

    if db_txns:
        txn_headers = ["#", "Date", "Type", "Amount (₹)", "Notes", "Status"]
        txn_data = [txn_headers]
        for i, txn in enumerate(db_txns, 1):
            txn_data.append([
                str(i),
                txn.transaction_date.isoformat(),
                txn.transaction_type.value.replace("_", " ").title(),
                f"₹{txn.amount:,.2f}",
                txn.notes or "",
                "Deleted" if txn.is_deleted else "Active"
            ])
        tt = Table(txn_data, colWidths=[1*cm, 3*cm, 5*cm, 3.5*cm, 5*cm, 2*cm])
        tt.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor("#1a3a5c")),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, -1), 8),
            ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor("#F0F6FF")]),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
            ('PADDING', (0, 0), (-1, -1), 5),
            ('ALIGN', (0, 0), (0, -1), 'CENTER'),
            ('ALIGN', (3, 0), (3, -1), 'RIGHT'),
        ]))
        story.append(tt)

    story.append(Spacer(1, 20))
    story.append(Paragraph(
        f"Generated on {datetime.datetime.now().strftime('%d %b %Y %H:%M')} by {current_user.full_name or current_user.username}",
        ParagraphStyle('footer', parent=normal, fontSize=8, textColor=colors.grey)
    ))

    doc.build(story)
    buffer.seek(0)

    log_audit(db, AuditAction.EXPORT, "loan", loan_id,
              description=f"Exported loan {loan.loan_ref} to PDF",
              user_id=current_user.id, request=request)

    filename = f"loan_{loan.loan_ref}_{datetime.date.today().isoformat()}.pdf"
    return StreamingResponse(
        buffer,
        media_type="application/pdf",
        headers={"Content-Disposition": f"attachment; filename={filename}"}
    )


@router.get("/pdf/loans")
async def export_all_loans_pdf(
    request: Request,
    status: str = "",
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import cm
    from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer

    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=landscape(A4),
                             rightMargin=1*cm, leftMargin=1*cm,
                             topMargin=1.5*cm, bottomMargin=1.5*cm)

    styles = getSampleStyleSheet()
    data = _get_loans_with_summaries(db, status if status else None)

    headers = ["#", "Loan Ref", "Borrower", "City", "Principal", "Rate%",
               "Method", "Date", "Months", "Prin.Repaid", "Int.Repaid",
               "Out.Principal", "Out.Interest", "Total Balance", "Status"]

    table_data = [headers]
    for sn, loan, summary in data:
        table_data.append([
            str(sn), loan.loan_ref, loan.borrower.name[:16],
            (loan.borrower.city or "")[:12], f"₹{loan.principal:,.0f}",
            f"{loan.interest_rate}%",
            "SI" if "simple" in loan.interest_method.value else "CI",
            loan.loan_date.isoformat(), str(summary.months_elapsed),
            f"₹{summary.principal_repaid:,.0f}",
            f"₹{summary.interest_repaid:,.0f}",
            f"₹{summary.outstanding_principal:,.0f}",
            f"₹{summary.outstanding_interest:,.0f}",
            f"₹{summary.total_balance:,.0f}",
            loan.status.value[:8].title()
        ])

    col_widths = [0.8, 2.2, 3.2, 2, 2.4, 1.4, 1.4, 2.2, 1.4, 2.4, 2, 2.4, 2.4, 2.6, 1.8]
    col_widths = [w * cm for w in col_widths]

    t = Table(table_data, colWidths=col_widths, repeatRows=1)
    t.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor("#1a3a5c")),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, -1), 7),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor("#EBF3FB")]),
        ('GRID', (0, 0), (-1, -1), 0.3, colors.grey),
        ('PADDING', (0, 0), (-1, -1), 4),
        ('ALIGN', (0, 0), (0, -1), 'CENTER'),
    ]))

    story = [
        Paragraph("Loan Master Report", ParagraphStyle('t', fontSize=14, textColor=colors.HexColor("#1a3a5c"), spaceAfter=8)),
        Paragraph(f"Generated: {datetime.datetime.now().strftime('%d %b %Y %H:%M')} | By: {current_user.username}", styles['Normal']),
        Spacer(1, 8), t
    ]
    doc.build(story)
    buffer.seek(0)

    log_audit(db, AuditAction.EXPORT, "loan", description="Exported all loans to PDF",
              user_id=current_user.id, request=request)

    filename = f"loans_report_{datetime.date.today().isoformat()}.pdf"
    return StreamingResponse(buffer, media_type="application/pdf",
                             headers={"Content-Disposition": f"attachment; filename={filename}"})
