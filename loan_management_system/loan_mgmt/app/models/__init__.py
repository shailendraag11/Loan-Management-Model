from sqlalchemy import (
    Column, Integer, String, Float, Date, DateTime, Boolean, Text,
    ForeignKey, Enum as SAEnum, func
)
from sqlalchemy.orm import relationship, declarative_base
import enum
import datetime

Base = declarative_base()


class InterestMethod(str, enum.Enum):
    SIMPLE = "simple"
    ANNUAL_COMPOUND = "annual_compound"


class LoanStatus(str, enum.Enum):
    ACTIVE = "active"
    CLOSED = "closed"
    SUGGESTED_CLOSURE = "suggested_closure"


class TransactionType(str, enum.Enum):
    PRINCIPAL_REPAYMENT = "principal_repayment"
    INTEREST_REPAYMENT = "interest_repayment"


class AuditAction(str, enum.Enum):
    CREATE = "create"
    UPDATE = "update"
    DELETE = "delete"
    RESTORE = "restore"
    LOGIN = "login"
    LOGOUT = "logout"
    EXPORT = "export"


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(64), unique=True, nullable=False, index=True)
    email = Column(String(128), unique=True, nullable=False)
    hashed_password = Column(String(256), nullable=False)
    full_name = Column(String(128))
    is_active = Column(Boolean, default=True)
    is_admin = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.datetime.utcnow, onupdate=datetime.datetime.utcnow)

    audit_logs = relationship("AuditLog", back_populates="user")


class Borrower(Base):
    __tablename__ = "borrowers"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(128), nullable=False)
    city = Column(String(64))
    phone = Column(String(20))
    address = Column(Text)
    notes = Column(Text)
    is_deleted = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.datetime.utcnow, onupdate=datetime.datetime.utcnow)
    created_by = Column(Integer, ForeignKey("users.id"))

    loans = relationship("Loan", back_populates="borrower")


class Loan(Base):
    __tablename__ = "loans"

    id = Column(Integer, primary_key=True, index=True)
    loan_ref = Column(String(32), unique=True, nullable=False, index=True)
    borrower_id = Column(Integer, ForeignKey("borrowers.id"), nullable=False)
    loan_date = Column(Date, nullable=False)
    principal = Column(Float, nullable=False)
    interest_rate = Column(Float, nullable=False)  # current rate
    interest_method = Column(SAEnum(InterestMethod), nullable=False, default=InterestMethod.SIMPLE)
    loan_purpose = Column(Text)
    status = Column(SAEnum(LoanStatus), nullable=False, default=LoanStatus.ACTIVE)
    is_deleted = Column(Boolean, default=False)
    closure_date = Column(Date, nullable=True)
    notes = Column(Text)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.datetime.utcnow, onupdate=datetime.datetime.utcnow)
    created_by = Column(Integer, ForeignKey("users.id"))

    borrower = relationship("Borrower", back_populates="loans")
    transactions = relationship("Transaction", back_populates="loan", order_by="Transaction.transaction_date")
    rate_history = relationship("LoanRateHistory", back_populates="loan", order_by="LoanRateHistory.effective_from")
    collaterals = relationship("Collateral", back_populates="loan")
    documents = relationship("LoanDocument", back_populates="loan")


class LoanRateHistory(Base):
    __tablename__ = "loan_rate_history"

    id = Column(Integer, primary_key=True, index=True)
    loan_id = Column(Integer, ForeignKey("loans.id"), nullable=False)
    interest_rate = Column(Float, nullable=False)
    effective_from = Column(Date, nullable=False)
    effective_to = Column(Date, nullable=True)
    interest_method = Column(SAEnum(InterestMethod), nullable=False)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)
    created_by = Column(Integer, ForeignKey("users.id"))

    loan = relationship("Loan", back_populates="rate_history")


class Transaction(Base):
    __tablename__ = "transactions"

    id = Column(Integer, primary_key=True, index=True)
    loan_id = Column(Integer, ForeignKey("loans.id"), nullable=False)
    transaction_date = Column(Date, nullable=False)
    transaction_type = Column(SAEnum(TransactionType), nullable=False)
    amount = Column(Float, nullable=False)
    notes = Column(Text)
    is_deleted = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.datetime.utcnow, onupdate=datetime.datetime.utcnow)
    created_by = Column(Integer, ForeignKey("users.id"))
    updated_by = Column(Integer, ForeignKey("users.id"))

    loan = relationship("Loan", back_populates="transactions")


class Collateral(Base):
    __tablename__ = "collaterals"

    id = Column(Integer, primary_key=True, index=True)
    loan_id = Column(Integer, ForeignKey("loans.id"), nullable=False)
    description = Column(Text, nullable=False)
    estimated_value = Column(Float)
    notes = Column(Text)
    is_deleted = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.datetime.utcnow, onupdate=datetime.datetime.utcnow)
    created_by = Column(Integer, ForeignKey("users.id"))

    loan = relationship("Loan", back_populates="collaterals")
    photos = relationship("CollateralPhoto", back_populates="collateral")


class CollateralPhoto(Base):
    __tablename__ = "collateral_photos"

    id = Column(Integer, primary_key=True, index=True)
    collateral_id = Column(Integer, ForeignKey("collaterals.id"), nullable=False)
    filename = Column(String(256), nullable=False)
    original_filename = Column(String(256))
    file_path = Column(String(512), nullable=False)
    file_size = Column(Integer)
    is_deleted = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)
    created_by = Column(Integer, ForeignKey("users.id"))

    collateral = relationship("Collateral", back_populates="photos")


class LoanDocument(Base):
    __tablename__ = "loan_documents"

    id = Column(Integer, primary_key=True, index=True)
    loan_id = Column(Integer, ForeignKey("loans.id"), nullable=False)
    document_name = Column(String(256), nullable=False)
    filename = Column(String(256), nullable=False)
    original_filename = Column(String(256))
    file_path = Column(String(512), nullable=False)
    file_size = Column(Integer)
    document_type = Column(String(64))
    notes = Column(Text)
    is_deleted = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)
    created_by = Column(Integer, ForeignKey("users.id"))

    loan = relationship("Loan", back_populates="documents")


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    action = Column(SAEnum(AuditAction), nullable=False)
    entity_type = Column(String(64), nullable=False)
    entity_id = Column(Integer, nullable=True)
    old_values = Column(Text)
    new_values = Column(Text)
    ip_address = Column(String(45))
    user_agent = Column(String(256))
    description = Column(Text)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)

    user = relationship("User", back_populates="audit_logs")
