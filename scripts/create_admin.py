"""Create a DFIR-NEXUS user or initial Administrator account safely from the CLI."""
import argparse
import getpass
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.database.session import Base, SessionLocal, engine
import app.models  # noqa: F401
from app.models.auth import Role, User
from app.security.auth import hash_password
from app.services.bootstrap import initialize_platform_data


def main():
    parser = argparse.ArgumentParser(description="Provision a DFIR-NEXUS account.")
    parser.add_argument("--username", required=True)
    parser.add_argument("--email", required=True)
    parser.add_argument("--full-name", required=True)
    parser.add_argument("--role", default="Administrator", choices=["Administrator", "Investigator", "Analyst", "Viewer"])
    args = parser.parse_args()

    password = getpass.getpass("Enter password (min 8 chars): ")
    if len(password) < 8:
        print("Error: Password must be at least 8 characters.", file=sys.stderr)
        sys.exit(1)

    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        initialize_platform_data(db)
        role = db.query(Role).filter(Role.name == args.role).first()
        if not role:
            raise RuntimeError(f"Role '{args.role}' missing.")
        if db.query(User).filter((User.username == args.username) | (User.email == args.email)).first():
            print("Error: Username or email already exists.", file=sys.stderr)
            sys.exit(1)
        user = User(
            username=args.username,
            email=args.email,
            full_name=args.full_name,
            password_hash=hash_password(password),
            role_id=role.id,
            is_active=True,
        )
        db.add(user)
        db.commit()
        print(f"Created {args.role} account '{args.username}' successfully.")
    finally:
        db.close()


if __name__ == "__main__":
    main()
