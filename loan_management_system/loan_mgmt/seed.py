"""
Seed script — creates initial admin user and sample data.
Run: python seed.py (from loan_mgmt directory)
"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app.database import SessionLocal, create_tables
from app.models import User, Borrower, Loan, LoanRateHistory, InterestMethod, LoanStatus
from app.utils.auth import hash_password
import datetime


def seed():
    create_tables()
    db = SessionLocal()

    # Check if admin already exists
    existing = db.query(User).filter(User.username == "admin").first()
    if existing:
        print("Admin user already exists. Skipping seed.")
        db.close()
        return

    # Create admin user
    admin = User(
        username="admin",
        email="admin@lms.local",
        full_name="System Administrator",
        hashed_password=hash_password("admin123"),
        is_active=True,
        is_admin=True,
    )
    db.add(admin)
    db.commit()
    db.refresh(admin)
    print(f"✓ Created admin user: admin / admin123")

    # Create sample borrower
    borrower = Borrower(
        name="Rajesh Kumar",
        city="Delhi",
        phone="9876543210",
        address="123 Main Street, New Delhi",
        notes="Sample borrower for testing",
        created_by=admin.id,
    )
    db.add(borrower)
    db.commit()
    db.refresh(borrower)
    print(f"✓ Created sample borrower: {borrower.name}")

    # Create sample loan
    loan_date = datetime.date.today().replace(day=1) - datetime.timedelta(days=90)
    loan = Loan(
        loan_ref="LN202500001",
        borrower_id=borrower.id,
        loan_date=loan_date,
        principal=100000.0,
        interest_rate=2.0,
        interest_method=InterestMethod.SIMPLE,
        loan_purpose="Business Expansion",
        status=LoanStatus.ACTIVE,
        created_by=admin.id,
    )
    db.add(loan)
    db.commit()
    db.refresh(loan)

    # Add rate history
    rh = LoanRateHistory(
        loan_id=loan.id,
        interest_rate=2.0,
        effective_from=loan_date,
        effective_to=None,
        interest_method=InterestMethod.SIMPLE,
        created_by=admin.id,
    )
    db.add(rh)
    db.commit()
    print(f"✓ Created sample loan: {loan.loan_ref} (₹1,00,000 @ 2%/month, Simple Interest)")

    db.close()
    print("\n✅ Seed complete!")
    print("   Login: admin / admin123")
    print("   URL:   http://localhost:8000")


if __name__ == "__main__":
    seed()
