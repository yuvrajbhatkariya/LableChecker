"""Create or promote an administrator account for the Web & Mobile Admin Panel."""
from __future__ import annotations

import argparse
import asyncio
from pathlib import Path
import sys
import uuid

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from sqlalchemy import select

from app.core.security import hash_password
from app.db.models import User
from app.db.session import AsyncSessionLocal


async def upsert_admin(
    *,
    email: str,
    name: str,
    password: str | None,
    organization: str | None,
) -> None:
    norm_email = email.strip().lower()
    async with AsyncSessionLocal() as session:
        user = (
            await session.execute(select(User).where(User.email == norm_email))
        ).scalar_one_or_none()

        if user is None:
            if not password or len(password) < 8:
                raise SystemExit("ERROR: --password (min 8 chars) is required for a new admin user.")
            user = User(
                id=str(uuid.uuid4()),
                email=norm_email,
                name=name.strip() or "Administrator",
                role="admin",
                organization=organization,
                password_hash=hash_password(password),
                is_active=True,
            )
            session.add(user)
            action = "Created"
        else:
            user.role = "admin"
            user.is_active = True
            if name.strip():
                user.name = name.strip()
            if organization is not None:
                user.organization = organization
            if password:
                if len(password) < 8:
                    raise SystemExit("ERROR: --password must be at least 8 characters.")
                user.password_hash = hash_password(password)
            action = "Promoted"

        await session.commit()
        print(f"{action} admin account: {user.email} (id={user.id}, role={user.role})")


def main() -> None:
    parser = argparse.ArgumentParser(description="Create or promote a LabelCompliance admin user.")
    parser.add_argument("--email", required=True, help="Admin email address")
    parser.add_argument("--name", default="LabelCompliance Admin", help="Display name")
    parser.add_argument("--password", default=None, help="Password (min 8 chars; required for new user)")
    parser.add_argument("--org", default="LabelCompliance Ops", help="Organization label")
    args = parser.parse_args()

    asyncio.run(
        upsert_admin(
            email=args.email,
            name=args.name,
            password=args.password,
            organization=args.org,
        )
    )


if __name__ == "__main__":
    main()
