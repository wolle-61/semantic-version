import argparse
import logging

from .exceptions import VersionError
from .git_version import GitVersion
from .util import get_build_number, get_single_trunk

Logger = logging.getLogger()


PASS_TRU_ARGS = ("namespace", "max_value", "min_fields", "max_fields", "build_number")


def cli():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--namespace", default="v", help='The version namespace, default="v"'
    )
    parser.add_argument(
        "--max-value",
        dest="max_value",
        type=int,
        default=0,
        help="The max value per field, 0=unlimited",
    )
    parser.add_argument(
        "--min-fields",
        dest="min_fields",
        type=int,
        default=1,
        help="The min field count, default=1",
    )
    parser.add_argument(
        "--max-fields",
        dest="max_fields",
        type=int,
        default=3,
        help="The max number of fields, default=3",
    )
    parser.add_argument(
        "--build-number",
        "-B",
        dest="build_number",
        type=int,
        default=-1,
        help="Set the build number",
    )
    grp = parser.add_mutually_exclusive_group()
    grp.add_argument(
        "--force-single-trunk",
        "-T",
        dest="is_single_trunk",
        action="store_true",
        help="Boolean flag to enforce the single trunk workflow, i.e. main",
    )
    grp.add_argument(
        "--force-multi-branch",
        "-M",
        dest="is_multi_branch",
        action="store_true",
        help="Boolean flag to enforce the multi branch workflow, i.e. master/develop",
    )
    parser.add_argument(
        "--debug",
        action="store_true",
        help="Boolean flag to enable debug logging over INFO",
    )
    subs = parser.add_subparsers()

    view = subs.add_parser("view", aliases=["show"])
    view.add_argument(
        "--short",
        action="store_true",
        help="Boolean flag to output a short version only",
    )
    view.add_argument(
        "--validate",
        "--verify",
        dest="validate",
        action="store_true",
        help="Boolean flag to enable validation of the version",
    )
    view.set_defaults(cmd="view")

    cmd = subs.add_parser("update")
    cmd.add_argument(
        "--field", "-f", default="-1", help="Update the field number, default=-1 (last)"
    )
    cmd.set_defaults(cmd="update")

    cmd = subs.add_parser("set")
    cmd.add_argument("version", help="Set the version to the string given")
    cmd.set_defaults(cmd="set")

    args = vars(parser.parse_args())
    if not args.get("cmd"):
        args["cmd"] = "view"
    return args


def main():
    args = cli()
    logging.basicConfig(
        level=logging.DEBUG if args.pop("debug", False) else logging.INFO
    )
    cmd = args.get("cmd", "")
    # collect the arguments used as common constructor options.
    git_args = {k: v for k, v in args.items() if k in PASS_TRU_ARGS}
    if git_args["build_number"] < 0:
        git_args["build_number"] = get_build_number()
    try:
        git_args["is_single_trunk"] = get_single_trunk(
            args.get("is_single_trunk", False), args.get("is_multi_branch", False)
        )
    except VersionError as err:
        Logger.warning("%s, to fix: --is-single-trunk or --is-multi-branch", str(err))
    version = GitVersion(**git_args)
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
