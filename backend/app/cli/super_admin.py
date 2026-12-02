"""Trusted backend-only CLI to provision, inspect, and recover the exclusive Super Admin.

Usage:
    uv run python -m app.cli.super_admin provision [--demote-other-admins]
    uv run python -m app.cli.super_admin status
    uv run python -m app.cli.super_admin recover --new-email you@gmail.com --reason "..." --confirm
"""

from __future__ import annotations

import argparse
import asyncio
import json

from sqlalchemy import select

from app.core.config import get_settings
from app.core.db import create_engine, create_sessionmaker
from app.models import User
from app.models.enums import Role
from app.services.super_admin import provision_super_admin, recover_super_admin


async def _run(args: argparse.Namespace) -> int:
    settings = get_settings()
    engine = create_engine(settings.database_url)
    sessionmaker = create_sessionmaker(engine)
    try:
        async with sessionmaker() as session:
            if args.cmd == "status":
                admins = (
                    await session.scalars(
                        select(User).where(
                            (User.is_super_admin.is_(True)) | (User.role == Role.ADMIN)
                        )
                    )
                ).all()
                payload = {
                    "configured_email": settings.normalized_super_admin_email or None,
                    "configured_sub_pinned": bool(settings.normalized_super_admin_sub),
                    "admins": [
                        {
                            "id": str(u.id),
                            "email": u.email,
                            "role": u.role.value,
                            "is_super_admin": u.is_super_admin,
                            "status": u.status.value,
                            "auth_provider": u.auth_provider,
                            "google_sub_bound": bool(u.google_sub),
                            "google_sub": u.google_sub,
                        }
                        for u in admins
                    ],
                }
                print(json.dumps(payload, indent=2))
                return 0

            if args.cmd == "provision":
                res = await provision_super_admin(
                    session,
                    full_name=args.name,
                    demote_other_admins=args.demote_other_admins,
                )
                await session.commit()
                print(
                    json.dumps(
                        {
                            "status": "provisioned",
                            "user_id": str(res.user.id),
                            "email": res.user.email,
                            "created": res.created,
                            "promoted": res.promoted,
                            "demoted_other_admins": res.demoted_admins,
                            "google_sub_pinned": res.sub_pinned,
                        },
                        indent=2,
                    )
                )
                return 0

            if args.cmd == "recover":
                res = await recover_super_admin(
                    session,
                    new_email=args.new_email,
                    new_google_sub=args.new_sub,
                    full_name=args.name,
                    reason=args.reason,
                    confirm=args.confirm,
                )
                await session.commit()
                print(
                    json.dumps(
                        {
                            "status": "recovered",
                            "user_id": str(res.user.id),
                            "email": res.user.email,
                            "google_sub_pinned": res.sub_pinned,
                        },
                        indent=2,
                    )
                )
                return 0
    finally:
        await engine.dispose()
    return 1


def main() -> None:
    parser = argparse.ArgumentParser(description="Manage AUREVIA's exclusive Super Admin.")
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("status", help="Inspect Super Admin config and admin database state.")

    p_prov = sub.add_parser("provision", help="Provision or promote AUREVIA_SUPER_ADMIN_EMAIL.")
    p_prov.add_argument("--name", default="AUREVIA Super Admin", help="Display name if creating.")
    p_prov.add_argument(
        "--demote-other-admins",
        action="store_true",
        help="Demote any legacy/seeded non-super admins to guest.",
    )

    p_rec = sub.add_parser("recover", help="Rotate Super Admin identity cleanly.")
    p_rec.add_argument("--new-email", required=True, help="Authorized recovery Google email.")
    p_rec.add_argument("--new-sub", default=None, help="Optional verified Google sub to pin.")
    p_rec.add_argument("--name", default="AUREVIA Super Admin", help="Display name if creating.")
    p_rec.add_argument("--reason", required=True, help="Audit reason for recovery.")
    p_rec.add_argument("--confirm", action="store_true", help="Explicit confirmation flag.")

    args = parser.parse_args()
    raise SystemExit(asyncio.run(_run(args)))


if __name__ == "__main__":
    main()
