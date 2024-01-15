import argparse
import logging

from .git_version import GitVersion


def cli():
    parser = argparse.ArgumentParser()
    parser.add_argument('--namespace', default='v',
                        help='The version namespace, default="v"')
    parser.add_argument('--debug', action='store_true')
    subs = parser.add_subparsers()
    view = subs.add_parser('view', aliases=['show'])
    view.add_argument('--short', action='store_true')
    view.add_argument('--revision', default='')
    view.add_argument('--validate', '--verify', action='store_true')
    view.set_defaults(cmd='view')
    edit = subs.add_parser('edit', aliases=['update'])
    edit.add_argument('--field', '-f', default='-1',
                      help='Update the field number, default=-1 (last)')
    edit.add_argument('--set', help='Set the version to the string given')
    edit.set_defaults(cmd='edit')
    (tmp, other) = parser.parse_known_args()
    tmp = vars(tmp)
    if not getattr(tmp, 'cmd', None):
        view = argparse.ArgumentParser(description='version view subparser')
        view.add_argument('--short', action='store_true')
        view.add_argument('--revision', default='')
        view.add_argument('--validate', '--verify', action='store_true')
        other = vars(view.parse_args(other))
        tmp.update(other)
        tmp['cmd'] = 'view'
    return tmp


def main():
    args = cli()
    logging.basicConfig(level=logging.DEBUG
                        if args.pop('debug', False) else logging.INFO)
    cmd = args.get('cmd', '')
    version = GitVersion(namespace=args.get('namespace'))
    version.revision = args.get('revision')
    if cmd == 'edit':
        if args.get('set'):
            version.parse(f'{args.get("namespace")}{args.get("set")}')
        else:
            version.load()
            version.increment(int(args.get('field')))
        version.save()
    elif cmd == 'view':
        version.load()
        if args.get('short'):
            print(str(version))
        else:
            print(version.get_formatted_version())
        if args.get('validate'):
            version.validate()
    else:
        raise ValueError(f'Invalid action: "{cmd}"')


if __name__ == '__main__':
    main()
