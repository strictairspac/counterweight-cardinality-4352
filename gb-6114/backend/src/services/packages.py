from time import time
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import delete, insert, select, update
from sqlalchemy.exc import IntegrityError

from src.constants.job_state import JobState
from src.constants.package_state import PackageState
from src.models.cases import cases
from src.models.packages import official_run_allocations, package_runs, packages
from src.models.reviews import reviews
from src.models.runs import runs
from src.services import audit
from src.utils.serial import content_digest


def _now() -> int:
    return int(time())


def _clean_ids(values) -> list[int]:
    ids: list[int] = []
    for value in values or []:
        run_id = int(value)
        if run_id > 0 and run_id not in ids:
            ids.append(run_id)
    return ids[:100]


def _number(value):
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return value
    if value is None:
        return None
    try:
        text = str(value).replace(",", "").strip()
        if not text:
            return None
        number = float(text)
        return int(number) if number.is_integer() else round(number, 2)
    except (TypeError, ValueError):
        return None


def _ordered_ids(db, package_id: int) -> list[int]:
    rows = db.execute(
        select(package_runs.c.run_id)
        .where(package_runs.c.package_id == package_id)
        .order_by(package_runs.c.position.asc(), package_runs.c.run_id.asc())
    ).scalars()
    return list(rows)


def _run_map(db, run_ids: list[int], lock: bool = False) -> dict[int, dict]:
    if not run_ids:
        return {}
    statement = (
        select(
            runs,
            cases.c.code.label("case_code"),
            cases.c.title.label("case_title"),
        )
        .join(cases, cases.c.id == runs.c.case_id)
        .where(runs.c.id.in_(run_ids))
        .order_by(runs.c.id.asc())
    )
    if lock:
        statement = statement.with_for_update()
    rows = db.execute(statement).mappings().all()
    return {int(row["id"]): dict(row) for row in rows}


def _allocation_map(db, run_ids: list[int], lock: bool = False) -> dict[int, dict]:
    if not run_ids:
        return {}
    statement = (
        select(
            official_run_allocations,
            packages.c.code.label("package_code"),
            packages.c.title.label("package_title"),
            packages.c.status.label("package_status"),
            packages.c.issued_by.label("package_issued_by"),
            packages.c.issued_at.label("package_issued_at"),
        )
        .join(packages, packages.c.id == official_run_allocations.c.package_id)
        .where(official_run_allocations.c.run_id.in_(run_ids))
    )
    if lock:
        statement = statement.with_for_update()
    rows = db.execute(statement).mappings().all()
    return {int(row["run_id"]): dict(row) for row in rows}


def _review_map(db, run_ids: list[int]) -> dict[int, dict]:
    if not run_ids:
        return {}
    rows = db.execute(select(reviews).where(reviews.c.run_id.in_(run_ids))).mappings().all()
    return {int(row["run_id"]): dict(row) for row in rows}


def _difference(actual, estimate):
    if actual is None or estimate is None:
        return None
    return round(float(actual) - float(estimate), 2)


def reconcile_rows(result: dict | None) -> tuple[list[dict], dict]:
    source_rows = list((result or {}).get("rows") or [])
    reconciled: list[dict] = []
    totals = {
        "check_count": len(source_rows),
        "actual_count": 0.0,
        "independent_estimate": 0.0,
        "joint_estimate": 0.0,
        "independent_difference": 0.0,
        "joint_difference": 0.0,
        "independent_abs_difference": 0.0,
        "joint_abs_difference": 0.0,
    }
    has_values = False

    for source in source_rows:
        row = dict(source)
        actual = _number(row.get("数据库实测", row.get("actual_count", row.get("actual"))))
        independent = _number(row.get("独立估算", row.get("independent_estimate")))
        joint = _number(row.get("联合估算", row.get("joint_estimate")))
        independent_diff = _difference(actual, independent)
        joint_diff = _difference(actual, joint)

        independent_abs = abs(independent_diff) if independent_diff is not None else None
        joint_abs = abs(joint_diff) if joint_diff is not None else None
        row.update({
            "actual_count": actual,
            "actual_pieces": actual,
            "实测件数": actual,
            "independent_estimate": independent,
            "joint_estimate": joint,
            "independent_difference": independent_diff,
            "joint_difference": joint_diff,
            "independent_variance": independent_diff,
            "joint_variance": joint_diff,
            "difference_independent": independent_diff,
            "difference_joint": joint_diff,
            "独立估算差额": independent_diff,
            "联合估算差额": joint_diff,
            "independent_abs_difference": independent_abs,
            "joint_abs_difference": joint_abs,
            "independent_gap": independent_abs,
            "joint_gap": joint_abs,
            "独立估算绝对差额": independent_abs,
            "联合估算绝对差额": joint_abs,
        })
        reconciled.append(row)

        if actual is not None:
            totals["actual_count"] += actual
            has_values = True
        if independent is not None:
            totals["independent_estimate"] += independent
        if joint is not None:
            totals["joint_estimate"] += joint
        if independent_diff is not None:
            totals["independent_difference"] += independent_diff
            totals["independent_abs_difference"] += abs(independent_diff)
        if joint_diff is not None:
            totals["joint_difference"] += joint_diff
            totals["joint_abs_difference"] += abs(joint_diff)

    if has_values:
        for key in list(totals):
            if key == "check_count":
                continue
            value = totals[key]
            totals[key] = int(value) if float(value).is_integer() else round(value, 2)
    else:
        totals["actual_count"] = None
    return reconciled, totals


def _conflict_for(allocation: dict, current_package_id: int) -> dict | None:
    if not allocation or int(allocation["package_id"]) == current_package_id:
        return None
    return {
        "run_id": int(allocation["run_id"]),
        "package_id": int(allocation["package_id"]),
        "package_code": allocation.get("package_code"),
        "package_title": allocation.get("package_title"),
        "status": allocation.get("package_status"),
        "issued_by": allocation.get("package_issued_by"),
        "issued_at": allocation.get("package_issued_at"),
    }


def _build_batches(db, package_id: int, run_ids: list[int]) -> tuple[list[dict], list[dict], list[dict]]:
    run_map = _run_map(db, run_ids)
    allocation_map = _allocation_map(db, run_ids)
    review_map = _review_map(db, run_ids)
    batches: list[dict] = []
    problems: list[dict] = []
    conflicts: list[dict] = []

    for run_id in run_ids:
        run = run_map.get(run_id)
        if run is None:
            problem = {"run_id": run_id, "status": "missing", "message": "执行批次不存在"}
            problems.append(problem)
            batches.append({"id": run_id, "run_id": run_id, "status": "missing", "problems": [problem]})
            continue

        result = run.get("result")
        ready = run.get("status") == JobState.DONE and bool(result)
        reconciliation, totals = reconcile_rows(result)
        allocation = allocation_map.get(run_id)
        conflict = _conflict_for(allocation, package_id)
        if conflict:
            conflicts.append(conflict)

        problem = None
        if run.get("status") != JobState.DONE:
            problem = {
                "run_id": run_id,
                "status": run.get("status"),
                "message": run.get("failure") or f"批次状态为 {run.get('status')}，尚未成功",
            }
            problems.append(problem)
        elif not result:
            problem = {"run_id": run_id, "status": run.get("status"), "message": "批次缺少可核对结果"}
            problems.append(problem)

        batch = dict(run)
        batch.update({
            "run_id": int(run["id"]),
            "ready": ready,
            "problem": problem,
            "reconciliation_rows": reconciliation,
            "reconciliation": reconciliation,
            "difference_rows": reconciliation,
            "differences": reconciliation,
            "totals": totals,
            "reconciliation_totals": totals,
            "difference_total": totals,
            "actual_count": totals.get("actual_count"),
            "actual_pieces": totals.get("actual_count"),
            "independent_difference_total": totals.get("independent_difference"),
            "joint_difference_total": totals.get("joint_difference"),
            "independent_abs_difference_total": totals.get("independent_abs_difference"),
            "joint_abs_difference_total": totals.get("joint_abs_difference"),
            "review": review_map.get(run_id),
            "official_package": {
                "package_id": int(allocation["package_id"]),
                "package_code": allocation.get("package_code"),
                "package_title": allocation.get("package_title"),
                "issued_by": allocation.get("issued_by"),
                "issued_at": allocation.get("issued_at"),
            } if allocation else None,
            "official_package_id": int(allocation["package_id"]) if allocation else None,
            "official_package_code": allocation.get("package_code") if allocation else None,
            "locked_by_other": bool(conflict),
        })
        batches.append(batch)

    return batches, problems, conflicts


def get(db, package_id: int) -> dict:
    package = db.execute(select(packages).where(packages.c.id == package_id)).mappings().first()
    if package is None:
        raise HTTPException(404, "对账包不存在")
    entry = dict(package)
    entry["name"] = entry.get("title")
    run_ids = _ordered_ids(db, package_id)
    batches, problems, conflicts = _build_batches(db, package_id, run_ids)
    is_issued = entry.get("status") == PackageState.ISSUED
    entry.update({
        "state": entry.get("status"),
        "issued": is_issued,
        "certified": is_issued,
        "official": is_issued,
        "run_ids": run_ids,
        "batch_ids": run_ids,
        "batches": batches,
        "runs": batches,
        "problems": problems,
        "conflicts": conflicts,
        "ready": bool(run_ids) and not problems,
        "issuable": bool(run_ids) and not problems and not conflicts,
        "can_edit": entry.get("status") == PackageState.DRAFT,
        "draft": entry.get("status") == PackageState.DRAFT,
    })
    return entry


def list_entries(db) -> list[dict]:
    rows = db.execute(select(packages.c.id).order_by(packages.c.id.desc()).limit(100)).scalars().all()
    return [get(db, package_id) for package_id in rows]


def _assert_runs_exist(db, run_ids: list[int]):
    if not run_ids:
        return
    found = set(db.execute(select(runs.c.id).where(runs.c.id.in_(run_ids))).scalars().all())
    missing = [run_id for run_id in run_ids if run_id not in found]
    if missing:
        raise HTTPException(404, f"执行批次不存在：{', '.join(map(str, missing))}")


def _replace_runs(db, package_id: int, run_ids: list[int]):
    db.execute(delete(package_runs).where(package_runs.c.package_id == package_id))
    if run_ids:
        db.execute(insert(package_runs), [
            {"package_id": package_id, "run_id": run_id, "position": position, "added_at": _now()}
            for position, run_id in enumerate(run_ids)
        ])


def create(db, data, actor: str) -> dict:
    payload = data.model_dump(exclude_unset=True) if hasattr(data, "model_dump") else dict(data)
    run_ids = _clean_ids(payload.get("run_ids") or payload.get("batch_ids") or [])
    _assert_runs_exist(db, run_ids)
    title = (payload.get("title") or "").strip() or f"交接班对账包 {_now()}"
    note = (payload.get("note") or "").strip() or None
    now = _now()
    change = db.execute(insert(packages).values(
        code=f"PKG-{uuid4().hex[:12].upper()}",
        title=title[:120],
        note=note,
        status=PackageState.DRAFT,
        created_by=actor,
        created_at=now,
        updated_at=now,
    ))
    package_id = int(change.inserted_primary_key[0])
    _replace_runs(db, package_id, run_ids)
    audit.record(db, "create_package", actor, "package", package_id)
    return get(db, package_id)


def update_package(db, package_id: int, data, actor: str) -> dict:
    package = db.execute(
        select(packages.c.id, packages.c.status).where(packages.c.id == package_id).with_for_update()
    ).mappings().first()
    if package is None:
        raise HTTPException(404, "对账包不存在")
    if package["status"] == PackageState.ISSUED:
        raise HTTPException(409, "正式件已出证，不能改批；请新建对账包或复制原包后调整")

    payload = data.model_dump(exclude_unset=True) if hasattr(data, "model_dump") else dict(data)
    values = {"updated_at": _now()}
    if "title" in payload:
        title = (payload.get("title") or "").strip()
        if not title:
            raise HTTPException(422, "对账包名称不能为空")
        values["title"] = title[:120]
    if "note" in payload:
        values["note"] = (payload.get("note") or "").strip() or None

    db.execute(update(packages).where(packages.c.id == package_id).values(**values))

    if "run_ids" in payload and payload["run_ids"] is not None:
        run_ids = _clean_ids(payload["run_ids"])
        _assert_runs_exist(db, run_ids)
        _replace_runs(db, package_id, run_ids)

    audit.record(db, "update_package", actor, "package", package_id)
    return get(db, package_id)


def add_run(db, package_id: int, run_id: int, actor: str) -> dict:
    run_ids = _ordered_ids(db, package_id)
    if run_id not in run_ids:
        run_ids.append(run_id)
    from src.schemas.packages import PackagePatchInput

    return update_package(db, package_id, PackagePatchInput(run_ids=run_ids), actor)


def remove_run(db, package_id: int, run_id: int, actor: str) -> dict:
    run_ids = [value for value in _ordered_ids(db, package_id) if value != run_id]
    from src.schemas.packages import PackagePatchInput

    return update_package(db, package_id, PackagePatchInput(run_ids=run_ids), actor)


def _package_totals(batches: list[dict]) -> dict:
    total = {
        "batch_count": len(batches),
        "successful_batch_count": sum(1 for batch in batches if batch.get("ready")),
        "check_count": 0,
        "actual_count": 0.0,
        "independent_estimate": 0.0,
        "joint_estimate": 0.0,
        "independent_difference": 0.0,
        "joint_difference": 0.0,
        "independent_abs_difference": 0.0,
        "joint_abs_difference": 0.0,
    }
    actual_seen = False
    for batch in batches:
        batch_totals = batch.get("totals") or {}
        total["check_count"] += int(batch_totals.get("check_count") or 0)
        for key in (
            "actual_count", "independent_estimate", "joint_estimate",
            "independent_difference", "joint_difference",
            "independent_abs_difference", "joint_abs_difference",
        ):
            value = batch_totals.get(key)
            if value is not None:
                total[key] += value
                if key == "actual_count":
                    actual_seen = True
    if not actual_seen:
        total["actual_count"] = None
    else:
        for key, value in list(total.items()):
            if key.endswith("count") and key not in {"actual_count"}:
                continue
            if isinstance(value, float):
                total[key] = int(value) if value.is_integer() else round(value, 2)
    return total


def _conflict_error(db, run_ids: list[int], package_id: int):
    allocation_map = _allocation_map(db, run_ids, lock=True)
    conflicts = [
        conflict for run_id in run_ids
        if (conflict := _conflict_for(allocation_map.get(run_id), package_id))
    ]
    if not conflicts:
        return None
    return HTTPException(
        status_code=409,
        detail={
            "code": "run_already_certified",
            "message": "同一执行批次只能归一份正式件；请移除或更换冲突批次后再出证",
            "conflicts": conflicts,
        },
    )


def issue(db, package_id: int, actor: str) -> dict:
    package = db.execute(
        select(packages).where(packages.c.id == package_id).with_for_update()
    ).mappings().first()
    if package is None:
        raise HTTPException(404, "对账包不存在")
    if package["status"] == PackageState.ISSUED:
        # Retrying an interrupted/lost issue response is idempotent. The
        # original stored certificate is returned and downloaded unchanged.
        return get(db, package_id)

    run_ids = _ordered_ids(db, package_id)
    if not run_ids:
        raise HTTPException(409, detail={
            "code": "empty_package",
            "message": "对账包至少选择一个执行批次后才能出证",
        })

    run_map = _run_map(db, run_ids, lock=True)
    problems = []
    for run_id in run_ids:
        run = run_map.get(run_id)
        if run is None:
            problems.append({"run_id": run_id, "status": "missing", "message": "执行批次不存在"})
        elif run.get("status") != JobState.DONE:
            problems.append({
                "run_id": run_id,
                "status": run.get("status"),
                "message": run.get("failure") or f"批次状态为 {run.get('status')}，尚未成功",
            })
        elif not run.get("result"):
            problems.append({"run_id": run_id, "status": run.get("status"), "message": "批次缺少可核对结果"})
    if problems:
        raise HTTPException(409, detail={
            "code": "batches_not_successful",
            "message": "所选批次未全部成功；草稿可以保留，但不能出证",
            "problems": problems,
        })

    conflict_error = _conflict_error(db, run_ids, package_id)
    if conflict_error:
        raise conflict_error

    now = _now()
    try:
        with db.begin_nested():
            db.execute(insert(official_run_allocations), [
                {"run_id": run_id, "package_id": package_id, "issued_by": actor, "issued_at": now}
                for run_id in sorted(run_ids)
            ])
    except IntegrityError as exc:
        conflict_error = _conflict_error(db, run_ids, package_id)
        if conflict_error:
            raise conflict_error from exc
        raise HTTPException(409, "出证冲突，请刷新后重试") from exc

    detailed = get(db, package_id)
    snapshot = {
        "document_type": "shift_reconciliation_certificate",
        "schema_version": "gb-6114.reconciliation-package.v1",
        "generated_at": now,
        "package": {
            "id": package_id,
            "code": detailed["code"],
            "title": detailed["title"],
            "note": detailed.get("note"),
            "status": PackageState.ISSUED,
            "created_by": detailed["created_by"],
            "created_at": detailed["created_at"],
            "issued_by": actor,
            "issued_at": now,
        },
        "run_ids": run_ids,
        "batch_ids": run_ids,
        "batches": detailed["batches"],
        "totals": _package_totals(detailed["batches"]),
        "statement": "本正式件中的执行批次已全部成功；同一批次不再归入其他正式对账件。",
    }
    digest = content_digest(snapshot)
    certificate = {**snapshot, "digest": digest}
    db.execute(update(packages).where(packages.c.id == package_id).values(
        status=PackageState.ISSUED,
        issued_by=actor,
        issued_at=now,
        updated_at=now,
        certificate=certificate,
        digest=digest,
    ))
    audit.record(db, "issue_package", actor, "package", package_id)
    return get(db, package_id)


RECOVERY_STATES = {
    PackageState.ISSUING.value,
    "interrupted",
    "certifying",
    "recovery_pending",
}


def recover_one(db, package_id: int, actor: str = "system") -> dict:
    package = db.execute(select(packages).where(packages.c.id == package_id).with_for_update()).mappings().first()
    if package is None:
        raise HTTPException(404, "对账包不存在")
    if package["status"] == PackageState.ISSUED:
        return get(db, package_id)

    claim_count = db.scalar(
        select(official_run_allocations.c.run_id)
        .where(official_run_allocations.c.package_id == package_id)
        .limit(1)
    )
    has_certificate = bool(package.get("certificate") and package.get("digest"))
    if package["status"] not in RECOVERY_STATES and claim_count is None and not has_certificate:
        return get(db, package_id)

    if has_certificate:
        db.execute(update(packages).where(packages.c.id == package_id).values(
            status=PackageState.ISSUED, updated_at=_now()
        ))
        audit.record(db, "recover_package", actor, "package", package_id)
        return get(db, package_id)

    db.execute(delete(official_run_allocations).where(
        official_run_allocations.c.package_id == package_id
    ))
    db.execute(update(packages).where(packages.c.id == package_id).values(
        status=PackageState.DRAFT, updated_at=_now()
    ))
    audit.record(db, "recover_package", actor, "package", package_id)
    return get(db, package_id)


def recover_stale(db) -> list[int]:
    stale_ids = list(db.execute(
        select(packages.c.id).where(packages.c.status.in_(tuple(RECOVERY_STATES)))
    ).scalars())
    for package_id in stale_ids:
        recover_one(db, package_id)
    return stale_ids
