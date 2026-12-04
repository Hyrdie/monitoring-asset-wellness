"""Admin CLI: python -m backend.manage <command>."""
import argparse
import getpass
import gzip
import json
import sys
from datetime import date
from pathlib import Path

from sqlalchemy import select

from . import snapshots, workbook
from .db import SessionLocal
from .models import Role, User
from .schemas import UserCreate
from .security import hash_password

SEED = Path(__file__).resolve().parents[1] / "seed" / "2026-12-02.json.gz"


def create_user(args):
    password = args.password or getpass.getpass("Kata sandi: ")
    body = UserCreate(username=args.username, full_name=args.full_name, role=Role(args.role), password=password)
    with SessionLocal() as db:
        if db.scalar(select(User.id).where(User.username == body.username)):
            sys.exit(f"User {body.username} sudah ada.")
        db.add(User(username=body.username, full_name=body.full_name, role=body.role, password_hash=hash_password(password)))
        db.commit()
    print(f"User {body.username} ({body.role.value}) dibuat.")


def import_dataset(dataset, snapshot_date):
    with SessionLocal() as db:
        snapshots.save(db, dataset, snapshot_date)
        db.commit()
    print(f"Snapshot {snapshot_date} diimpor: {snapshots.counts(dataset)}")


def import_workbook(args):
    snapshot_date = date.fromisoformat(args.date)
    import_dataset(workbook.parse(Path(args.path).read_bytes(), args.date), snapshot_date)


def import_seed(args):
    with gzip.open(SEED, "rt", encoding="utf8") as f:
        dataset = json.load(f)
    import_dataset(dataset, date.fromisoformat(dataset["snapshot"]))


def main():
    parser = argparse.ArgumentParser(prog="python -m backend.manage")
    commands = parser.add_subparsers(required=True)

    user = commands.add_parser("create-user", help="Buat pengguna")
    user.add_argument("username")
    user.add_argument("--role", choices=[r.value for r in Role], required=True)
    user.add_argument("--full-name", default="")
    user.add_argument("--password", help="Tanpa opsi ini kata sandi diminta secara interaktif")
    user.set_defaults(run=create_user)

    book = commands.add_parser("import-workbook", help="Impor workbook CHECK DATA.xlsx sebagai snapshot")
    book.add_argument("path")
    book.add_argument("--date", required=True, help="Tanggal snapshot (YYYY-MM-DD)")
    book.set_defaults(run=import_workbook)

    seed = commands.add_parser("import-seed", help="Impor snapshot bawaan 2 Desember 2026")
    seed.set_defaults(run=import_seed)

    args = parser.parse_args()
    args.run(args)


if __name__ == "__main__":
    main()
