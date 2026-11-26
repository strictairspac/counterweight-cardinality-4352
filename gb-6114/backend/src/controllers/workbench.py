from redis.exceptions import RedisError
from src.config.resources import cache, engine
from src.services import cases, packages, runs, reviews


def new_case(data, user):
    with engine.begin() as db:
        return cases.create(db, data, user["username"])


def new_run(case_id, data, user):
    with engine.begin() as db:
        run = runs.enqueue(db, case_id, data.parameter, user["username"])
    try:
        cache.lpush("workbench:wake", str(run["id"]))
        cache.ltrim("workbench:wake", 0, 99)
    except RedisError:
        # The database holds the durable queue. The worker also polls it.
        pass
    return run


def new_review(run_id, data, user):
    with engine.begin() as db:
        return reviews.sign(db, run_id, data, user["username"])


def new_package(data, user):
    with engine.begin() as db:
        return packages.create(db, data, user["username"])


def change_package(package_id, data, user):
    with engine.begin() as db:
        return packages.update_package(db, package_id, data, user["username"])


def add_package_run(package_id, run_id, user):
    with engine.begin() as db:
        return packages.add_run(db, package_id, run_id, user["username"])


def remove_package_run(package_id, run_id, user):
    with engine.begin() as db:
        return packages.remove_run(db, package_id, run_id, user["username"])


def issue_package(package_id, user):
    with engine.begin() as db:
        return packages.issue(db, package_id, user["username"])


def recover_package(package_id, user):
    with engine.begin() as db:
        return packages.recover_one(db, package_id, user["username"])


def recover_packages(user):
    with engine.begin() as db:
        ids = packages.recover_stale(db)
        entries = [packages.get(db, package_id) for package_id in ids]
    return {"recovered": ids, "packages": entries}
