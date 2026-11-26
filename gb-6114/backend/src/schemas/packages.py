from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator


def _coerce_run_ids(value: Any) -> list[int]:
    if value is None:
        return []
    if not isinstance(value, (list, tuple, set)):
        value = [value]
    ids: list[int] = []
    for item in value:
        run_id = int(item)
        if run_id > 0 and run_id not in ids:
            ids.append(run_id)
    return ids[:100]


class PackageWriteInput(BaseModel):
    model_config = ConfigDict(extra="ignore")

    title: str | None = Field(default=None, min_length=1, max_length=120)
    note: str | None = Field(default=None, max_length=500)
    run_ids: list[int] = Field(default_factory=list, max_length=100)

    @model_validator(mode="before")
    @classmethod
    def accept_known_aliases(cls, data: Any) -> Any:
        if isinstance(data, dict):
            aliases = ("batch_ids", "runIds", "batchIds", "batches")
            if "run_ids" not in data:
                for alias in aliases:
                    if alias in data:
                        data["run_ids"] = data[alias]
                        break
            if "name" in data and "title" not in data:
                data["title"] = data["name"]
        return data

    @model_validator(mode="after")
    def normalize(self):
        self.run_ids = _coerce_run_ids(self.run_ids)
        if self.title is not None:
            self.title = self.title.strip() or None
        if self.note is not None:
            self.note = self.note.strip()
            if len(self.note) < 3:
                # Draft notes are optional, but a supplied note follows the
                # same minimum readable length as review notes.
                self.note = None if not self.note else self.note
        return self


class PackagePatchInput(BaseModel):
    model_config = ConfigDict(extra="ignore")

    title: str | None = Field(default=None, min_length=1, max_length=120)
    note: str | None = Field(default=None, max_length=500)
    run_ids: list[int] | None = Field(default=None, max_length=100)

    @model_validator(mode="before")
    @classmethod
    def accept_known_aliases(cls, data: Any) -> Any:
        if isinstance(data, dict):
            aliases = ("batch_ids", "runIds", "batchIds", "batches")
            if "run_ids" not in data:
                for alias in aliases:
                    if alias in data:
                        data["run_ids"] = data[alias]
                        break
            if "name" in data and "title" not in data:
                data["title"] = data["name"]
        return data

    @model_validator(mode="after")
    def normalize(self):
        if self.run_ids is not None:
            self.run_ids = _coerce_run_ids(self.run_ids)
        if self.title is not None:
            self.title = self.title.strip() or None
        if self.note is not None:
            self.note = self.note.strip()
        return self


class PackageRunMutation(BaseModel):
    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    run_id: int | None = Field(default=None, alias="runId")
    batch_id: int | None = Field(default=None, alias="batchId")

    @property
    def id(self) -> int:
        value = self.run_id or self.batch_id
        if value is None:
            raise ValueError("run_id is required")
        return value


class PackageEntry(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: int
    code: str
    title: str
    note: str | None = None
    status: str
    run_ids: list[int] = Field(default_factory=list)
    batches: list[dict[str, Any]] = Field(default_factory=list)
    runs: list[dict[str, Any]] = Field(default_factory=list)
    created_by: str
    created_at: int
    updated_at: int | None = None
    issued_by: str | None = None
    issued_at: int | None = None
    digest: str | None = None
    certificate: dict[str, Any] | None = None
    ready: bool = False
    issuable: bool = False
    can_edit: bool = False
    problems: list[dict[str, Any]] = Field(default_factory=list)
    conflicts: list[dict[str, Any]] = Field(default_factory=list)
