# Semantic versioning in git tags

This is a semantic versioning tool that integrates with Git repositories. It allows managing versions through git tags, supporting features like:

- Version parsing and validation, including number of field and value limits
- Incrementing version numbers, starting at field number (default: last)
- Branch-aware version formatting
- Support for master/develop/release and single trunk main/release workflows
- Integration with build systems via environment variables

The main script `version.py` can run from its own directory without installing it.
For simple installation, the main script `version.py` and its package dir `simple_version` can be copied to a location in your PATH.

## Simple Examples

The generic syntax is: `version.py [options] [<command> [cmd_options]]`
Run `version.py --help` to see all available commands.
Run `version.py <command> --help` to see help for a specific command.

*Notes:* 

- Command `show` is an alias for `view`.
- The default command is `view`.
- The optional build number for `view` is taken from the environment variable `BUILD_NUMBER` and can be overridden with the `--build-number` option.

### View the current version

```bash
version.py show
```

### Add a new version

```bash
version.py set "$NEW_VERSION"
```

### Increment a version

```bash
version.py update
```

## Constraints

- The script executes with python 3.7 or higher.
- Unit tests are based on `pytest` with python >= 3.10
- All unit tests are located in `tests`.
