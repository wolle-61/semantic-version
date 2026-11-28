import os
import re
import subprocess

from .exceptions import VersionError

DEFAULT_NAMESPACE = "v"
ENCODING = "utf-8"
LEADING_DIGITS_RE = re.compile(r"^(\d+)(.*)$")


def get_build_number() -> int:
    s = os.getenv("BUILD_NUMBER") or "0"
    return int(s) if s.isdigit() else 0


def maybe_version(text: str, namespace: str = DEFAULT_NAMESPACE) -> bool:
    """Test if the text may be a version str.

    :param text: The input text.
    :param namespace: The namespace prefix.
    :return: Flag indicating a possible version str.
        i.e. The :text: has a matching namespace prefix, followed by digits.
    """
    text = str(text)
    namespace = str(namespace) if namespace else DEFAULT_NAMESPACE
    return text.startswith(namespace) and bool(
        LEADING_DIGITS_RE.match(text[len(namespace) :])
    )


def get_single_trunk(want_single_trunk: bool, want_multi_branch: bool) -> bool:
    """Determine the current trunk mode from git branches.

    :param want_single_trunk: Boolean to select the single trunk workflow.
    :param want_multi_branch: Boolean to select the multi branch workflow.
    :return: A boolean flag indicating that single trunk mode should be used.
    :raises VersionError: If the branch workflow cannot be detected.
    """
    if want_single_trunk:
        return True
    if want_multi_branch:
        return False
    # Neither of `want_single_trunk` nor `want_multi_branch` is set:
    try:
        content = subprocess.check_output(
            ["git", "--no-pager", "branch", "--list", "--no-color"],
            text=True,
            encoding=ENCODING,
        )
        # Filter out the leading flag column:
        # `X NAME` where `X` flags the active branch as "*" character.
        branches = [s[2:] for s in content.splitlines()]
    except (FileNotFoundError, subprocess.CalledProcessError) as err:
        raise VersionError("cannot list branches") from err
    if "main" in branches:
        # The `main` branch selects the single trunk workflow,
        # even if `master` and `develop` are still available.
        return True
    if "master" in branches and any(b.startswith("dev") for b in branches):
        # A `master` branch and any branch starting with "dev" for `develop`
        # selects the multi branch workflow.
        return False
    raise VersionError(
        f"cannot determine the branch workflow mode from branches: {str(branches)}"
    )
