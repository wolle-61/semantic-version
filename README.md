# Semantic versioning in git tags

This is a semantic versioning tool that integrates with Git repositories. It allows managing versions through git tags, supporting features like:

- Version parsing and validation
- Incrementing version numbers
- Branch-aware version formatting
- Support for master/develop/release workflows
- Integration with build systems via environment variables

## Constraints

- The script must execute with python 3.7 or higher.
- Unit tests are based on `pytest`
- All unit tests are located in `tests`.
