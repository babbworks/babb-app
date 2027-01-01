"""What each screen shows, worked out from the services' answers."""
import datetime
import decimal
import re

from babb_app.station import Problem

WEEKDAYS = ("monday", "tuesday", "wednesday", "thursday", "friday",
            "saturday", "sunday")


def weekday(name):
    """A date that falls on that day, to count weeks from."""
    return datetime.date(2026, 1, 5) + datetime.timedelta(WEEKDAYS.index(name))


def things(station, kind=None):
    extra = {"kind": kind} if kind else {}
    return station.read("records/list", **extra)["items"]


def names(station):
    return {t["id"]: t["name"] for t in things(station)}


def find(items, wanted, what="thing"):
    """One item by name, or by the start of its id."""
    found = [i for i in items if i.get("name") == wanted] or [
        i for i in items if i.get("kind") and i.get("id")
        and code_of(i["id"]) == wanted.upper()] or [
        i for i in items if len(wanted) >= 8
        and i["id"].removeprefix("sha256:").startswith(wanted)]
    if len(found) != 1:
        raise Problem(f"{len(found)} {what}s match {wanted!r}; "
                      "use one name or the start of its id")
    return found[0]


def code_of(ident):
    from genero import core  # Assemble's router
    return core.code_of(ident)


def participants(station):
    return station.read("genero/participants")["items"]


def routing(station):
    found = station.read("genero/list")
    return {"routes": found["routes"], "rules": found["rules"]}


def jobs(station):
    return station.read("jobs/list")["items"]


def incoming(station):
    """Reports and returns that wait for the owner."""
    waiting = station.read("register/digest")
    reports = {r["id"]: r for r in station.read("jobs/reports")["items"]}
    return {"reports": [reports[i] for i in waiting["reports_waiting"]
                        if not reports[i].get("set_aside")],
            "returns": waiting["unreviewed_returns"]}


def clashes(station):
    """Pairs of time entries for one person over the same time, not yet chosen
    between: A entered for them, B their own."""
    rows = {r["id"]: r for r in station.read("jobs/reports")["items"]}
    pairs = {tuple(sorted((r["id"], o))) for r in rows.values()
             for o in r.get("clash", ())}
    out = [sorted((rows[a], rows[b]),
                  key=lambda r: (r["by"] == r["for"], r["start"]))
           for a, b in pairs]
    return sorted(out, key=lambda p: (p[0]["start"], p[0]["id"]))


def cents(text):
    """'12.5' as 1250. Exact: never through a float."""
    if not re.fullmatch(r"\d{1,12}(\.\d{1,2})?", text, re.ASCII):
        raise Problem("an amount is written like 12.50")
    return int(decimal.Decimal(text) * 100)


def money(amount):
    sign, amount = "-" if amount < 0 else "", abs(amount)
    return f"{sign}{amount // 100}.{amount % 100:02}"


def account(leg):
    return leg["category"] + (f":{leg['account']}" if leg["account"] else "")


def phrases():
    from money.phrases import PHRASES  # Assemble's table
    return [{"id": i, "name": e[4]} for i, e in sorted(PHRASES.items())]
