import os
from sqlalchemy.orm import Session

from app.audit.service import append_audit_log
from app.config.settings import settings
from app.models.auth import Role, User
from app.models.learning import SystemSetting
from app.security.auth import hash_password
from app.services.learning_seed import seed_learning_and_samples


DEFAULT_ROLES = [
    {
        "name": "Administrator",
        "description": "Full platform management, user management, storage quotas, settings, certificate revocation, and audit access.",
        "permissions": {"all": True},
    },
    {
        "name": "Investigator",
        "description": "Create cases, upload evidence, run pipelines, generate signed reports, and issue verification certificates.",
        "permissions": {"cases": "write", "evidence": "write", "reports": "write", "certificates": "issue", "bulk": True},
    },
    {
        "name": "Analyst",
        "description": "View assigned/authorized cases, analyze evidence, verify hashes, and reconstruct timelines.",
        "permissions": {"cases": "read", "evidence": "analyze", "hashes": "verify", "timeline": "read"},
    },
    {
        "name": "Viewer",
        "description": "Read-only access to authorized cases, reports, and certificates.",
        "permissions": {"cases": "read", "reports": "read", "certificates": "verify"},
    },
]

DEFAULT_SETTINGS = [
    ("default_case_quota_mb", str(settings.DEFAULT_CASE_QUOTA_MB), "Default storage quota per case in MB"),
    ("quota_warning_mb", str(settings.QUOTA_WARNING_MB), "Storage usage warning threshold in MB"),
    ("bulk_concurrency", str(settings.BULK_CONCURRENCY), "Default background worker concurrency"),
    ("max_upload_file_size_mb", str(settings.MAX_UPLOAD_FILE_SIZE_MB), "Maximum single file upload limit in MB"),
    ("timezone_assumption", "UTC", "Default forensic timeline timezone assumption"),
]


def initialize_platform_data(db: Session) -> None:
    """Idempotently seed RBAC roles, system settings, and learning sandbox artifacts."""
    settings.ensure_storage_dirs()

    for r in DEFAULT_ROLES:
        existing = db.query(Role).filter(Role.name == r["name"]).first()
        if not existing:
            db.add(Role(name=r["name"], description=r["description"], permissions=r["permissions"]))
    db.flush()

    for k, v, desc in DEFAULT_SETTINGS:
        if not db.query(SystemSetting).filter(SystemSetting.key == k).first():
            db.add(SystemSetting(key=k, value=v, description=desc))
    db.flush()

    # Optional env-driven bootstrap admin (never hardcoded in source code)
    admin_user = os.getenv("BOOTSTRAP_ADMIN_USERNAME", "").strip()
    admin_email = os.getenv("BOOTSTRAP_ADMIN_EMAIL", "").strip()
    admin_pass = os.getenv("BOOTSTRAP_ADMIN_PASSWORD", "").strip()
    if admin_user and admin_email and admin_pass and db.query(User).count() == 0:
        admin_role = db.query(Role).filter(Role.name == "Administrator").first()
        if admin_role:
            u = User(
                username=admin_user,
                email=admin_email,
                full_name="Platform Administrator",
                password_hash=hash_password(admin_pass),
                role_id=admin_role.id,
                is_active=True,
            )
            db.add(u)
            db.flush()
            append_audit_log(
                db,
                user_id=u.id,
                username=u.username,
                action="BOOTSTRAP_ADMIN_CREATED",
                resource_type="user",
                resource_id=str(u.id),
            )

    seed_learning_and_samples(db)
    db.commit()
