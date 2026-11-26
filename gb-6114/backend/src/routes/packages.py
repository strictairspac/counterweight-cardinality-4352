from fastapi import APIRouter, Depends, HTTPException, Response

from src.config.resources import engine
from src.controllers.access import editor, identity
from src.controllers.workbench import (
    add_package_run,
    change_package,
    issue_package,
    new_package,
    recover_package,
    recover_packages,
    remove_package_run,
)
from src.schemas.packages import PackageEntry, PackagePatchInput, PackageWriteInput, PackageRunMutation
from src.services import packages as package_service
from src.utils.serial import canonical_json

router = APIRouter(tags=["Reconciliation packages"], dependencies=[Depends(identity)])


@router.get("", response_model=list[PackageEntry])
def list_packages(status: str | None = None):
    with engine.connect() as db:
        entries = package_service.list_entries(db)
    if status:
        entries = [entry for entry in entries if entry["status"] == status]
    return entries


@router.post("", response_model=PackageEntry, status_code=201, dependencies=[Depends(editor)])
def create_package(form: PackageWriteInput, user=Depends(editor)):
    return new_package(form, user)


@router.post("/recover", dependencies=[Depends(editor)])
def recover_all_packages(user=Depends(editor)):
    return recover_packages(user)


@router.post("/recover-stale", dependencies=[Depends(editor)])
def recover_stale_packages(user=Depends(editor)):
    return recover_packages(user)


@router.post("/recovery", dependencies=[Depends(editor)])
def recovery_all_packages(user=Depends(editor)):
    return recover_packages(user)


@router.get("/{package_id}", response_model=PackageEntry)
def package_detail(package_id: int):
    with engine.connect() as db:
        return package_service.get(db, package_id)


@router.put("/{package_id}", response_model=PackageEntry, dependencies=[Depends(editor)])
def replace_package(package_id: int, form: PackagePatchInput, user=Depends(editor)):
    return change_package(package_id, form, user)


@router.patch("/{package_id}", response_model=PackageEntry, dependencies=[Depends(editor)])
def update_package(package_id: int, form: PackagePatchInput, user=Depends(editor)):
    return change_package(package_id, form, user)


@router.post("/{package_id}/runs", response_model=PackageEntry, status_code=201, dependencies=[Depends(editor)])
def add_run(package_id: int, form: PackageRunMutation, user=Depends(editor)):
    run_id = form.run_id or form.batch_id
    if run_id is None:
        raise HTTPException(422, "run_id 或 batch_id 为必填项")
    return add_package_run(package_id, run_id, user)


@router.post("/{package_id}/batches", response_model=PackageEntry, status_code=201, dependencies=[Depends(editor)])
def add_batch(package_id: int, form: PackageRunMutation, user=Depends(editor)):
    run_id = form.run_id or form.batch_id
    if run_id is None:
        raise HTTPException(422, "run_id 或 batch_id 为必填项")
    return add_package_run(package_id, run_id, user)


@router.delete("/{package_id}/runs/{run_id}", response_model=PackageEntry, dependencies=[Depends(editor)])
def delete_run(package_id: int, run_id: int, user=Depends(editor)):
    return remove_package_run(package_id, run_id, user)


@router.delete("/{package_id}/batches/{run_id}", response_model=PackageEntry, dependencies=[Depends(editor)])
def delete_batch(package_id: int, run_id: int, user=Depends(editor)):
    return remove_package_run(package_id, run_id, user)


@router.put("/{package_id}/runs", response_model=PackageEntry, dependencies=[Depends(editor)])
def replace_runs(package_id: int, form: PackagePatchInput, user=Depends(editor)):
    return change_package(package_id, form, user)


@router.patch("/{package_id}/runs", response_model=PackageEntry, dependencies=[Depends(editor)])
def patch_runs(package_id: int, form: PackagePatchInput, user=Depends(editor)):
    return change_package(package_id, form, user)


@router.put("/{package_id}/batches", response_model=PackageEntry, dependencies=[Depends(editor)])
def replace_batches(package_id: int, form: PackagePatchInput, user=Depends(editor)):
    return change_package(package_id, form, user)


@router.patch("/{package_id}/batches", response_model=PackageEntry, dependencies=[Depends(editor)])
def patch_batches(package_id: int, form: PackagePatchInput, user=Depends(editor)):
    return change_package(package_id, form, user)


@router.post("/{package_id}/issue", response_model=PackageEntry, dependencies=[Depends(editor)])
def issue(package_id: int, user=Depends(editor)):
    return issue_package(package_id, user)


@router.post("/{package_id}/issue-certificate", response_model=PackageEntry, dependencies=[Depends(editor)])
def issue_certificate_named(package_id: int, user=Depends(editor)):
    return issue_package(package_id, user)


@router.post("/{package_id}/cert", response_model=PackageEntry, dependencies=[Depends(editor)])
def cert(package_id: int, user=Depends(editor)):
    return issue_package(package_id, user)


@router.post("/{package_id}/submit", response_model=PackageEntry, dependencies=[Depends(editor)])
def submit_package(package_id: int, user=Depends(editor)):
    return issue_package(package_id, user)


@router.post("/{package_id}/certify", response_model=PackageEntry, dependencies=[Depends(editor)])
def certify(package_id: int, user=Depends(editor)):
    return issue_package(package_id, user)


@router.post("/{package_id}/sign", response_model=PackageEntry, dependencies=[Depends(editor)])
def sign_package(package_id: int, user=Depends(editor)):
    return issue_package(package_id, user)


@router.post("/{package_id}/review", response_model=PackageEntry, dependencies=[Depends(editor)])
def review_package(package_id: int, user=Depends(editor)):
    return issue_package(package_id, user)


@router.post("/{package_id}/certificate", response_model=PackageEntry, dependencies=[Depends(editor)])
def issue_certificate(package_id: int, user=Depends(editor)):
    return issue_package(package_id, user)


@router.post("/{package_id}/recover", response_model=PackageEntry, dependencies=[Depends(editor)])
def recover_one_package(package_id: int, user=Depends(editor)):
    return recover_package(package_id, user)


@router.post("/{package_id}/resume", response_model=PackageEntry, dependencies=[Depends(editor)])
def resume_package(package_id: int, user=Depends(editor)):
    return recover_package(package_id, user)


@router.post("/{package_id}/recovery", response_model=PackageEntry, dependencies=[Depends(editor)])
def recovery_package(package_id: int, user=Depends(editor)):
    return recover_package(package_id, user)


@router.post("/{package_id}/restore", response_model=PackageEntry, dependencies=[Depends(editor)])
def restore_package(package_id: int, user=Depends(editor)):
    return recover_package(package_id, user)


@router.get("/{package_id}/certificate")
def certificate_detail(package_id: int):
    with engine.connect() as db:
        package = package_service.get(db, package_id)
        if package["status"] != "issued" or not package.get("certificate"):
            return package
        return package["certificate"]


def _download(package_id: int):
    with engine.connect() as db:
        package = package_service.get(db, package_id)
        if package["status"] != "issued" or not package.get("certificate"):
            raise HTTPException(409, "对账包尚未出证，没有可下载的正式件")
        document = package["certificate"]
    filename = f"reconciliation-package-{package_id}.json"
    return Response(
        canonical_json(document),
        media_type="application/json",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


@router.get("/{package_id}/export")
def export_package(package_id: int):
    return _download(package_id)


@router.get("/{package_id}/download")
def download_package(package_id: int):
    return _download(package_id)


@router.get("/{package_id}/certificate/download")
def download_certificate(package_id: int):
    return _download(package_id)
