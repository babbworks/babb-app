"""Command line: everything the page can do."""
import argparse
import datetime
import json
import sys
import pathlib

from babb_app import backup, bonjour, device, instance, views, web
from babb_app.station import (Problem, Station, boards, load_config, use_board)


def short(ident):
    return ident.removeprefix("sha256:")[:12]


def board_add(station, args):
    boards(station)
    result = station.writer("/api/writer/provision", {
        "board": args.name, "owner": station.config["owner"],
        "parent": args.under or station.config["board"],
        "own_log": args.own_log})
    if result.get("status") != "accepted":
        result = {"status": result.get("status", "refused"),
                  "reason": result.get("error") or result}
    if as_json(args, result):
        return 0 if result["status"] == "accepted" else 1
    return outcome(result, f"board {args.name}")


def board_list(station, args):
    rows = boards(station)
    if as_json(args, {"status": "read", "current": station.config["board"],
                      "items": rows}):
        return 0
    known = {r["board"] for r in rows}

    def show_under(parent, depth):
        for r in rows:
            if (r["parent"] if r["parent"] in known else None) == parent:
                mark = "*" if r["board"] == station.config["board"] else " "
                print(f"{mark} {'  ' * depth}{r['board']}"
                      + ("  (own log)" if parent and r["log"] == r["board"]
                         else ""))
                show_under(r["board"], depth + 1)
    show_under(None, 0)
    return 0


def board_use(station, args):
    use_board(station, args.name)
    print(f"now on {args.name}")
    return 0


def outcome(result, note=""):
    if result["status"] == "accepted":
        print(f"accepted {note}".rstrip())
        return 0
    print(f"{result['status']}: {result.get('reason') or result}")
    # refused is certain; partial and unknown need looking at
    return 1 if result["status"] == "refused" else 2


def as_json(args, value):
    """Print it for a program to read, when asked to."""
    if args.json:
        print(json.dumps(value, indent=1, default=str))
    return args.json


def inventory(station, args):
    if as_json(args, {"items": views.things(station)}):
        return 0
    kind = None
    for item in sorted(views.things(station),
                       key=lambda t: (t["kind"], t["name"])):
        if item["kind"] != kind:
            kind = item["kind"]
            print(kind)
        print(f"  {item['name']}  {short(item['id'])}")
    return 0


def add(station, args):
    result = station.act("records/create", kind=args.kind,
                         name=" ".join(args.name))
    said = " ".join(filter(None, (result.get("number"), result.get("thing"))))
    return outcome(result, said)


def profiles(station, args):
    known = views.names(station)
    for item in views.things(station, "profile"):
        print(f"{item['name']}: "
              + ", ".join(known.get(m, m) for m in item["members"]))
    return 0


def member(station, args):
    items = views.things(station)
    return outcome(station.act(
        f"records/{args.command}",
        profile=views.find(items, args.profile, "profile type")["id"],
        thing=views.find(items, args.thing)["id"]))


def devices(station, args):
    known = views.names(station)
    for item in views.things(station, "device"):
        holder = item["paired_to"]
        print(f"{item['name']}: " + (
            f"held by {known.get(holder, holder)}, "
            f"after sync {item['after_sync']}" if holder else "not paired"))
    return 0


def pair(station, args):
    items = views.things(station)
    return outcome(station.act(
        "records/pair", thing=views.find(items, args.device, "device")["id"],
        holder=views.find(items, args.person, "person")["id"],
        public_key=args.public_key, after_sync=args.after))


def unpair(station, args):
    device = views.find(views.things(station, "device"), args.device)
    if not device["pairing"]:
        raise Problem(f"{device['name']} is not paired")
    return outcome(station.act("records/unpair", pairing=device["pairing"]))


def participants(station, args):
    if as_json(args, {"items": views.participants(station)}):
        return 0
    for one in sorted(views.participants(station),
                      key=lambda p: (p["kind"], p["name"])):
        state = "not included"
        if one["included"]:
            state = ("inside" if one["inside"] else "outside") \
                + f", {one['detail'] or 'full'}" \
                + (f", {one['max_items']} items" if one["max_items"] else "")
        print(f"{one['code']}  {one['kind']:8} {one['name']}  ({state})")
    return 0


def destination(station, wanted):
    if wanted == "assignee":
        return wanted
    items = views.things(station)
    for item in items:
        if views.code_of(item["id"]) == wanted:
            return item["id"]
    return views.find(items, wanted)["id"]


def enroll(station, args):
    extra = {k: v for k, v in (
        ("detail", args.detail), ("max_items", args.max_items),
        ("max_bytes", args.max_bytes)) if v is not None}
    if args.inside or args.outside:
        extra["inside"] = bool(args.inside)
    return outcome(station.act(
        "genero/include", thing=destination(station, args.name), **extra))


def unenroll(station, args):
    return outcome(station.act(
        "genero/exclude", thing=destination(station, args.name)))


def said(rule, known):
    when = "".join(f" {k}={known.get(v, v)}"
                   for k, v in rule["when"].items() if k != "kind")
    return (f"{rule['when']['kind']}{when} -> "
            f"{known.get(rule['to'], rule['to'])}"
            + (f" ({rule['detail']})" if rule.get("detail") else ""))


def rules(station, args):
    if as_json(args, {"rules": views.routing(station)["rules"]}):
        return 0
    known = views.names(station)
    for rule in views.routing(station)["rules"]:
        print(said(rule, known))
    return 0


def rule_add(station, args):
    when = {"kind": args.kind}
    for key in ("assignee", "customer", "place", "project", "profile"):
        if getattr(args, key):
            when[key] = destination(station, getattr(args, key))
    rule = {"when": when, "to": destination(station, args.to)}
    if args.detail:
        rule["detail"] = args.detail
    return outcome(station.act(
        "genero/rules", rules=views.routing(station)["rules"] + [rule]))


def rule_clear(station, args):
    return outcome(station.act("genero/rules", rules=[]))


def route(station, args):
    extra = {"public": True} if args.public else {}
    if args.kind == "note":
        extra["text"] = args.item
    elif args.kind == "job":
        extra["item"] = views.find(views.jobs(station), args.item, "job")["id"]
    elif args.kind == "list":
        extra["item"] = destination(station, args.item)
    else:
        extra["item"] = args.item  # the record's full id
    if args.to:
        extra["to"] = destination(station, args.to)
    return outcome(station.act("genero/route", kind=args.kind, **extra))


def route_all(station, args):
    result = station.act("genero/run")
    if result["status"] != "accepted":
        return outcome(result)
    print(f"routed {len(result['routes'])}")
    for left in result["unrouted"]:
        print(f"  waiting: {left['kind']} {short(left['item'])}  "
              f"{left['rule']}")
    return 0


def routing(station, args):
    if as_json(args, views.routing(station)):
        return 0
    found = sorted(views.routing(station)["routes"],
                   key=lambda r: (r["name"] or "", r["state"]))
    for one in found:
        print(f"{one['name']} {one['code']}  {one['state']:9} {one['kind']}  "
              f"{short(one['id'])}"
              + (f"  held: {one['held']}" if one["held"] else "")
              + (f"  {one['reason']}" if one["reason"] else ""))
    if not found:
        print("nothing routed")
    return 0


def found_route(station, wanted):
    return views.find(views.routing(station)["routes"], wanted, "route")["id"]


def deliver(station, args):
    extra = {"by_hand": True} if args.by_hand else {}
    result = station.act("genero/deliver",
                         to=destination(station, args.to), **extra)
    for one in result.get("delivered", []):
        print(f"{short(one['route'])}  {one['state']}  {one['reason'] or ''}")
    return outcome(result)


def answer(station, args):
    who = {"by": destination(station, args.by)} if args.by \
        else {"on_behalf": True}
    return outcome(station.act(
        "genero/ack", route=found_route(station, args.route),
        state=args.state, **who))


def cancel(station, args):
    return outcome(station.act(
        "genero/withdraw", route=found_route(station, args.route),
        reason=args.reason))


def mine(station, args):
    """What one participant has waiting, for it to read and answer."""
    ident = destination(station, args.name)
    jobs = {j["id"]: j["instruction"] for j in views.jobs(station)}
    waiting = [r for r in views.routing(station)["routes"]
               if r["to"] == ident and not r["held"]
               and r["state"] not in ("accepted", "refused", "withdrawn")]
    if as_json(args, {"routes": waiting}):
        return 0
    for one in waiting:
        print(f"{short(one['id'])}  {one['state']:9} {one['kind']}  "
              f"{one['text'] or jobs.get(one['item']) or one['item_code']}")
    if not waiting:
        print("nothing waiting")
    return 0


def device_send(station, args):
    ident = views.find(views.things(station), args.name)["id"]
    lines, left = device.job_lines(station, ident)
    kept = device.send(args.port, lines, args.wait)
    print(f"sent {kept} job{'' if kept == 1 else 's'} to {args.name}")
    if left:
        print(f"{left} more did not fit")
    return 0


def device_join(station, args):
    items = views.things(station)
    ident = views.find(items, args.name, "device")["id"]
    person = views.find(items, args.person, "person")["id"]
    device.join(station, ident, person, args.port, args.wait)
    print(f"{args.name} is joined and held by {args.person}")
    return 0


def device_sync(station, args):
    ident = views.find(views.things(station, "device"), args.name,
                       "device")["id"]
    taken, kept, left = device.sync(station, ident, args.port, args.wait)
    print(f"{taken} records received" if taken else "nothing to send")
    print(f"sent {kept} job{'' if kept == 1 else 's'} to {args.name}")
    if left:
        print(f"{left} more did not fit")
    return 0


def device_time(station, args):
    ident = views.find(views.things(station, "device"), args.name,
                       "device")["id"]
    if args.records == "-":
        records = device.read_records(sys.stdin)
    else:
        with open(args.records) as source:
            records = device.read_records(source)
    entered, problems = device.take_time(station, ident, args.name, records)
    print(f"waiting for review, or already entered: {entered}")
    for one in problems:
        print(f"not entered {one}")
    return 2 if problems else 0


def done(args, result, said):
    """One result, as JSON for a program or a line for a person."""
    if result["status"] not in ("accepted", "read"):
        if not as_json(args, result):
            return outcome(result)
        return 1 if result["status"] == "refused" else 2
    if not as_json(args, result):
        print(said)
    return 0


def banked(station, wanted):
    """A current or former question by short code or id."""
    items = station.read("bank/list", all=True)["items"]
    found = [q["id"] for q in items
             if views.code_of(q["id"]) == wanted.upper()
             or q["id"].removeprefix("sha256:").startswith(
                 wanted.removeprefix("sha256:")) and len(wanted) >= 8]
    if len(found) != 1:
        raise Problem(f"no one question {wanted}")
    return found[0]


def answer_fields(args):
    extra = {}
    if args.choice:
        extra["choices"] = args.choice
    if args.thing_kind:
        extra["thing_kind"] = args.thing_kind
    return extra


def question_add(station, args):
    extra = answer_fields(args)
    if args.answer:
        extra["answer"] = args.answer
    if args.sensitivity:
        extra["sensitivity"] = args.sensitivity
    result = station.act("bank/add", text=" ".join(args.text), **extra)
    return done(args, result, result.get("question") and
                f"added {views.code_of(result['question'])}")


def question_answer(station, args):
    return done(args, station.act(
        "bank/answer_kind", question=banked(station, args.question),
        answer=args.answer, **answer_fields(args)), "set")


def question_revise(station, args):
    result = station.act("bank/revise",
                         question=banked(station, args.question),
                         text=" ".join(args.text))
    return done(args, result, result.get("question") and
                f"now {views.code_of(result['question'])}")


def question_retire(station, args):
    return done(args, station.act(
        "bank/retire", question=banked(station, args.question),
        reason=" ".join(args.reason)), "retired")


def question_list(station, args):
    result = station.read("bank/list", **({"all": True} if args.all else {}))
    for one in result["items"]:
        one["code"] = views.code_of(one["id"])
    return done(args, result, "\n".join(
        f"{q['code']}  {q['state']:8} {q['answer'] or '-':8} {q['text']}"
        for q in result["items"]) or "no questions yet")


def question_group(station, args):
    result = station.act("bank/group", name=args.name, questions=[
        banked(station, q) for q in args.questions])
    return done(args, result, f"grouped {args.name}")


def question_groups(station, args):
    result = station.read("bank/groups")
    return done(args, result, "\n".join(
        f"{g['name']}: " + ", ".join(map(views.code_of, g["questions"]))
        + (f"  ({len(g['stale'])} out of date)" if g["stale"] else "")
        for g in result["items"]) or "no groups yet")


def question_duplicates(station, args):
    result = station.read("bank/duplicates")
    return done(args, result, "\n".join(
        f"{r['level']:5} {views.code_of(r['a'])} {views.code_of(r['b'])}"
        for r in result["items"]) or "none found")


def ops(station, args):
    """What can be called with `op`, and with which inputs."""
    result = station._send("catalog/list", {})
    return done(args, result, "\n".join(
        f"{o['operation']:30} "
        + ("inputs not declared" if o["required"] is None else
           " ".join(o["required"] + [f"[{n}]" for n in o["optional"]]))
        for o in result["items"]))


def show(station, args):
    ident = views.find(views.things(station), args.name)["id"]
    item = station.read("records/get", thing=ident)["item"]
    item["code"] = views.code_of(ident)
    if as_json(args, item):
        return 0
    known = views.names(station)
    print(f"{item['name']}  {item['code']}  {item['kind']}")
    print(f"  id {ident}")
    if item["aliases"]:
        print("  also called " + ", ".join(item["aliases"]))
    if item.get("merged"):
        print("  includes " + ", ".join(map(views.code_of, item["merged"])))
    if item.get("members"):
        print("  holds " + ", ".join(known.get(m, m)
                                     for m in item["members"]))
    if item.get("paired_to"):
        print(f"  held by {known.get(item['paired_to'])}")
    return 0


def named(station, wanted):
    return views.find(views.things(station), wanted)["id"]


def rename(station, args):
    return outcome(station.act(f"records/{args.command}",
                               thing=named(station, args.name), name=args.new))


def same(station, args):
    result = station.act("records/same", thing=named(station, args.name),
                         into=named(station, args.into))
    return outcome(result, result.get("act", {}).get("act_digest", ""))


def unsame(station, args):
    return outcome(station.act("records/unsame", same=args.id))


def ack(station, args):
    job = views.find(views.jobs(station), args.job, "job")["id"]
    return outcome(station.act("jobs/ack", job=job))


def review_rule(station, args):
    extra = {"self_review": args.self_review} if args.self_review else {}
    return outcome(station.act("jobs/rule", review=args.review, **extra))


def delegate(station, args):
    extra = {}
    if args.group:
        extra["group"] = views.find(
            views.things(station), args.group, "profile")["id"]
    result = station.act(
        "jobs/delegate", person=named(station, args.person),
        rights=args.rights, **extra)
    return outcome(result, result.get("act", {}).get("act_digest", ""))


def undelegate(station, args):
    return outcome(station.act("jobs/undelegate", delegation=args.id))


def schedule(station, args):
    extra = {"end": args.end} if args.end else {}
    result = station.act(
        "jobs/schedule", instruction=args.instruction,
        assignee=named(station, args.to),
        customer=named(station, args.customer),
        place=named(station, args.place), every=args.every,
        start=args.start, **extra)
    return outcome(result, result.get("act", {}).get("act_digest", ""))


def generate(station, args):
    return outcome(station.act("jobs/generate", schedule=args.schedule,
                               start=args.start, end=args.end))


def report(station, args):
    result = station.act("report/make", start=args.start, end=args.end)
    if result.get("text"):
        print(result["text"], end="")
    return outcome(result, result.get("file", ""))


READING = {
    "records/list", "records/get", "jobs/list", "jobs/reports", "jobs/hours",
    "money/journal", "sync/preview", "genero/list", "genero/participants",
    "genero/outbox", "register/digest", "register/rows", "register/export",
    "tracking/list", "tracking/item", "tracking/awaiting", "tracking/export",
    "publishing/list", "filing/list", "preparation/list", "review/list",
    "returns/list", "dispatch/list", "logger/list", "logger/read",
    "questions/list", "questions/read", "registry/list", "registry/describe",
    "registry/verify"}


def op(station, args):
    """Any of Assemble's operations, for what has no command of its own."""
    route = args.operation
    if route.startswith("writer/") \
            or f"/api/{route}" not in station.provider.ALLOWED:
        raise Problem(f"no operation {route}")
    body = {}
    for pair in args.fields:
        name, found, value = pair.partition("=")
        if not found or not name.rstrip(":"):
            raise Problem("fields are name=text or name:=json")
        body[name.rstrip(":")] = json.loads(value) if name.endswith(":") \
            else value
    if set(body) & {"board", "principal", "viewer_envelope", "identity"}:
        raise Problem("the station sets the board and who you are")
    known = {o["operation"]: o["writes"]
             for o in station._send("catalog/list", {})["items"]}
    reads = route in READING if known.get(route) is None else not known[route]
    result = station._send(route, body) if reads \
        else station.act(route, **body)
    print(json.dumps(result, indent=1, default=str))
    status = result.get("status") if isinstance(result, dict) else None
    return {None: 0, "read": 0, "accepted": 0, "refused": 1}.get(status, 2)


def run_bonjour(config, args):
    done = bonjour.run(config, args.words)
    print(done.stdout, end="")
    print(done.stderr, end="")
    return done.returncode


def url(config, args):
    kept = web.address_file(config)
    if not kept or not kept.is_file():
        raise Problem("the page is not being served (babb-app up)")
    print(kept.read_text().strip())
    return 0


def service(config, args):
    path = instance.write_service(args.program, args.into, args.web_port)
    print(f"wrote {path}\nNothing is switched on. To start at login:\n"
          "  systemctl --user daemon-reload\n"
          "  systemctl --user enable --now babb-station.service")
    return 0


def jobs(station, args):
    if as_json(args, {"items": views.jobs(station)}):
        return 0
    known = views.names(station)
    for job in sorted(views.jobs(station), key=lambda j: j["due"]):
        print(f"{job['due']}  {job['status']:12} {job['instruction']}  "
              f"({known.get(job['assignee'])}, {known.get(job['customer'])})"
              f"  {short(job['id'])}")
    return 0


def assign(station, args):
    items = views.things(station)
    return outcome(station.act(
        "jobs/assign", instruction=args.instruction,
        assignee=views.find(items, args.to)["id"],
        customer=views.find(items, args.customer)["id"],
        place=views.find(items, args.place)["id"], due=args.due,
        ack_required=args.ack))


def draw(screens):
    for screen in screens:
        width = screen["width"]
        edge = "+" + "-" * (width + 2) + "+"
        print(edge)
        for line in screen["lines"]:
            print(f"| {line:<{width}} |")
        print(edge + ("  (cut off)" if screen["cut"] else ""))


def wanted(station, args):
    """The device and period asked for, with any sizes being tried."""
    device = views.find(views.things(station, "device"), args.device)
    sizes = {k: v for k, v in (("width", args.width), ("height", args.height))
             if v is not None}
    return {"device": device["id"], "start": args.start, "end": args.end,
            **sizes}


def send(station, args):
    asked = wanted(station, args)
    result = station.act("sync/send", **asked)
    if result["status"] != "accepted":
        return outcome(result)
    draw([{**s, "width": result["setup"]["width"]}
          for s in result["screens"]])
    return 0


def preview(station, args):
    result = station.read("sync/preview", **wanted(station, args))
    draw([{**s, "width": result["setup"]["width"]}
          for s in result["screens"]])
    return 0


def screen(station, args):
    extra = {}
    if args.show:
        extra["fields"] = args.show.split(",")
    if args.device:
        extra["thing"] = views.find(
            views.things(station, "device"), args.device)["id"]
    return outcome(station.act("records/screen", width=args.width,
                               height=args.height, **extra))


def incoming(station, args):
    waiting = views.incoming(station)
    if as_json(args, waiting):
        return 0
    for report in waiting["reports"]:
        print(f"report {short(report['id'])}  {report['kind']}: "
              f"{report['text']}")
    for ret in waiting["returns"]:
        print(f"return {short(ret)}")
    if not any(waiting.values()):
        print("nothing waiting")
    return 0


def review(station, args):
    waiting = views.incoming(station)
    items = waiting["reports"] + [{"id": r} for r in waiting["returns"]]
    found = views.find(items, args.id, "waiting item")["id"]
    if found in waiting["returns"]:
        route, key = f"review/{args.command}", "return_digest"
        body = {key: found, "reason": args.reason or args.command}
    else:
        verb = "accept" if args.command == "accept" else "refuse_report"
        route, body = f"jobs/{verb}", {"report": found}
        if args.reason or args.command == "refuse":
            body["reason"] = args.reason or "refused"
    return outcome(station.act(route, **body))


def clock(total):
    return f"{total // 60}:{total % 60:02}"


def period(station, args):
    if args.days:
        days, anchor = args.days, args.anchor
        if not anchor:
            raise Problem("say a date one period starts on, with --from")
    else:
        days = 7
        anchor = views.weekday(args.start).isoformat()
    extra = {}
    if args.device:
        extra["thing"] = views.find(
            views.things(station, "device"), args.device)["id"]
    return outcome(station.act("records/period", days=days, anchor=anchor,
                               **extra))


def time_(station, args):
    extra = {}
    if args.job:
        extra["job"] = views.find(views.jobs(station), args.job, "job")["id"]
    if args.customer:
        extra["customer"] = views.find(
            views.things(station), args.customer)["id"]
    for field, name in (("for", args.person), ("by", args.by)):
        if name:
            extra[field] = named(station, name)
    return outcome(station.act("jobs/report", kind="time", text=args.text,
                               start=args.start, end=args.end, **extra))


def clashes(station, args):
    pairs = views.clashes(station)
    if as_json(args, {"items": pairs}):
        return 0
    if not pairs:
        print("no clashes")
        return 0
    known = views.names(station)
    for number, pair in enumerate(pairs, 1):
        subject = pair[1]["for"] or pair[0]["for"]
        print(f"{number}  {known.get(subject, 'unknown')}  "
              f"{pair[0]['start'][:10]}")
        for letter, row in zip("AB", pair):
            who = "their own" if row["by"] in (None, row["for"]) \
                else f"entered by {known.get(row['by'], row['by'])}"
            print(f"   {letter}  {row['start'][11:]} to {row['end'][11:]}  "
                  f"{who}" + ("  (counts for now)" if row["counts"] else ""))
    print("choose with: babb-app choose NUMBER a|b")
    return 0


def choose(station, args):
    pairs = views.clashes(station)
    if not 1 <= args.number <= len(pairs):
        raise Problem("no clash of that number: see babb-app clashes")
    pair = pairs[args.number - 1]
    at = "ab".index(args.side)
    extra = {"by": named(station, args.by)} if args.by else {}
    return outcome(station.act("jobs/choose", report=pair[at]["id"],
                               over=pair[1 - at]["id"], **extra))


def hours(station, args):
    extra = {}
    if args.device:
        extra["device"] = views.find(
            views.things(station, "device"), args.device)["id"]
    total = station.read(
        "jobs/hours", on=args.on or datetime.date.today().isoformat(),
        **extra)
    if as_json(args, total):
        return 0
    print(f"{total['start']} to {total['end']}: {clock(total['minutes'])}"
          + (f"  ({clock(total['waiting'])} waiting)"
             if total["waiting"] else ""))
    known = views.names(station)
    for day, spent in sorted(total["by_day"].items()):
        print(f"  {day} {clock(spent)}")
    for title, table in (("customer", total["by_customer"]),
                         ("person", total["by_person"])):
        for ident, spent in table.items():
            print(f"  by {title}: {known.get(ident, 'none named')} "
                  f"{clock(spent)}")
    return 0


def currency(station, args):
    return outcome(station.act("money/currency", code=args.code.upper()))


def phrases(station, args):
    from money.phrases import PHRASES  # Assemble's table
    wanted = args.words.lower()
    for ident, entry in sorted(PHRASES.items()):
        if wanted in entry[4].lower():
            print(f"{ident}  {entry[4]}")
    return 0


def enter(station, args):
    extra = {name: value for name, value in (
        ("first_account", args.first), ("second_account", args.second))
        if value}
    if args.party:
        extra["party"] = views.find(views.things(station), args.party)["id"]
    return outcome(station.act(
        "money/enter", phrase=args.phrase, amount=views.cents(args.amount),
        date=args.on or datetime.date.today().isoformat(), note=args.note,
        **extra))


def reverse(station, args):
    entries = station.read("money/journal")["entries"]
    return outcome(station.act(
        "money/reverse", reason=args.reason,
        entry=views.find(entries, args.entry, "entry")["id"]))


def journal(station, args):
    days = {k: v for k, v in (("start", args.start), ("end", args.end)) if v}
    book = station.read("money/journal", **days)
    if as_json(args, book):
        return 0
    code = book["currency"] or ""
    for entry in book["entries"]:
        debit, credit = entry["legs"]
        print(f"{entry['date']} {views.account(debit)}  "
              f"{views.money(entry['amount'])} /  {views.account(credit)}  "
              f"{entry['note']}  {short(entry['id'])}"
              + ("  (reversal)" if entry["reverses"] else ""))
    for line in book["balances"]:
        print(f"{views.account(line)} {views.money(line['balance'])} {code}")
    return 0


def back_up(config, args):
    print(f"copied to {backup.run(config)}")
    return 0


def timer(config, args):
    for path in backup.write_units(config, args.program, args.into):
        print(f"wrote {path}")
    print("Nothing is switched on. To start:\n"
          "  systemctl --user daemon-reload\n"
          "  systemctl --user enable --now babb-backup.timer\n"
          "Run this again after changing max_loss_hours.")
    return 0


def status(config, args):
    print(backup.state(config))
    return 0


def init(config, args):
    path = instance.init(args.home, args.board, args.owner, args.port,
                         args.assemble, args.stream, args.backup_dir,
                         args.bonjour)
    print(f"station made. Settings: {path}\n"
          "Start it with: babb-app up\n"
          "Keep a copy of secrets/owner.key somewhere safe: backups leave "
          "it out.")
    return 0


def up(config, args):
    instance.up(config, args.web_port, args.app)
    return 0


def serve(station, args):
    web.run(station, args.port)
    return 0


HELP = {
    "inventory": "every thing by kind", "add": "make a thing",
    "show": "one thing by name, code or id", "rename": "give a new name",
    "alias": "add another name", "same": "say two are one thing",
    "unsame": "take that back", "profiles": "profile types and what they hold",
    "include": "put a thing in a profile type",
    "exclude": "take it out again", "devices": "devices and who holds them",
    "pair": "pair a device with a person", "unpair": "end a pairing",
    "participants": "who and what takes part in routing",
    "enroll": "include a participant and set what it receives",
    "unenroll": "stop routing to a participant",
    "rules": "the routing rules", "rule-add": "add a routing rule",
    "rule-clear": "remove all routing rules", "route": "send one item",
    "route-all": "apply the rules to what is not yet routed",
    "routing": "what is waiting, delivered or failed",
    "mine": "what one participant has waiting",
    "deliver": "hand over what waits for a destination",
    "answer": "received, accepted or refused",
    "cancel": "withdraw a route", "jobs": "jobs and their state",
    "assign": "give out a job", "ack": "acknowledge a job",
    "review-rule": "whether reports wait for review",
    "delegate": "let a person assign or accept",
    "undelegate": "take a delegation back",
    "schedule": "work that repeats", "generate": "make its jobs for a period",
    "send": "send a device its work", "preview": "how that would read",
    "screen": "set up a device's screen", "period": "week or pay period",
    "time": "enter time worked", "hours": "time totalled",
    "report": "an account of a period, written to a private file",
    "currency": "the board's currency", "phrases": "kinds of money entry",
    "enter": "enter money", "reverse": "reverse an entry",
    "journal": "entries and balances", "incoming": "what waits for review",
    "clashes": "two entries for one time", "choose": "say which entry stands",
    "accept": "accept what waits", "refuse": "refuse it",
    "op": "any Assemble operation: service/operation name=value",
    "bonjour": "Bonjour's own commands, under this station",
    "backup": "copy the records", "status": "when the last copy was made",
    "timer": "write the backup timer", "init": "make a new station",
    "up": "run the station", "serve": "serve the page only",
    "url": "the address of the page",
    "ops": "every operation that can be called, with its inputs",
    "question": "the question bank",
    "board": "child boards, and which board commands act on",
    "device": "the small device over USB: jobs out, time back", "service": "write the login service",
}


def parser():
    top = argparse.ArgumentParser(prog="babb-app")
    top.add_argument("--at", metavar="BOARD",
                     help="act on this board, this once")
    top.add_argument("--json", action="store_true",
                     help="print what is read as JSON")
    commands = top.add_subparsers(dest="command", required=True,
                                  metavar="command")

    def command(name, run, *arguments):
        sub = commands.add_parser(name, help=HELP[name],
                                  description=HELP[name])
        sub.set_defaults(run=run)
        for flags, options in arguments:
            sub.add_argument(*flags, **options)

    def arg(*flags, **options):
        return flags, options

    command("inventory", inventory)
    command("add", add, arg("kind"), arg("name", nargs="*"))
    command("show", show, arg("name"))
    for name in ("rename", "alias"):
        command(name, rename, arg("name"), arg("new"))
    command("same", same, arg("name"), arg("into"))
    command("unsame", unsame, arg("id"))
    command("mine", mine, arg("name"))
    command("ack", ack, arg("job"))
    command("review-rule", review_rule, arg("review"),
            arg("--self-review", dest="self_review"))
    command("delegate", delegate, arg("person"),
            arg("rights", nargs="+",
                choices=["assign", "accept", "enter", "correct"]),
            arg("--group", help="a profile; enter and correct need one"))
    command("undelegate", undelegate, arg("id"))
    command("schedule", schedule, arg("instruction"),
            arg("--to", required=True),
            arg("--for", dest="customer", required=True),
            arg("--at", dest="place", required=True),
            arg("--every", required=True, choices=["day", "week"]),
            arg("--start", required=True), arg("--end"))
    command("generate", generate, arg("schedule"), arg("start"), arg("end"))
    command("report", report, arg("start"), arg("end"))
    command("op", op, arg("operation"), arg("fields", nargs="*"))
    command("bonjour", run_bonjour,
            arg("words", nargs=argparse.REMAINDER))
    command("url", url)
    command("ops", ops)
    sub = commands.add_parser("board", help=HELP["board"],
                              description=HELP["board"])
    on = sub.add_subparsers(dest="action", required=True)
    one = on.add_parser("add")
    one.add_argument("name")
    one.add_argument("--under", help="the parent; the current board if unsaid")
    one.add_argument("--own-log", action="store_true",
                     help="a log of its own, so it can be kept apart")
    one.set_defaults(run=board_add)
    on.add_parser("list").set_defaults(run=board_list)
    one = on.add_parser("use")
    one.add_argument("name")
    one.set_defaults(run=board_use)
    sub = commands.add_parser("question", help=HELP["question"],
                              description=HELP["question"])
    inner = sub.add_subparsers(dest="action", required=True)

    def part(name, run, *arguments):
        one = inner.add_parser(name)
        for names, options in arguments:
            one.add_argument(*names, **options)
        one.set_defaults(run=run)
    kind = (arg("--choice", action="append"), arg("--thing-kind"))
    part("add", question_add, arg("text", nargs="+"), arg("--answer"),
         arg("--sensitivity"), *kind)
    part("answer", question_answer, arg("question"), arg("answer"), *kind)
    part("revise", question_revise, arg("question"), arg("text", nargs="+"))
    part("retire", question_retire, arg("question"),
         arg("reason", nargs="+"))
    part("list", question_list, arg("--all", action="store_true"))
    part("group", question_group, arg("name"),
         arg("questions", nargs="+"))
    part("groups", question_groups)
    part("duplicates", question_duplicates)
    sub = commands.add_parser("device", help=HELP["device"],
                              description=HELP["device"])
    inner = sub.add_subparsers(dest="action", required=True)
    one = inner.add_parser("send", help="set its clock and give it its jobs")
    one.add_argument("name")
    one.add_argument("--port")
    one.add_argument("--wait", type=float, default=5)
    one.set_defaults(run=device_send)
    one = inner.add_parser("join", help="pair it, once, over the cable")
    one.add_argument("name")
    one.add_argument("person")
    one.add_argument("--port")
    one.add_argument("--wait", type=float, default=5)
    one.set_defaults(run=device_join)
    one = inner.add_parser(
        "sync", help="take its signed records, give it its jobs")
    one.add_argument("name")
    one.add_argument("--port")
    one.add_argument("--wait", type=float, default=5)
    one.set_defaults(run=device_sync)
    one = inner.add_parser("time", help="enter time from `babb-pi records`")
    one.add_argument("name")
    one.add_argument("records", nargs="?", default="-")
    one.set_defaults(run=device_time)
    command("service", service,
            arg("--into", default="~/.config/systemd/user"),
            arg("--program", default=str(
                pathlib.Path("~/.local/bin/babb-app").expanduser())),
            arg("--web-port", type=int, default=8777))
    command("profiles", profiles)
    for name in ("include", "exclude"):
        command(name, member, arg("profile"), arg("thing"))
    command("devices", devices)
    command("pair", pair, arg("device"), arg("person"), arg("public_key"),
            arg("--after", default="keep", choices=["keep", "clear"]))
    command("unpair", unpair, arg("device"))
    levels = ["code", "names", "full"]
    command("participants", participants)
    command("enroll", enroll, arg("name"), arg("--detail", choices=levels),
            arg("--inside", action="store_true"),
            arg("--outside", action="store_true"),
            arg("--max-items", type=int), arg("--max-bytes", type=int))
    command("unenroll", unenroll, arg("name"))
    command("rules", rules)
    command("rule-add", rule_add, arg("kind"), arg("to"),
            arg("--assignee"), arg("--customer"), arg("--place"),
            arg("--project"), arg("--profile"),
            arg("--detail", choices=levels))
    command("rule-clear", rule_clear)
    command("route", route, arg("kind"), arg("item"), arg("to", nargs="?"),
            arg("--public", action="store_true"))
    command("route-all", route_all)
    command("routing", routing)
    command("deliver", deliver, arg("to"),
            arg("--by-hand", action="store_true"))
    command("answer", answer, arg("route"),
            arg("state", choices=["received", "accepted", "refused"]),
            arg("--as", dest="by",
                help="answer as this participant, not on its behalf"))
    command("cancel", cancel, arg("route"),
            arg("--reason", default="cancelled"))
    command("jobs", jobs)
    command("assign", assign, arg("instruction"),
            arg("--to", required=True),
            arg("--for", dest="customer", required=True),
            arg("--at", dest="place", required=True),
            arg("--due", required=True),
            arg("--ack", action="store_true"))
    for name, run in (("send", send), ("preview", preview)):
        command(name, run, arg("device"), arg("start"), arg("end"),
                arg("--width", type=int), arg("--height", type=int))
    command("screen", screen, arg("width", type=int),
            arg("height", type=int), arg("--show"), arg("--device"))
    command("period", period,
            arg("--start", default="monday", choices=views.WEEKDAYS),
            arg("--days", type=int), arg("--from", dest="anchor"),
            arg("--device"))
    command("time", time_, arg("start"), arg("end"), arg("text"),
            arg("--job"), arg("--for", dest="customer"),
            arg("--person", help="whose time it is"),
            arg("--by", help="who is entering it"))
    command("clashes", clashes)
    command("choose", choose, arg("number", type=int),
            arg("side", choices=["a", "b"]), arg("--by"))
    command("hours", hours, arg("on", nargs="?"), arg("--device"))
    command("currency", currency, arg("code"))
    command("phrases", phrases, arg("words", nargs="?", default=""))
    command("enter", enter, arg("phrase"), arg("amount"), arg("note"),
            arg("--on"), arg("--party"), arg("--first"), arg("--second"))
    command("reverse", reverse, arg("entry"), arg("reason"))
    command("journal", journal, arg("start", nargs="?"),
            arg("end", nargs="?"))
    command("incoming", incoming)
    for name in ("accept", "refuse"):
        command(name, review, arg("id"), arg("--reason"))
    command("backup", back_up)
    command("status", status)
    command("timer", timer,
            arg("--into", default="~/.config/systemd/user"),
            arg("--program", default=str(
                pathlib.Path("~/.local/bin/babb-app").expanduser())))
    command("init", init,
            arg("--home", default="~/babb-station"),
            arg("--board", required=True), arg("--owner", required=True),
            arg("--port", type=int, default=8765),
            arg("--assemble"), arg("--stream"), arg("--backup-dir"),
            arg("--bonjour"))
    command("up", up, arg("--web-port", type=int, default=8777),
            arg("--app", action="store_true",
                help="serve the Stream app in place of the operator page"))
    command("serve", serve, arg("--port", type=int, default=8777))
    return top


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        config = load_config()
        if args.at:
            config["board"] = args.at
        # copying records needs no running Writer and no key
        needs_writer = args.run not in (
            back_up, status, timer, init, up, run_bonjour, url, service)
        if needs_writer:
            config = Station(config)
            config.writer  # say the station is down before anything is tried
        code = args.run(config, args)
        # say where a write went, so a switched board is never a surprise
        # only once there is more than one place a write could have gone
        if getattr(config, "wrote", False) and not args.json and (
                args.at or config.config.get("first_board")
                not in (None, config.config["board"])):
            print(f"on {config.config['board']}", file=sys.stdout)
        return code
    except (Problem, OSError, ValueError) as exc:
        print(f"refused: {exc}")
        return 1
