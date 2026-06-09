# Loan Management System

A complete, secure web-based Loan Management System built with FastAPI, SQLite, and Jinja2.

## Features

- **Multi-user authentication** with session-based login
- **Loan Master** with all 18 columns including computed balances
- **Custom interest engine** — Simple Interest & Annual Compound Interest
- **Custom month counting** rule (day-overshoot based)
- **Back-dated transactions** with full recalculation
- **Collateral management** with photo uploads
- **Document uploads** per loan
- **Excel & PDF exports** (loan master, loan statements)
- **Full audit trail** of all actions
- **Dashboard** with portfolio summary, alerts, closure suggestions
- **Mobile responsive** design

## Quick Start

```bash
# From the loan_mgmt directory:
bash start.sh
```

Or manually:

```bash
pip install fastapi "uvicorn[standard]" sqlalchemy jinja2 python-multipart \
  itsdangerous "passlib[bcrypt]" openpyxl reportlab python-dateutil aiofiles pillow

python3 seed.py

uvicorn main:app --reload
```

Open http://localhost:8000

**Login:** `admin` / `admin123`

## Interest Calculation Rules

### Month Counting
- 1 Jan → 1 Feb = **1 month** (same day, no overshoot)
- 1 Jan → 2 Feb = **2 months** (day 2 > day 1, +1)
- 5 Jun → 5 Dec = **6 months**
- 5 Jun → 6 Dec = **7 months**

### Simple Interest
Interest = Working Principal × Monthly Rate

### Annual Compound Interest  
Every 12 months, outstanding interest compounds into principal.  
Example: ₹1,00,000 @ 1%/month → after 12 months, base becomes ₹1,12,000 (₹1,00,000 + ₹12,000 accrued).

### Transaction Rules
- **Principal repayments** reduce principal from the **next month** onward
- **Interest repayments** reduce accrued interest in the **same month**
- Back-dated transactions trigger full recalculation
- Soft delete preserves audit trail

## Project Structure

```
loan_mgmt/
├── main.py                 # FastAPI app entry point
├── seed.py                 # Database seeder
├── requirements.txt
├── app/
│   ├── models/             # SQLAlchemy ORM models
│   ├── routers/            # FastAPI route handlers
│   ├── utils/
│   │   ├── interest_engine.py  # Core interest calculation
│   │   ├── auth.py         # Session authentication
│   │   ├── audit.py        # Audit trail writer
│   │   └── helpers.py
│   ├── templates/          # Jinja2 HTML templates
│   └── static/             # CSS, JS
```
