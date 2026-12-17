"""Admin CLI: python -m backend.manage <command>."""
import argparse
import getpass
import sys
from datetime import date
from pathlib import Path

from sqlalchemy import select

from . import snapshots, workbook
from .db import SessionLocal
from .models import Role, User
from .schemas import UserCreate
from .security import hash_password

def create_user(args):
    password = args.password or getpass.getpass("Kata sandi: ")
    body = UserCreate(username=args.username, full_name=args.full_name, role=Role(args.role), password=password)
    with SessionLocal() as db:
        if db.scalar(select(User.id).where(User.username == body.username)):
            sys.exit(f"User {body.username} sudah ada.")
        db.add(User(username=body.username, full_name=body.full_name, role=body.role, password_hash=hash_password(password)))
        db.commit()
    print(f"User {body.username} ({body.role.value}) dibuat.")


def import_workbook(args):
    snapshot_date = date.fromisoformat(args.date)
    dataset = workbook.parse(Path(args.path).read_bytes(), args.date)
    with SessionLocal() as db:
        snapshots.save(db, dataset, snapshot_date)
        db.commit()
    print(f"Snapshot {snapshot_date} diimpor: {snapshots.counts(dataset)}")


def main():
    parser = argparse.ArgumentParser(prog="python -m backend.manage")
    commands = parser.add_subparsers(required=True)

    user = commands.add_parser("create-user", help="Buat pengguna")
    user.add_argument("username")
    user.add_argument("--role", choices=[r.value for r in Role], required=True)
    user.add_argument("--full-name", default="")
    user.add_argument("--password", help="Tanpa opsi ini kata sandi diminta secara interaktif")
    user.set_defaults(run=create_user)

    book = commands.add_parser("import-workbook", help="Impor workbook Database for Dashboard Asset Wellness sebagai snapshot")
    book.add_argument("path")
    book.add_argument("--date", required=True, help="Tanggal snapshot (YYYY-MM-DD)")
    book.set_defaults(run=import_workbook)

    args = parser.parse_args()
    args.run(args)


if __name__ == "__main__":
    main()
