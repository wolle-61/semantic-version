import argparse
import logging

from .git_version import GitVersion


def add_view_options(view: argparse.ArgumentParser):
    view.add_argument("--short", action="store_true")
    view.add_argument("--validate", "--verify", dest="validate", action="store_true")


def cli():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--namespace", default="v", help='The version namespace, default="v"'
    )
    parser.add_argument("--debug", action="store_true")
    subs = parser.add_subparsers()
    view = subs.add_parser("view", aliases=["show"])
    add_view_options(view)
    view.set_defaults(cmd="view")
    cmd = subs.add_parser("update")
    cmd.add_argument(
        "--field", "-f", default="-1", help="Update the field number, default=-1 (last)"
    )
    cmd.set_defaults(cmd="update")
    cmd = subs.add_parser("set")
    cmd.add_argument("version", help="Set the version to the string given")
    cmd.set_defaults(cmd="set")
    tmp, other = parser.parse_known_args()
    tmp = vars(tmp)
    if not tmp.get("cmd"):
        view = argparse.ArgumentParser(description="version view subparser")
        add_view_options(view)
        other = vars(view.parse_args(other))
        tmp.update(other)
        tmp["cmd"] = "view"
    return tmp


def main():
    args = cli()
    logging.basicConfig(
        level=logging.DEBUG if args.pop("debug", False) else logging.INFO
    )
    cmd = args.get("cmd", "")
    version = GitVersion("", namespace=args.get("namespace"))
    if cmd == "set":
        version.parse(f"{args.get('namespace')}{args.get('version')}")
        version.save()
    elif cmd == "update":
        version.load()
        version.increment(int(args.get("field", -1)))
        version.save()
    elif cmd == "view":
        version.load()
        if args.get("short"):
            print(str(version), flush=True)
        else:
            print(version.get_formatted_version(), flush=True)
        if args.get("validate"):
            version.validate()
    else:
        raise ValueError(f'Invalid action: "{str(cmd)}"')


if __name__ == "__main__":
    main()
