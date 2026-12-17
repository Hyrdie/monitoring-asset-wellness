"""Mapping between the dashboard payload shape and the snapshot tables."""
from datetime import date, datetime

from sqlalchemy import delete, insert, select
from sqlalchemy.orm import Session

from . import workbook
from .models import DataIssue, ForcedOutage, MaximoAsset, ServiceRequest, Snapshot, UnitAsset, WorkOrder


def _dt(value):
    return datetime.fromisoformat(value) if value else None


def _iso(value):
    return value.isoformat(timespec="seconds") if value else ""


def _same(value):
    return value


def _dates(column, field):
    return column, field, _dt, _iso


# (model, payload key, [(column, payload field[, to_db, to_payload])])
_TABLES = [
    (MaximoAsset, "maximo", [
        ("kks", "kks"), ("plant", "plant"), ("unit", "unit"), ("description", "desc"), ("wellness", "wellness"),
        ("operation", "operation"), ("last_acr", "maxAcr"), ("last_mpi", "mpi"), _dates("judgement_at", "judgement"),
        _dates("install_at", "install"), ("install_raw", "installRaw"), ("program", "program"), ("last_wo", "lastWO"),
        ("judgement_wo", "judgementWO"), ("judgement_wo_status", "judgementWOStatus"), ("parent", "parent"),
        ("systems", "systems"),
    ]),
    (UnitAsset, "unitRows", [
        ("kks", "kks"), ("plant", "plant"), ("unit", "unit"), ("description", "desc"), ("sheet_wellness", "sheetWell"),
        ("last_wellness", "summaryWell"), ("sheet_acr", "sheetAcr"), ("sheet_age", "sheetAge"), ("operating_age", "operatingAge"), ("spare_parts", "spare"), ("sheet_mpi", "sheetMpi"), ("age_category", "ageCategory"), ("condition_text", "condition"), ("condition_category", "conditionCategory"), ("follow_up_points", "points"),
        ("has_fo_history", "actionFO"), ("top_acr", "top"), ("systems", "systems"),
    ]),
    (ForcedOutage, "fo", [
        ("kks", "kks"), ("plant", "plant"), ("unit", "unit"), ("system", "system"), ("description", "desc"),
        _dates("started_at", "start"), _dates("ended_at", "end"), ("mwh_losses", "mwh"), ("action_plan", "action"),
    ]),
    (ServiceRequest, "sr", [
        ("kks", "kks"), ("plant", "plant"), ("unit", "unit"), ("sr_number", "id"), ("description", "desc"),
        ("status", "status"), ("work_order", "wo"), ("work_order_status", "woStatus"), ("sr_type", "type"),
        _dates("reported_at", "date"), ("systems", "systems"),
    ]),
    (WorkOrder, "wo", [
        ("kks", "kks"), ("plant", "plant"), ("unit", "unit"), ("wo_number", "id"), ("description", "desc"),
        ("work_type", "type"), ("status", "status"), _dates("reported_at", "date"), _dates("finished_at", "finish"),
        ("sr_number", "sr"), ("systems", "systems"),
    ]),
    (DataIssue, "issues", [
        ("kind", "kind"), ("kks", "kks"), ("plant", "plant"), ("unit", "unit"), ("note", "note"), ("systems", "systems"),
    ]),
]
_TABLES = [(model, key, [c if len(c) == 4 else (*c, _same, _same) for c in cols]) for model, key, cols in _TABLES]


def save(session: Session, dataset: dict, snapshot_date: date, upload_id: int | None = None) -> Snapshot:
    """Store a parsed dataset as the snapshot for its date, replacing any existing one."""
    # Datasets parsed before LIST WO and column U existed (such as the bundled seed) lack these fields.
    dataset.setdefault("wo", [])
    for row in dataset["unitRows"]:
        row.setdefault("operatingAge", "")
        row.setdefault("spare", "")
        row.setdefault("sheetMpi", None)
        row.setdefault("ageCategory", "")
        row.setdefault("condition", "")
        row.setdefault("conditionCategory", "")
    session.execute(delete(Snapshot).where(Snapshot.snapshot_date == snapshot_date))
    snapshot = Snapshot(
        snapshot_date=snapshot_date, upload_id=upload_id, acr_cutoff=dataset["cutoff"], acr_size=dataset["size"],
        top_count=dataset["topCount"], observed_months=dataset["observedMonths"],
    )
    session.add(snapshot)
    session.flush()
    for model, key, columns in _TABLES:
        rows = [{"snapshot_id": snapshot.id, "position": position,
                 **{column: to_db(row[field]) for column, field, to_db, _ in columns}}
                for position, row in enumerate(dataset[key])]
        if rows:
            session.execute(insert(model), rows)
    return snapshot


def counts(dataset: dict) -> dict:
    return {key: len(dataset.get(key, [])) for _, key, _ in _TABLES}


def latest(session: Session) -> Snapshot | None:
    return session.scalar(select(Snapshot).order_by(Snapshot.snapshot_date.desc()).limit(1))


def by_date(session: Session, snapshot_date: date) -> Snapshot | None:
    return session.scalar(select(Snapshot).where(Snapshot.snapshot_date == snapshot_date))


def datasets(session: Session, snapshot: Snapshot) -> dict:
    result = {}
    for model, key, columns in _TABLES:
        selected = [getattr(model, column) for column, *_ in columns]
        rows = session.execute(select(*selected).where(model.snapshot_id == snapshot.id).order_by(model.position))
        result[key] = [{field: to_payload(value) for (_, field, _, to_payload), value in zip(columns, row)} for row in rows]
    for row in result["unitRows"]:
        row["wellness"] = row["summaryWell"]
    return result


def payload(session: Session, snapshot: Snapshot) -> dict:
    data = datasets(session, snapshot)
    history_rows = session.execute(
        select(Snapshot.snapshot_date, UnitAsset.kks, UnitAsset.last_wellness)
        .join(UnitAsset, UnitAsset.snapshot_id == Snapshot.id)
        .where(Snapshot.snapshot_date <= snapshot.snapshot_date)
        .order_by(Snapshot.snapshot_date, UnitAsset.position)
    )
    grouped = {}
    for snapshot_date, kks, wellness in history_rows:
        grouped.setdefault(snapshot_date.isoformat(), []).append({"kks": kks, "summaryWell": wellness})
    mpi_cutoff, mpi_size, top_mpi = workbook.mpi_top(data["unitRows"])
    return {
        "snapshot": snapshot.snapshot_date.isoformat(),
        "maximo": data["maximo"],
        "unitRows": data["unitRows"],
        "priority": workbook.priority(data["unitRows"], data["maximo"], snapshot.snapshot_date.isoformat(), data["wo"]),
        "fo": data["fo"],
        "sr": data["sr"],
        "wo": data["wo"],
        "issues": data["issues"],
        "cutoff": snapshot.acr_cutoff,
        "size": snapshot.acr_size,
        "topCount": snapshot.top_count,
        "mpiCutoff": mpi_cutoff, "mpiSize": mpi_size, "topMpiCount": top_mpi,
        "observedMonths": snapshot.observed_months,
        "history": workbook.history(grouped.items()),
    }
