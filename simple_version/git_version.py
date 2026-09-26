"""A semantic version tracker for git repositories.

The semantic version is stored as a git tag (simple or annotated)
which consist of a fixed namespace prefix, followed by the version string.
The version string may consist of one or more digit groups separated by '.'
characters, i.e. '2.0.1.1'. The namespace must not be empty and should not end
with a digit.
The default namespace 'v' followed by (at least) a digit makes this version
tags unique to any other user defined tags.

Rules for permanent develop branches:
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

Rules for single trunk approach:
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
"""

import logging
import os
import re
import subprocess
from pathlib import Path
from typing import Optional

from .version import (
    SimpleVersion,
    VersionError,
    VersionInvalidError,
    VersionParameterError,
    maybe_version,
)

Logger = logging.getLogger()
ENCODING = 'utf-8'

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


class GitVersion(SimpleVersion):
    def __init__(
        self,
        *args,
        build_number: Optional[str] = None,
        branch: Optional[str] = None,
        master_pattern: str = MASTER_PATTERN,
        is_strict: bool = False,
        **kwargs,
    ):
        """Create a git version instance.

        :param build_number: The optional build_number override.
            If unset or 0, the build_number is read from the environment
            variable "BUILD_NUMBER".
            If no build number is available the fallback default is 0.
        :param branch: The optional branch override.
        :param master_pattern: A pattern to compiled as RE to match any
            master like branch which includes any support or release branches.
        :param kwargs: Version() set up arguments
        """
        if "max_fields" in kwargs:
            super().__init__(*args, **kwargs)
        else:
            super().__init__(*args, max_fields=3, **kwargs)
        self.master_re = (
            re.compile(master_pattern) if isinstance(master_pattern, str) else None
        )
        self.commit_distance = 0
        self.commit_hash = None
        self.is_strict = is_strict
        # note: ignore exitcode, may not have a valid branch name
        # or the directory does not contain a git repository
        if branch:
            self._git_branch = branch
        else:
            try:
                content = subprocess.check_output(
                    ["git", "symbolic-ref", "--short", "HEAD"],
                    universal_newlines=True,
                    encoding=ENCODING,
                )
                self._git_branch = content.splitlines()[0].strip() if content else ""
            except (subprocess.CalledProcessError, FileNotFoundError) as err:
                Logger.warning('Unable to determine the git branch: "%s"', str(err))
                self._git_branch = ""
        if not build_number:
            # get the default build number from the environment
            build_number = os.getenv("BUILD_NUMBER")
        self.build_number = (
            int(build_number) if (build_number and build_number.isdigit()) else 0
        )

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

    def get_branch(self, default: str = "") -> str:
        """Get the current branch name.

        :param default: The default branch name if a git branch
            cannot be found.
        :raise VERSION_PARAMETER_ERROR: If no git branch was found
            AND default is empty or unset.
        """
        if self._git_branch:
            return self._git_branch
        if not default:
            raise VersionParameterError("Unable to fetch the git branch")
        return default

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
        ver = str(self)
        branch = self.get_branch()
        if self.is_master_like(branch):
            want_branch = False if want_branch is None else want_branch
            want_build = False if want_build is None else want_build
        else:
            want_branch = True if want_branch is None else want_branch
            want_build = True if want_build is None else want_build
        if want_branch:
            ver += f"-{self.safe_str(branch)}"
        if self.commit_distance:
            # Add the non-zero commit distance with a leading "-c":
            ver += f"-c{str(self.commit_distance)}"
        if want_build and self.build_number:
            # Add the non-zero build number with a leading "-b":
            ver += f"-b{str(self.build_number)}"
        return ver.lower()

    def validate(self):
        """Validate the current version."""
        super().validate()
        if self.master_re:
            branch = self.get_branch()
            # if a master_re is set to parse any master like branches,
            # any master like branch MUST have a commit distance of 0.
            if self.is_master_like(branch):
                if self.fields[-1] == 0:
                    if self.is_strict:
                        raise VersionInvalidError(
                            f'The version for branch "{branch}" should not end in ".0"'
                        )
                    Logger.warning(
                        'version "%s" for branch "%s" ends in ".0"', str(self), branch
                    )
                if self.commit_distance != 0:
                    raise VersionInvalidError(
                        f'The commit distance on "{branch}" must be 0'
                    )
            else:
                if self.fields[-1] != 0:
                    Logger.warning(
                        'Version "%s" should end in ".0" for branch "%s"',
                        str(self),
                        branch,
                    )
                if self.commit_distance == 0:
                    Logger.warning(
                        'The commit distance should not be zero for branch "%s"', branch
                    )

    def _parse_tag_refs(self, name: str, content: str) -> tuple:
        """Helper for ensure_latest to parse the tag refs as python dict.

        :param name: The name of the version tag.
        :param content: The content of the command `git show-ref --tags -d`.
        :return: A tuple of a dict with all tag refs and the git commit ID.
        """
        all_tags = {}
        commit = ""
        for line in content.splitlines():
            args = line.strip().split()
            if len(args) == 2 and args[1].startswith("refs/tags/"):
                key = Path(args[1]).name
                if not maybe_version(key, self.namespace):
                    continue
                if key.endswith("^{}"):
                    # i.e. the annotated tag reference
                    key = key[:-3]
                    if key == name:
                        commit = args[0]
                # else: the tag itself or even a non-annotated tag.
                if key in all_tags:
                    all_tags[key] += [args[0]]
                else:
                    all_tags[key] = [args[0]]
        return all_tags, commit

    def _update_version_from_tag_refs(self, all_tags: dict, name: str, commit: str):
        """Update the current version to the highest version tag matching.

        :param all_tags: A dict with all tag refs and the git commit ID.
        :param name: The name of the version tag.
        :param commit: The git commit ID associated with `name`.
        """
        for key, value in all_tags.items():
            if key != name and commit in value:
                try:
                    other = self.to_simple_version(key)
                    if other > self:
                        # tag `key` names a higher version of the same commit.
                        Logger.debug(
                            'Overriding version "%s" to "%s"', str(self), str(other)
                        )
                        self.parse(key)
                    else:
                        Logger.debug(
                            'Version "%s" is same or less than "%s" (ignored)',
                            str(other),
                            str(self),
                        )
                except VersionError as exc:
                    Logger.warning('Ignored unparsable tag "%s": %s', key, str(exc))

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
        try:
            # list tag refs (available since git 2.11 - debian stretch) like:
            # `SHA1 TAG_PATH` where `TAG_PATH` ends with a verbatim "^{}" to
            # identify an annotated tag reference.
            content = subprocess.check_output(
                ["git", "show-ref", "--tags", "-d"],
                universal_newlines=True,
                encoding=ENCODING,
            )
        except subprocess.CalledProcessError:
            content = ""
        all_tags, commit = self._parse_tag_refs(name, content)
        if not commit:
            commit = all_tags.get(name)
            if not commit:
                raise VersionInvalidError(f'commit for tag "{str(name)}" not found')
            commit = commit[0]
            Logger.warning('fallback to commit "%s" for tag "%s"', commit, name)
        self._update_version_from_tag_refs(all_tags, name, commit)

    def load(self):
        """Read the current version from a matching git tag.

        :raise VersionParameterError: If no version tag was set.
        """
        # note: git --match argument is a `fnmatch` and not a RE.
        try:
            content = subprocess.check_output(
                ["git", "describe", "--tags", f"--match={self.namespace}[0-9]*"],
                universal_newlines=True,
                encoding=ENCODING,
            )
            describe = content.splitlines()[0].strip() if content else ""
        except (FileNotFoundError, subprocess.CalledProcessError) as err:
            raise VersionParameterError("No version found") from err
        self.commit_distance = 0
        self.commit_hash = None
        super().parse(describe)
        extra = self.extra
        self.extra = ""
        self.ensure_latest(self.get_escaped_version())
        if not extra.startswith("-"):
            if extra:
                raise VersionParameterError(f'Malformed version "{describe}"')
            return
        extra = extra[1:]
        match = COMMIT_INFO_RE.match(extra)
        if not match:
            raise VersionParameterError(f'Malformed version: "{describe}"')
        self.commit_distance = int(match.group(1))
        self.commit_hash = match.group(2)

    def save(self):
        """Save the updated version as new git tag.

        Note: as git tags must be unique, overwriting an existing version
        is NOT allowed.
        """
        name = self.get_escaped_version()
        cmd = ["git", "tag", "-a", "-m", f"Version: {str(self)}", name]
        try:
            subprocess.run(cmd, check=True)
        except (FileNotFoundError, subprocess.CalledProcessError) as exc:
            raise VersionParameterError(f'Unable to add git tag "{name}"') from exc
