"""A semantic version tracker for git repositories.

The semantic version is stored as a git tag (simple or annotated)
which consist of a fixed namespace prefix, followed by the version string.
The version string may consist of one or more digit groups separated by '.'
characters, i.e. '2.0.1.1'. The namespace must not be empty and should not end
with a digit.
The default namespace 'v' followed by (at least) a digit makes this version
tags unique to any other user defined tags.

The multi branch workflow:
* The "master" branch should be immediately tagged with an updated version
  after any merge into master.
* The "develop" branch should be tagged with a trailing '.0' version to
  mark the start of a new develop cycle (to add new features, etc).
  This implies an incremented minor or even major version, too.
* Only after merging "develop" to "master" (optional via "testing"),
  the master branch's version gets updated and a new develop cycle
  may be started.

Any display version from any non-master branch will also add the commit
distance count as additional version field, together with the branch name
as text but with slashes removed. Otherwise, the version string may enforce
subdirectories when used as part of a filename.

The single trunk workflow:
* The "main" branch is kept as single source of truth. If all features are merged,
  a new version should be tagged and deployed.
* Any feature branch is based on the "main" branch.
* Support or release branches may be branched from any release point of "main" to keep
  a known version with its own hotfixes.
* A hotfix branch may be used to update a broken feature. Such hotfixes should start
  at the latest common version, i.e. either a known commit in "main" or the head of
  a matching support branch.
  A known commit in "main" is either:
  * A tagged version OR
  * Any valid SHA1 of the "main" branch (to be searched via `git log`)

Both workflows may use additional support or release branches.
"""

import logging
import re
import subprocess
from pathlib import Path
from typing import Optional

from .exceptions import VersionError
from .util import ENCODING, maybe_version
from .version import SimpleVersion

Logger = logging.getLogger()

# git describe output looks like:
# VERSION - DISTANCE - HASH i.e. "v1.2.0-4-geeabcc7" with:
# - VERSION: "v1.2.0" The git tag matched
# - DISTANCE: "4" The commit distance as number of commits from HEAD
# - HASH: "geeabcc7" The git SHA identifier of the commit,
#   prefixed by the letter "g".
COMMIT_INFO_RE = re.compile(r"^(\d+)-g([\da-f]+)$")

# The default master name pattern matches:
# - verbatim "master" OR
# - verbatim "main" OR
# - "support" or "release" or "rel" followed by an optional group of any characters
#   started by "-", followed by a final "-" and one or more "." separated groups of digits.
#   i.e. "support-1", "support-PRODUCT-1.12"
MASTER_PATTERN = r"^(master|main|(support|rel(ease)?)(-.*)?-\d+(\.\d+)*)$"


class GitTagManager:
    def __init__(self, namespace: str):
        self.namespace = namespace

    def _parse_tags(self, tag_name: str, content: str):
        """Parse a git refs listing.

        :param tag_name: The known tag name.
        :param content: The output of "git show-ref --tags -d"
        :return: A tuple(tags, commit) where tags is a mapping of all matching
            tags of tag_name's same commit where the value lists their commits
            and `commit` is a string of the git commit of `tag_name`.
        """
        all_tags = {}
        commit = ""
        fallback_commit = ""
        for line in content.splitlines():
            args = line.strip().split()
            if len(args) == 2 and args[1].startswith("refs/tags/"):
                key = Path(args[1]).name
                if not maybe_version(key, self.namespace):
                    continue
                if key.endswith("^{}"):
                    # i.e. the annotated tag reference
                    key = key[:-3]
                    if key == tag_name:
                        commit = args[0]
                elif key == tag_name:
                    fallback_commit = args[0]
                # else: the tag itself or even a non-annotated tag.
                if key in all_tags:
                    all_tags[key].append(args[0])
                else:
                    all_tags[key] = [args[0]]
        return all_tags, commit if commit else fallback_commit

    def find_tag_commit(self, tag_name: str) -> str:
        """Find commit hash for a tag.

        :param tag_name: The git tag to find.
        :return: The version string of the same git commit pointed to
            by the same git tag as `tag_name`
        """
        ref = SimpleVersion(tag_name, namespace=self.namespace)
        all_tags = {}
        try:
            content = subprocess.check_output(
                ["git", "show-ref", "--tags", "-d"],
                text=True,
            )
            all_tags, commit = self._parse_tags(tag_name, content or "")
            if not commit:
                raise VersionError(f"no commit found for tag '{tag_name}'")
            for key, value in all_tags.items():
                if key != tag_name and commit in value:
                    try:
                        other = ref.to_simple_version(key)
                        if other > ref:
                            # tag `key` names a higher version of the same commit.
                            Logger.debug(
                                'Overriding version "%s" to "%s"', str(ref), str(other)
                            )
                            ref = other
                        else:
                            Logger.debug(
                                'Version "%s" is same or less than "%s" (ignored)',
                                str(other),
                                str(ref),
                            )
                    except VersionError as exc:
                        Logger.warning('Ignored unparsable tag "%s": %s', key, str(exc))

        except subprocess.CalledProcessError as exc:
            raise VersionError(
                f'Cannot verify other refs pointing to "{tag_name}": "{str(exc)}"'
            )

        return str(ref)

    @staticmethod
    def create_tag(version: str, message: str) -> None:
        """Create git tag."""
        cmd = ["git", "tag", "-a", "-m", f"Version: {message}", version]
        try:
            subprocess.run(cmd, check=True)
        except (FileNotFoundError, subprocess.CalledProcessError) as exc:
            raise VersionError(f"Unable to create tag '{version}'") from exc


class GitVersion(SimpleVersion):
    def __init__(
        self,
        *args,
        branch: str = "",
        build_number: int = 0,
        master_pattern: str = MASTER_PATTERN,
        is_single_trunk: bool = True,
        strict: Optional[bool] = None,
        **kwargs,
    ):
        """Create a git version instance.

        :param branch: The optional branch override.
        :param build_number: The optional build_number.
        :param master_pattern: A pattern to compiled as RE to match any
            master like branch which includes any support or release branches.
        :param is_single_trunk: Boolean flag to enable validation for single trunk
            instead of multi branch mode.
        :param strict: Optional boolean to override strict distance checks.
            defaults to not(is_single_trunk)
        :param kwargs: Version() set up arguments
        """
        if not isinstance(branch, str):
            raise TypeError("Parameter `branch` must be str.")
        if not isinstance(build_number, int) or build_number < 0:
            raise TypeError("Parameter `build_number` must be a positive int.")

        super().__init__(*args, **kwargs)
        self.master_re = (
            re.compile(master_pattern) if isinstance(master_pattern, str) else None
        )
        self.commit_distance = 0
        self.commit_hash = ""
        self.is_single_trunk = bool(is_single_trunk)
        self._is_strict = None if strict is None else bool(strict)
        self._branch = branch
        self.build_number = build_number

    @property
    def is_strict(self) -> bool:
        return not self.is_single_trunk if self._is_strict is None else self._is_strict

    def get_git_branch(self, default: str = "") -> str:
        """Get current git branch safely."""
        if self._branch:
            return self._branch

        try:
            result = subprocess.check_output(
                ["git", "symbolic-ref", "--short", "HEAD"],
                text=True,
                encoding=ENCODING,
            )
            branch = result.splitlines()[0] if result else ""
            if branch:
                self._branch = branch
        except (subprocess.CalledProcessError, FileNotFoundError):
            Logger.warning("Unable to determine git branch")
            branch = ""
        if branch:
            return branch
        if default:
            return default
        raise VersionError("Unable to fetch the current branch")

    @staticmethod
    def safe_str(text: str) -> str:
        """Replace any non WORD character by a single hyphen (-) character.

        :param text: input text to check.
        :return: same as text but any non WORD character has been replaced
            by "-" characters. Any multiple "-" character runs are also
            truncated to a single "-" on return.
        """
        value = re.sub(r"[^\w_]", "-", text)
        return re.sub(r"--+", "-", value)

    def is_master_like(self, branch: str) -> bool:
        """Test if a branch name matches a "master" branch.

        :param branch: The branch name to check.
        :return: True if the branch name matches any "master" or master like branch.
        """
        if self.master_re:
            return bool(self.master_re.match(branch))
        return False

    def get_formatted_version(
        self, want_branch: Optional[bool] = None, want_build: Optional[bool] = None
    ) -> str:
        """Get the formatted version str.

        :param want_branch: Boolean to enable or disable adding the branch name to the version
            If None: follows `is_master_like()`
        :param want_build: Boolean to enable or disable adding the build number to the version
            If None: follows `is_master_like()`

        :return: The formatted version str.
        """
        branch = self.get_git_branch()
        is_master = self.is_master_like(branch)
        if want_branch is None:
            want_branch = not is_master
        if want_build is None:
            want_build = not is_master

        version_parts = [str(self)]
        if want_branch:
            version_parts.append(self.safe_str(branch).lower())
        if self.commit_distance:
            version_parts.append(f"c{self.commit_distance:d}")
        if want_build and self.build_number:
            version_parts.append(f"b{self.build_number:d}")

        return "-".join(version_parts)

    def validate(self, fields=None):
        """Validate the current version."""
        super().validate(fields=fields)
        branch = self.get_git_branch()
        if self.is_master_like(branch):
            self._validate_master_branch(branch)
        else:
            self._validate_other_branch(branch)

    def _validate_master_branch(self, branch: str):
        if self.is_strict:
            if self.fields[-1] == 0 and not self.is_single_trunk:
                raise VersionError(
                    f'Version "{str(self)}" for branch "{branch}" must not end in ".0"'
                )
            if self.commit_distance != 0:
                raise VersionError(
                    f'The commit distance ({self.commit_distance}) on "{branch}" must be 0'
                )
            return
        # log warnings only if no strict checking:
        if self.commit_distance != 0:
            Logger.warning(
                "The commit distance (%d) should be 0 for `%s`",
                self.commit_distance,
                branch,
            )
        if self.fields[-1] == 0 and not self.is_single_trunk:
            Logger.warning(
                'Version "%s" for branch "%s" should not end in ".0"',
                str(self),
                branch,
            )

    def _validate_other_branch(self, branch: str):
        if self.is_single_trunk:
            return
        if self.is_strict:
            if self.fields[-1] != 0:
                raise VersionError(
                    f'The version for branch "{branch}" must end in ".0"'
                )
            return
        # Not strict: warn if last field is not zero, only.
        if self.fields[-1] != 0:
            Logger.warning(
                'Version "%s" for branch "%s" should end in ".0"', str(self), branch
            )

    def ensure_latest(self, name: str):
        """Ensure we use the latest tag of the same commit.

        This function will update the current version matching `name` to the largest
        version tag which points to the *same* commit as `name`.

        Note: This simple algorithm assumes that support or master branches
        may carry multiple versions for the same commit.
        However, such a commit may *never* appear and tagged as `develop` branch,
        the result would show the higher `develop` version tag as `master` version.
        As the `develop` is normally at another commit an empty commit on `develop`
        with the version tag will even avoid the edge case where both branches
        share the same commit.

        To reduce false positives or negatives, a master version tag
        may be separated by an empty commit.

        Any persistent `develop` branches should be tagged once, only.
        i.e. at the beginning of a develop cycle to add one or more feature branches.

        Any auxiliary branches (i.e. feature, bugfix, hotfix) are never tagged.

        :param name: The current tag found.
        :return: The highest tag matching the same commit.
        """
        tag = GitTagManager(self.namespace)
        ver = tag.find_tag_commit(name)
        self.parse(ver)

    def _parse_commit_info(self, commit_info: str):
        match = COMMIT_INFO_RE.match(commit_info)
        if not match:
            raise VersionError(f'Malformed version: "{commit_info}"')
        self.commit_distance = int(match.group(1))
        self.commit_hash = match.group(2)

    def _parse_version_string(self, version_str: str):
        """Parse git version string into components."""
        # Clear separation of concerns
        self.commit_distance = 0
        self.commit_hash = None

        super().parse(version_str)

        # Handle extra commit info separately
        if self.extra and self.extra.startswith("-"):
            self._parse_commit_info(self.extra[1:])

        # Ensure latest tag for same commit
        self.ensure_latest(self.get_escaped_version())

    def load(self):
        """Load version from git tag."""
        try:
            # Use proper git describe with error handling
            result = subprocess.check_output(
                ["git", "describe", "--tags", f"--match={self.namespace}[0-9]*"],
                text=True,
                encoding=ENCODING,
            )

            version_str = result.splitlines()[0] if result else ""
            self._parse_version_string(version_str)
        except (FileNotFoundError, subprocess.CalledProcessError) as err:
            raise VersionError(f"No version tag found: {str(err)}") from err

    def save(self):
        """Save the updated version as new git tag.

        Note: as git tags must be unique, overwriting an existing version
        is NOT allowed.
        """
        name = self.get_escaped_version()
        tag = GitTagManager(self.namespace)
        tag.create_tag(name, f"Version: {str(self)}")
