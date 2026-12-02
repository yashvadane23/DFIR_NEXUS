from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session, joinedload

from app.audit.service import append_audit_log
from app.database.session import get_db
from app.models.auth import Role, User
from app.models.reporting import AuditLog
from app.routes.auth import _serialize_user
from app.schemas.common import UserCreateRequest, UserUpdateRequest
from app.security.auth import get_current_user, hash_password, require_roles

router = APIRouter(prefix="/users", tags=["User Management"])


@router.get("/roles")
def list_roles(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    roles = db.query(Role).order_by(Role.id.asc()).all()
    return [{"id": r.id, "name": r.name, "description": r.description, "permissions": r.permissions} for r in roles]


@router.get("")
def list_users(
    current_user: User = Depends(require_roles("Administrator")),
    db: Session = Depends(get_db),
):
    users = db.query(User).options(joinedload(User.role)).order_by(User.id.asc()).all()
    return [_serialize_user(u) for u in users]


@router.post("", status_code=status.HTTP_201_CREATED)
def create_user(
    payload: UserCreateRequest,
    current_user: User = Depends(require_roles("Administrator")),
    db: Session = Depends(get_db),
):
    if db.query(User).filter((User.username == payload.username.strip()) | (User.email == payload.email.lower())).first():
        raise HTTPException(status_code=409, detail="Username or email already exists.")
    role = db.query(Role).filter(Role.name == payload.role_name).first()
    if not role:
        raise HTTPException(status_code=400, detail=f"Invalid role '{payload.role_name}'.")

    user = User(
        username=payload.username.strip(),
        email=payload.email.lower(),
        full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.password),
        role_id=role.id,
        is_active=True,
    )
    db.add(user)
    db.flush()
    append_audit_log(
        db,
        user_id=current_user.id,
        username=current_user.username,
        action="USER_CREATED",
        resource_type="user",
        resource_id=str(user.id),
        details={"created_username": user.username, "role": role.name},
    )
    db.commit()
    user = db.query(User).options(joinedload(User.role)).filter(User.id == user.id).first()
    return _serialize_user(user)


@router.patch("/{user_id}")
def update_user(
    user_id: int,
    payload: UserUpdateRequest,
    current_user: User = Depends(require_roles("Administrator")),
    db: Session = Depends(get_db),
):
    user = db.query(User).options(joinedload(User.role)).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found.")

    if payload.role_name is not None:
        role = db.query(Role).filter(Role.name == payload.role_name).first()
        if not role:
            raise HTTPException(status_code=400, detail="Invalid role name.")
        user.role_id = role.id
    if payload.is_active is not None:
        if user.id == current_user.id and not payload.is_active:
            raise HTTPException(status_code=400, detail="Cannot deactivate your own Administrator account.")
        user.is_active = payload.is_active
    if payload.full_name is not None:
        user.full_name = payload.full_name.strip()

    append_audit_log(
        db,
        user_id=current_user.id,
        username=current_user.username,
        action="USER_UPDATED",
        resource_type="user",
        resource_id=str(user.id),
        details=payload.model_dump(exclude_none=True),
    )
    db.commit()
    user = db.query(User).options(joinedload(User.role)).filter(User.id == user.id).first()
    return _serialize_user(user)


@router.get("/access-history")
def access_history(
    limit: int = 100,
    current_user: User = Depends(require_roles("Administrator")),
    db: Session = Depends(get_db),
):
    logs = (
        db.query(AuditLog)
        .filter(AuditLog.resource_type == "auth")
        .order_by(AuditLog.id.desc())
        .limit(min(limit, 500))
        .all()
    )
    return [
        {
            "id": l.id,
            "username": l.username,
            "action": l.action,
            "status": l.status,
            "ip_address": l.ip_address,
            "user_agent": l.user_agent,
            "timestamp_utc": l.timestamp_utc.isoformat(),
        }
        for l in logs
    ]
