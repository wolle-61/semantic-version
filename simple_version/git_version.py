"""A semantic version tracker for git repositories.

The semantic version is stored as a git tag (simple or annotated)
which consist of a fixed namespace prefix, followed by the version string.
The version string may consist of one or more digit groups seperated by '.'
characters, i.e. '2.0.1.1'. The namespace must not be empty and should not end
with a digit.
The default namespace 'v' followed by (at least) a digit makes this version
tags somewhat unique to any other user defined tags.

Basic rules:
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
as text but with slashes removed. Otherwise the version string may enforce
sub directories when used as part of a filename.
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

# git describe output looks like:
# VERSION - DISTANCE - HASH i.e. "v1.2.0-4-geeabcc7" with:
# - VERSION: "v1.2.0" The git tag matched
# - DISTANCE: "4" The commit distance as number of commits from HEAD
# - HASH: "geeabcc7" The git SHA identifier of the commit,
#   prefixed by the letter "g".
COMMIT_INFO_RE = re.compile(r"^(\d+)-g([\da-f]+)$")

DEFAULT_MASTER_NAME = "master"
MASTER_NAME_RE = re.compile(f"^(({DEFAULT_MASTER_NAME})|(support-\\d+\\.\\d+))$")


class GitVersion(SimpleVersion):
    def __init__(
        self,
        *args,
        build_number: Optional[str] = None,
        master_name: Optional[str] = DEFAULT_MASTER_NAME,
        master_re: Optional[re.Pattern] = MASTER_NAME_RE,
        **kwargs,
    ):
        """Create a git version instance.

        :param build_number: The optional build_number override.
            If unset or 0, the build_number is read from the environment
            variables "bamboo_buildNumber", "BUILD_NUMBER".
            If no build number is available the fallback default is 0.
        :param master_name: The main or master branch's name, default: 'master'
        :param master_re: RE to match a master like branch, includes any
            support or release branches.
        :param kwargs: Version() setup arguments
        """
        if "max_fields" in kwargs:
            super().__init__(*args, **kwargs)
        else:
            super().__init__(*args, max_fields=3, **kwargs)
        self.master_name = master_name
        self.master_re = master_re if isinstance(master_re, re.Pattern) else None
        self.commit_distance = 0
        self.commit_hash = None
        # note: ignore exitcode, may not have a valid branch name
        # or the directory does not contain a git repository
        try:
            content = subprocess.check_output(
                ["git", "symbolic-ref", "--short", "HEAD"], universal_newlines=True
            )
            self._git_branch = content.splitlines()[0].strip() if content else ""
        except subprocess.CalledProcessError:
            self._git_branch = ""
        if not build_number:
            # get the default buld number from environment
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

    def get_branch(self, default: Optional[str] = None) -> str:
        """Get the current branch name.

        :param default: The default branch name if a git branch
            cannot be found.
        :raise VERSION_PARAMETER_ERROR: If no git branch was found
            AND default is None.
        """
        if self._git_branch:
            return self._git_branch
        if default is None:
            raise VersionParameterError("Unable to fetch the git branch")
        return default

    def get_formatted_version(self, force_master: bool = False) -> str:
        """Get the formatted version str.

        :param force_master: flag to assume the master branch
        :return: The formatted version str.
        """
        ver = str(self)
        branch = self.get_branch()
        if not force_master and branch != self.master_name:
            ver += f"-{self.safe_str(branch)}"
        if self.commit_distance:
            ver += f"-c{str(self.commit_distance)}"
        if self.build_number:
            ver += f"-b{str(self.build_number)}"
        return ver.lower()

    def validate(self):
        """Validate the current version."""
        super().validate()
        if self.master_re:
            branch = self.get_branch(self.master_name)
            # if a master_re is set to parse any master like branches,
            # any master like branch MUST have a commit distance of 0.
            if self.master_re.match(branch):
                if self.fields[-1] == 0:
                    raise VersionInvalidError(
                        f'The version for branch "{branch}" should not end in ".0"'
                    )
                if self.commit_distance != 0:
                    raise VersionParameterError(
                        f"invalid commit distance: {str(self.commit_distance)}"
                        f" for branch: {branch}"
                    )
            elif self.fields[-1] != 0:
                logging.warning(
                    'Version "%s" should end with ".0" for branch "%s"',
                    str(self),
                    branch,
                )
                if self.commit_distance == 0:
                    logging.warning(
                        'The commits should be non zero for branch "%s"', branch
                    )

    def ensure_latest(self, name: str) -> bool:
        """Ensure we use the latest tag of the same commit.

        Note: the simple algorithm assumes that support or master branches
        may carry multiple versions for the same commit.
        To reduce false positives or negatives, a master version tag
        may be seperated by an empty commit.
        Any develop branches should be tagged once, only. i.e. at the begin
        of a develop cycle to add one or more feature branches.
        Any auxillary branches (i.e. feature, bugfix, hotfix) are never tagged.

        :param name: The current tag found.
        :return: The highest tag matching the same commit.
        """
        all_tags = {}
        commit = None
        try:
            content = subprocess.check_output(
                ["git", "show-ref", "--tags", "-d"], universal_newlines=True
            )
        except subprocess.CalledProcessError:
            content = ""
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
        if not commit:
            commit = all_tags.get(name)
            if not commit:
                raise VersionInvalidError(f'commit for tag "{str(name)}" not found')
            commit = commit[0]
        other = SimpleVersion(
            "",
            namespace=self.namespace,
            max_value=self.max_value,
            min_fields=self.min_fields,
            max_fields=self.max_fields,
        )
        for key, value in all_tags.items():
            if key != name and commit in value:
                try:
                    other.parse(key)
                    if other.fields > self.fields:
                        logging.debug(
                            'Overriding version "%s" to "%s"', str(self), str(other)
                        )
                        self.parse(key)
                    else:
                        logging.debug(
                            'Version "%s" is same commit as "%s" (ignored)',
                            str(other),
                            str(self),
                        )
                except VersionError as exc:
                    logging.warning('Ignored tag "%s": %s', key, str(exc))

    def load(self):
        """Read the current version from a matching git tag.

        :raise VersionParameterError: If no version tag was set, yet.
        """
        # note: git --match argument is a fnmatch and nor a RE.
        try:
            content = subprocess.check_output(
                ["git", "describe", "--tags", f"--match={self.namespace}[0-9]*"],
                universal_newlines=True,
            )
            describe = content.splitlines()[0].strip() if content else ""
        except subprocess.CalledProcessError as err:
            raise VersionParameterError("No version found") from err
        ver, _sep, extra = describe.partition("-")
        self.commit_distance = 0
        self.commit_hash = None
        super().parse(ver)
        self.ensure_latest(ver)
        if not extra:
            return
        match = COMMIT_INFO_RE.match(extra)
        if not match:
            raise VersionParameterError(f'Invalid git version: "{describe}"')
        self.commit_distance = int(match.group(1))
        self.commit_hash = match.group(2)

    def save(self):
        """Save the updated version as new git tag.

        Note: as git tags must be unique, overwriting an existing version
        is NOT allowed.
        """
        ver = str(self)
        name = self.get_escaped_version()
        cmd = ["git", "tag", "-a", "-m", f"Version: {ver}", name]
        try:
            subprocess.run(cmd, check=True)
        except subprocess.CalledProcessError as exc:
            raise VersionParameterError(f"Unable to set version {name}") from exc
