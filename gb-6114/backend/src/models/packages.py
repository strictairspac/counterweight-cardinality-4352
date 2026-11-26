from sqlalchemy import JSON, BigInteger, Column, ForeignKey, Integer, String, Table

from .base import metadata


packages = Table(
    "reconciliation_packages",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("code", String(48), unique=True, nullable=False),
    Column("title", String(120), nullable=False),
    Column("note", String(500), nullable=True),
    Column("status", String(16), nullable=False, index=True, default="draft"),
    Column("created_by", String(48), nullable=False),
    Column("created_at", BigInteger, nullable=False),
    Column("updated_at", BigInteger, nullable=True),
    Column("issued_by", String(48), nullable=True),
    Column("issued_at", BigInteger, nullable=True),
    Column("certificate", JSON(none_as_null=True), nullable=True),
    Column("digest", String(64), nullable=True),
)


# Draft memberships may overlap freely. A run is only globally claimed by an
# official certificate through official_run_allocations.run_id primary key.
package_runs = Table(
    "reconciliation_package_runs",
    metadata,
    Column("package_id", ForeignKey("reconciliation_packages.id", ondelete="CASCADE"), primary_key=True),
    Column("run_id", ForeignKey("runs.id", ondelete="CASCADE"), primary_key=True, index=True),
    Column("position", Integer, nullable=False, default=0),
    Column("added_at", BigInteger, nullable=False),
)


official_run_allocations = Table(
    "official_run_allocations",
    metadata,
    Column("run_id", ForeignKey("runs.id", ondelete="CASCADE"), primary_key=True),
    Column("package_id", ForeignKey("reconciliation_packages.id", ondelete="CASCADE"), nullable=False, index=True),
    Column("issued_by", String(48), nullable=False),
    Column("issued_at", BigInteger, nullable=False),
)
