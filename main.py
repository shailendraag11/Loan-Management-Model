from fastapi import FastAPI
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from app.database import create_tables
from app.routers import auth, borrowers, loans, transactions, collateral, documents, dashboard, exports, audit
from app.config import APP_NAME

app = FastAPI(title=APP_NAME, docs_url=None, redoc_url=None)

create_tables()

app.mount("/static", StaticFiles(directory="app/static"), name="static")

app.include_router(auth.router)
app.include_router(borrowers.router)
app.include_router(loans.router)
app.include_router(transactions.router)
app.include_router(collateral.router)
app.include_router(documents.router)
app.include_router(dashboard.router)
app.include_router(exports.router)
app.include_router(audit.router)


@app.get("/")
async def root():
    return RedirectResponse(url="/dashboard", status_code=302)
