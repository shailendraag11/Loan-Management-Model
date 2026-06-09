#!/bin/bash
# Loan Management System — startup script
# Run from the loan_mgmt directory

set -e

echo "======================================"
echo "  Loan Management System"
echo "======================================"

# Check if in right directory
if [ ! -f "main.py" ]; then
  echo "ERROR: Run this script from the loan_mgmt directory"
  exit 1
fi

# Install dependencies if needed
echo "Installing dependencies..."
pip install fastapi uvicorn[standard] sqlalchemy alembic jinja2 python-multipart \
  itsdangerous "passlib[bcrypt]" openpyxl reportlab python-dateutil aiofiles pillow \
  --break-system-packages -q 2>/dev/null || \
pip install fastapi uvicorn sqlalchemy alembic jinja2 python-multipart \
  itsdangerous "passlib[bcrypt]" openpyxl reportlab python-dateutil aiofiles pillow -q

# Run seed (creates admin user if not exists)
echo "Initializing database..."
python3 seed.py

echo ""
echo "Starting server at http://localhost:8000"
echo "Login: admin / admin123"
echo "Press Ctrl+C to stop"
echo ""

uvicorn main:app --host 0.0.0.0 --port 8000 --reload
