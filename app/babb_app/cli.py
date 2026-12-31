"""Command line: everything the page can do."""
import argparse
import datetime
import pathlib

from babb_app import backup, instance, views
from babb_app.station import Problem, Station, load_config


def short(ident):
    return ident.removeprefix("sha256:")[:12]


def outcome(result, note=""):
    if result["status"] == "accepted":
        print(f"accepted {note}".rstrip())
        return 0
    print(f"{result['status']}: {result.get('reason') or result}")
    return 1


def inventory(station, args):
    kind = None
    for item in sorted(views.things(station),
                       key=lambda t: (t["kind"], t["name"])):
        if item["kind"] != kind:
            kind = item["kind"]
            print(kind)
        print(f"  {item['name']}  {short(item['id'])}")
    return 0


def add(station, args):
    result = station.act("records/create", kind=args.kind, name=args.name)
    return outcome(result, result.get("thing", ""))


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
    return outcome(station.act(
        "genero/ack", route=found_route(station, args.route),
        state=args.state, on_behalf=True))


def cancel(station, args):
    return outcome(station.act(
        "genero/withdraw", route=found_route(station, args.route),
        reason=args.reason))


def jobs(station, args):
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
    return outcome(station.act("jobs/report", kind="time", text=args.text,
                               start=args.start, end=args.end, **extra))


def hours(station, args):
    extra = {}
    if args.device:
        extra["device"] = views.find(
            views.things(station, "device"), args.device)["id"]
    total = station.read(
        "jobs/hours", on=args.on or datetime.date.today().isoformat(),
        **extra)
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
                         args.assemble, args.stream, args.backup_dir)
    print(f"station made. Settings: {path}\n"
          "Start it with: babb-app up\n"
          "Keep a copy of secrets/owner.key somewhere safe: backups leave "
          "it out.")
    return 0


def up(config, args):
    instance.up(config, args.web_port)
    return 0


def serve(station, args):
    from babb_app import web
    web.run(station, args.port)
    return 0


def parser():
    top = argparse.ArgumentParser(prog="babb-app")
    commands = top.add_subparsers(dest="command", required=True)

    def command(name, run, *arguments):
        sub = commands.add_parser(name)
        sub.set_defaults(run=run)
        for flags, options in arguments:
            sub.add_argument(*flags, **options)

    def arg(*flags, **options):
        return flags, options

    command("inventory", inventory)
    command("add", add, arg("kind"), arg("name"))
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
            arg("state", choices=["received", "accepted", "refused"]))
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
            arg("--job"), arg("--for", dest="customer"))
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
            arg("--assemble"), arg("--stream"), arg("--backup-dir"))
    command("up", up, arg("--web-port", type=int, default=8777))
    command("serve", serve, arg("--port", type=int, default=8777))
    return top


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        config = load_config()
        # copying records needs no running Writer and no key
        needs_writer = args.run not in (back_up, status, timer, init, up)
        if needs_writer:
            config = Station(config)
            config.writer  # say the station is down before anything is tried
        return args.run(config, args)
    except (Problem, OSError, ValueError) as exc:
        print(f"refused: {exc}")
        return 1
