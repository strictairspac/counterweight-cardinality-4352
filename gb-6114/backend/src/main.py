import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI

from scripts.seed_demo import seed, setup_schema
from src.config.resources import engine
from src.config.settings import SEED_DEMO
from src.domain.scenario import CONFIG
from src.middlewares.errors import catch_errors
from src.middlewares.request_id import request_id
from src.routes import cases, packages, runs, session, system
from src.services.packages import recover_stale


@asynccontextmanager
async def lifespan(_app):
    setup_schema()
    with engine.begin() as db:
        recover_stale(db)
    if SEED_DEMO:
        try:
            seed()
        except Exception:
            logging.getLogger(__name__).exception("Demo seed failed")
    yield


app = FastAPI(title=CONFIG["title"], lifespan=lifespan)
app.middleware("http")(catch_errors)
app.middleware("http")(request_id)

# Literal run-scoped aliases must precede /runs/{run_id} so "handovers" is
# not parsed as a run id.
for prefix in (
    "/runs/packages",
    "/runs/handovers",
    "/runs/reconciliations",
    "/runs/reconciliation-packages",
):
    app.include_router(packages.router, prefix=prefix)

for group in (system, session, cases, runs):
    app.include_router(group.router)

for prefix in (
    "/packages",
    "/package",
    "/handovers",
    "/handover",
    "/handoff",
    "/handover-packages",
    "/handoff-packages",
    "/shift-handovers",
    "/shift_handovers",
    "/reconciliations",
    "/reconciliation-batches",
    "/reconciliation-packages",
    "/reconciliation_packages",
    "/reconciliation/packages",
    "/reconciliation",
):
    app.include_router(packages.router, prefix=prefix)
