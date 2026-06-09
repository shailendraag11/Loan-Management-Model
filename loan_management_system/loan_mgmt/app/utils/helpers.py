import uuid
import os
import datetime
from app.config import CURRENCY_SYMBOL


def generate_loan_ref(db, prefix="LN") -> str:
    from app.models import Loan
    year = datetime.date.today().year
    count = db.query(Loan).count() + 1
    return f"{prefix}{year}{count:05d}"


def format_currency(amount: float) -> str:
    if amount is None:
        return f"{CURRENCY_SYMBOL}0.00"
    return f"{CURRENCY_SYMBOL}{amount:,.2f}"


def safe_filename(filename: str) -> str:
    ext = os.path.splitext(filename)[1].lower()
    return f"{uuid.uuid4().hex}{ext}"


def serialize_date(d) -> str:
    if d is None:
        return ""
    if isinstance(d, datetime.date):
        return d.isoformat()
    return str(d)
