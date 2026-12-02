from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session, joinedload

from app.audit.service import append_audit_log
from app.config.settings import settings
from app.database.session import get_db
from app.models.auth import Role, User
from app.schemas.common import BootstrapAdminRequest, ChangePasswordRequest, LoginRequest
from app.security.auth import (
    create_access_token,
    get_current_user,
    hash_password,
    verify_password,
)

router = APIRouter(prefix="/auth", tags=["Authentication"])


def _serialize_user(user: User) -> dict:
    return {
        "id": user.id,
        "username": user.username,
        "email": user.email,
        "full_name": user.full_name,
        "role": user.role.name if user.role else "Viewer",
        "permissions": user.role.permissions if user.role else {},
        "is_active": user.is_active,
        "last_login_at": user.last_login_at.isoformat() if user.last_login_at else None,
        "created_at": user.created_at.isoformat(),
    }


@router.get("/status")
def auth_status(db: Session = Depends(get_db)):
    """Check whether initial Administrator setup is required."""
    user_count = db.query(User).count()
    return {
        "needs_bootstrap": user_count == 0,
        "total_users": user_count,
        "session_ttl_minutes": settings.ACCESS_TOKEN_EXPIRE_MINUTES,
    }


@router.post("/bootstrap-admin", status_code=status.HTTP_201_CREATED)
def bootstrap_first_admin(payload: BootstrapAdminRequest, request: Request, db: Session = Depends(get_db)):
    """Create the initial Administrator account. Disabled permanently once any user exists."""
    if db.query(User).count() > 0:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Platform is already initialized. Ask an Administrator to create additional accounts.",
        )
    admin_role = db.query(Role).filter(Role.name == "Administrator").first()
    if not admin_role:
        raise HTTPException(status_code=500, detail="Administrator role not seeded.")

    user = User(
        username=payload.username.strip(),
        email=payload.email.lower(),
        full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.password),
        role_id=admin_role.id,
        is_active=True,
    )
    db.add(user)
    db.flush()
    append_audit_log(
        db,
        user_id=user.id,
        username=user.username,
        action="INITIAL_ADMIN_BOOTSTRAPPED",
        resource_type="user",
        resource_id=str(user.id),
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    db.refresh(user)
    user = db.query(User).options(joinedload(User.role)).filter(User.id == user.id).first()
    token = create_access_token({"sub": str(user.id), "username": user.username, "role": user.role.name})
    return {
        "access_token": token,
        "token_type": "bearer",
        "expires_in_minutes": settings.ACCESS_TOKEN_EXPIRE_MINUTES,
        "user": _serialize_user(user),
    }


@router.post("/login")
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)):
    user = (
        db.query(User)
        .options(joinedload(User.role))
        .filter(User.username == payload.username.strip())
        .first()
    )
    if not user or not verify_password(payload.password, user.password_hash):
        append_audit_log(
            db,
            username=payload.username.strip(),
            action="LOGIN_FAILED",
            resource_type="auth",
            ip_address=request.client.host if request.client else None,
            status="failure",
        )
        db.commit()
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid username or password.")

    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account is deactivated.")

    user.last_login_at = datetime.now(timezone.utc)
    append_audit_log(
        db,
        user_id=user.id,
        username=user.username,
        action="LOGIN_SUCCESS",
        resource_type="auth",
        resource_id=str(user.id),
        ip_address=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent", "")[:250],
    )
    db.commit()

    token = create_access_token({"sub": str(user.id), "username": user.username, "role": user.role.name})
    return {
        "access_token": token,
        "token_type": "bearer",
        "expires_in_minutes": settings.ACCESS_TOKEN_EXPIRE_MINUTES,
        "user": _serialize_user(user),
    }


@router.post("/logout")
def logout(request: Request, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    append_audit_log(
        db,
        user_id=current_user.id,
        username=current_user.username,
        action="LOGOUT",
        resource_type="auth",
        resource_id=str(current_user.id),
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    return {"message": "Signed out cleanly."}


@router.get("/me")
def me(current_user: User = Depends(get_current_user)):
    return _serialize_user(current_user)


@router.post("/change-password")
def change_password(
    payload: ChangePasswordRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not verify_password(payload.current_password, current_user.password_hash):
        raise HTTPException(status_code=400, detail="Current password is incorrect.")
    current_user.password_hash = hash_password(payload.new_password)
    append_audit_log(
        db,
        user_id=current_user.id,
        username=current_user.username,
        action="PASSWORD_CHANGED",
        resource_type="user",
        resource_id=str(current_user.id),
    )
    db.commit()
    return {"message": "Password updated successfully."}
