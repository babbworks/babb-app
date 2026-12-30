"""What each screen shows, worked out from the services' answers."""
from babb_app.station import Problem


def things(station, kind=None):
    extra = {"kind": kind} if kind else {}
    return station.read("records/list", **extra)["items"]


def names(station):
    return {t["id"]: t["name"] for t in things(station)}


def find(items, wanted, what="thing"):
    """One item by name, or by the start of its id."""
    found = [i for i in items if i.get("name") == wanted] or [
        i for i in items if len(wanted) >= 8
        and i["id"].removeprefix("sha256:").startswith(wanted)]
    if len(found) != 1:
        raise Problem(f"{len(found)} {what}s match {wanted!r}; "
                      "use one name or the start of its id")
    return found[0]


def jobs(station):
    return station.read("jobs/list")["items"]


def incoming(station):
    """Reports and returns that wait for the owner."""
    waiting = station.read("register/digest")
    reports = {r["id"]: r for r in station.read("jobs/reports")["items"]}
    return {"reports": [reports[i] for i in waiting["reports_waiting"]],
            "returns": waiting["unreviewed_returns"]}
