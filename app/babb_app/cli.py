"""Command line: everything the page can do."""
import argparse

from babb_app import views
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


def send(station, args):
    device = views.find(views.things(station, "device"), args.device)
    result = station.act("sync/send", device=device["id"], start=args.start,
                         end=args.end, width=args.width, height=args.height)
    if result["status"] != "accepted":
        return outcome(result)
    edge = "+" + "-" * (args.width + 2) + "+"
    for screen in result["screens"]:
        print(edge)
        for line in screen["lines"]:
            print(f"| {line:<{args.width}} |")
        print(edge + ("  (cut off)" if screen["cut"] else ""))
    return 0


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
    command("jobs", jobs)
    command("assign", assign, arg("instruction"),
            arg("--to", required=True),
            arg("--for", dest="customer", required=True),
            arg("--at", dest="place", required=True),
            arg("--due", required=True),
            arg("--ack", action="store_true"))
    command("send", send, arg("device"), arg("start"), arg("end"),
            arg("--width", type=int, default=16),
            arg("--height", type=int, default=8))
    command("incoming", incoming)
    for name in ("accept", "refuse"):
        command(name, review, arg("id"), arg("--reason"))
    command("serve", serve, arg("--port", type=int, default=8777))
    return top


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        return args.run(Station(load_config()), args)
    except (Problem, OSError) as exc:
        print(f"refused: {exc}")
        return 1
