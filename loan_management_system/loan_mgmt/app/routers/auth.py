from fastapi import APIRouter, Request, Form, Depends, Response
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import User, AuditAction
from app.utils.auth import hash_password, verify_password, create_session_token, get_current_user
from app.utils.audit import log_audit
from app.config import SESSION_COOKIE_NAME, SESSION_MAX_AGE, APP_NAME

from app.templates_config import templates

router = APIRouter(prefix="/auth", tags=["auth"])


@router.get("/login", response_class=HTMLResponse)
async def login_page(request: Request, db: Session = Depends(get_db)):
    token = request.cookies.get(SESSION_COOKIE_NAME)
    if token:
        from app.utils.auth import decode_session_token
        data = decode_session_token(token)
        if data and "user_id" in data:
            user = db.query(User).filter(User.id == data["user_id"], User.is_active == True).first()
            if user:
                return RedirectResponse(url="/dashboard", status_code=302)
    return templates.TemplateResponse("auth/login.html", {
        "request": request,
        "app_name": APP_NAME,
        "error": None
    })


@router.post("/login", response_class=HTMLResponse)
async def login_post(
    request: Request,
    username: str = Form(...),
    password: str = Form(...),
    db: Session = Depends(get_db)
):
    user = db.query(User).filter(User.username == username, User.is_active == True).first()
    if not user or not verify_password(password, user.hashed_password):
        return templates.TemplateResponse("auth/login.html", {
            "request": request,
            "app_name": APP_NAME,
            "error": "Invalid username or password"
        }, status_code=401)

    token = create_session_token(user.id)
    log_audit(db, AuditAction.LOGIN, "user", user.id, user_id=user.id, request=request,
              description=f"User {user.username} logged in")

    response = RedirectResponse(url="/dashboard", status_code=302)
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=token,
        max_age=SESSION_MAX_AGE,
        httponly=True,
        samesite="lax"
    )
    return response


@router.get("/logout")
async def logout(request: Request, db: Session = Depends(get_db)):
    token = request.cookies.get(SESSION_COOKIE_NAME)
    if token:
        from app.utils.auth import decode_session_token
        data = decode_session_token(token)
        if data and "user_id" in data:
            log_audit(db, AuditAction.LOGOUT, "user", data["user_id"],
                      user_id=data["user_id"], request=request,
                      description="User logged out")
    response = RedirectResponse(url="/auth/login", status_code=302)
    response.delete_cookie(SESSION_COOKIE_NAME)
    return response


@router.get("/register", response_class=HTMLResponse)
async def register_page(request: Request, db: Session = Depends(get_db)):
    # Only allow registration if no users exist (first-time setup)
    user_count = db.query(User).count()
    if user_count > 0:
        return RedirectResponse(url="/auth/login", status_code=302)
    return templates.TemplateResponse("auth/register.html", {
        "request": request,
        "app_name": APP_NAME,
        "error": None
    })


@router.post("/register", response_class=HTMLResponse)
async def register_post(
    request: Request,
    username: str = Form(...),
    email: str = Form(...),
    full_name: str = Form(...),
    password: str = Form(...),
    confirm_password: str = Form(...),
    db: Session = Depends(get_db)
):
    user_count = db.query(User).count()
    if user_count > 0:
        return RedirectResponse(url="/auth/login", status_code=302)

    if password != confirm_password:
        return templates.TemplateResponse("auth/register.html", {
            "request": request, "app_name": APP_NAME,
            "error": "Passwords do not match"
        }, status_code=400)

    if len(password) < 8:
        return templates.TemplateResponse("auth/register.html", {
            "request": request, "app_name": APP_NAME,
            "error": "Password must be at least 8 characters"
        }, status_code=400)

    existing = db.query(User).filter(
        (User.username == username) | (User.email == email)
    ).first()
    if existing:
        return templates.TemplateResponse("auth/register.html", {
            "request": request, "app_name": APP_NAME,
            "error": "Username or email already exists"
        }, status_code=400)

    user = User(
        username=username,
        email=email,
        full_name=full_name,
        hashed_password=hash_password(password),
        is_active=True,
        is_admin=True,  # First user is admin
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    log_audit(db, AuditAction.CREATE, "user", user.id, user_id=user.id, request=request,
              description=f"User {user.username} registered")

    token = create_session_token(user.id)
    response = RedirectResponse(url="/dashboard", status_code=302)
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=token,
        max_age=SESSION_MAX_AGE,
        httponly=True,
        samesite="lax"
    )
    return response
