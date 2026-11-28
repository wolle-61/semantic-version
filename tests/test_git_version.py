"""Pytest unit tests for GitVersion.

Tests cover:
- Initialization and branch detection
- safe_str()
- get_branch()
- is_master_like()
- get_formatted_version()
- validate()
- ensure_latest()
- load()
- save()
"""

import subprocess
from unittest.mock import MagicMock, patch

import pytest

# ruff: disable I001
from simple_version.exceptions import VersionError
from simple_version.git_version import (
    COMMIT_INFO_RE,
    GitTagManager,
    GitVersion,
)
from simple_version.util import get_single_trunk
from simple_version.version import SimpleVersion

# ===========================================================================
# Helpers
# ===========================================================================


def _make_gv(branch="develop", build_number=0, **kwargs) -> GitVersion:
    """Return a GitVersion with git subprocess calls mocked away."""
    with patch("subprocess.check_output", return_value=branch):
        gv = GitVersion(build_number=build_number, **kwargs)
    return gv


# ===========================================================================
# COMMIT_INFO_RE
# ===========================================================================


class TestCommitInfoRe:
    def test_valid_match(self):
        m = COMMIT_INFO_RE.match("4-geeabcc7")
        assert m is not None
        assert m.group(1) == "4"
        assert m.group(2) == "eeabcc7"

    def test_zero_distance(self):
        m = COMMIT_INFO_RE.match("0-gabcdef1")
        assert m is not None
        assert m.group(1) == "0"

    def test_no_match_missing_g_prefix(self):
        assert COMMIT_INFO_RE.match("4-abcdef1") is None

    def test_no_match_extra_text(self):
        assert COMMIT_INFO_RE.match("4-gabcdef1-extra") is None

    def test_no_match_empty(self):
        assert COMMIT_INFO_RE.match("") is None


# ===========================================================================
# SimpleVersion parsing limits
# ===========================================================================


class TestSimpleVersionParsing:
    def test_parse_rejects_more_than_max_fields(self):
        version = SimpleVersion(max_fields=3)

        with pytest.raises(VersionError):
            version.parse("1.2.3.4")

    def test_parse_rejects_field_over_max_value(self):
        version = SimpleVersion(max_value=5)

        with pytest.raises(VersionError):
            version.parse("1.6")


# ===========================================================================
# GitTagManager
# ===========================================================================


class TestGitTagManager:
    def test_finds_higher_lightweight_tag_on_same_commit(self):
        manager = GitTagManager(namespace="v")
        refs = "aaa111 refs/tags/v1.2.0\naaa111 refs/tags/v1.3.0\n"

        with patch("subprocess.check_output", return_value=refs):
            result = manager.find_tag_commit("v1.2.0")

        assert result == "1.3.0"

    def test_missing_tag_is_reported_when_other_tags_exist(self):
        manager = GitTagManager(namespace="v")
        refs = "aaa111 refs/tags/v2.0.0\n"

        with patch("subprocess.check_output", return_value=refs):
            with pytest.raises(VersionError):
                manager.find_tag_commit("v1.2.0")


# ===========================================================================
# Git command error handling
# ===========================================================================


class TestGitUtilities:
    def test_missing_git_executable_raises_version_error(self):
        with patch("subprocess.check_output", side_effect=FileNotFoundError("git")):
            with pytest.raises(VersionError):
                get_single_trunk(False, False)


# ===========================================================================
# Initialisation
# ===========================================================================


class TestInit:
    def test_default_branch_from_git(self):
        gv = GitVersion()
        with patch("subprocess.check_output", return_value="feature/foo\n"):
            assert gv.get_git_branch() == "feature/foo"

    def test_branch_override(self):
        gv = GitVersion(branch="hotfix/bar")
        assert gv._branch == "hotfix/bar"

    def test_git_not_found_raises(self):
        gv = GitVersion()
        with (
            patch(
                "subprocess.check_output",
                side_effect=FileNotFoundError,
            ),
            pytest.raises(VersionError),
        ):
            gv.get_git_branch()

    def test_build_number_from_arg(self):
        gv = GitVersion(branch="main", build_number=42)
        assert gv.build_number == 42

    def test_build_number_non_digit_raises(self):
        with pytest.raises(TypeError):
            gv = GitVersion(branch="main", build_number="abc")

    def test_build_number_default_zero(self, monkeypatch):
        gv = GitVersion(branch="main")
        assert gv.build_number == 0

    def test_commit_distance_starts_at_zero(self):
        gv = GitVersion(branch="main")
        assert gv.commit_distance == 0

    def test_commit_hash_is_empty(self):
        gv = GitVersion(branch="main")
        assert gv.commit_hash == ""


# ===========================================================================
# safe_str
# ===========================================================================


class TestSafeStr:
    @pytest.mark.parametrize(
        "inp,expected",
        [
            ("feature/my-branch", "feature-my-branch"),
            ("release/1.2.3", "release-1-2-3"),
            ("normal", "normal"),
            ("a//b", "a-b"),
            ("a  b", "a-b"),
            ("a---b", "a-b"),
            ("", ""),
        ],
    )
    def test_replacements(self, inp, expected):
        assert GitVersion.safe_str(inp) == expected

    def test_underscore_preserved(self):
        assert GitVersion.safe_str("my_branch") == "my_branch"


# ===========================================================================
# get_branch
# ===========================================================================


class TestGetBranch:
    def test_returns_branch_when_set(self):
        gv = GitVersion(branch="develop")
        assert gv._branch == "develop"
        assert gv.get_git_branch() == "develop"

    def test_returns_default_when_no_branch(self):
        gv = GitVersion(branch="")
        gv._branch = ""
        with patch(
            "subprocess.check_output",
            side_effect=subprocess.CalledProcessError(128, "git"),
        ):
            assert gv.get_git_branch(default="fallback") == "fallback"

    def test_raises_when_no_branch_and_no_default(self):
        with patch(
            "subprocess.check_output",
            side_effect=subprocess.CalledProcessError(128, "git"),
        ):
            gv = GitVersion()
            gv._branch = ""
            with pytest.raises(VersionError):
                gv.get_git_branch()


# ===========================================================================
# is_master_like
# ===========================================================================


class TestIsMasterLike:
    @pytest.mark.parametrize(
        "branch",
        [
            "master",
            "main",
            "support-1",
            "support-PRODUCT-1.12",
            "release-1.0",
            "rel-2",
            "release-foo-1.2.3",
        ],
    )
    def test_master_like_branches(self, branch):
        gv = GitVersion(branch=branch)
        assert gv.is_master_like(branch) is True

    @pytest.mark.parametrize(
        "branch",
        [
            "develop",
            "feature/foo",
            "hotfix-123",
            "bugfix/bar",
        ],
    )
    def test_non_master_branches(self, branch):
        gv = GitVersion(branch=branch)
        assert gv.is_master_like(branch) is False

    def test_explicit_branch_arg(self):
        gv = GitVersion(branch="develop")
        assert gv.is_master_like("master") is True
        assert gv.is_master_like("develop") is False

    def test_no_master_re_returns_false(self):
        gv = GitVersion(branch="master", master_pattern=None)
        # master_re is None → always False
        assert gv.is_master_like("master") is False


# ===========================================================================
# get_formatted_version
# ===========================================================================


class TestGetFormattedVersion:
    def _gv(self, branch, distance=0, build=0, fields=None):
        gv = GitVersion(branch=branch, build_number=build)
        if fields:
            gv.fields = fields
        gv.commit_distance = distance
        return gv

    def test_master_no_branch_suffix(self):
        gv = self._gv("master", fields=[1, 2, 3])
        ver = gv.get_formatted_version()
        assert "master" not in ver

    def test_develop_includes_branch(self):
        gv = self._gv("develop", fields=[1, 2, 0])
        ver = gv.get_formatted_version()
        assert "develop" in ver

    def test_commit_distance_appended(self):
        gv = self._gv("develop", distance=5, fields=[1, 2, 0])
        ver = gv.get_formatted_version()
        assert "-c5" in ver

    def test_zero_distance_not_appended(self):
        gv = self._gv("develop", distance=0, fields=[1, 2, 0])
        ver = gv.get_formatted_version()
        assert "-c" not in ver

    def test_build_number_on_non_master(self):
        gv = self._gv("develop", build=3, fields=[1, 2, 0])
        ver = gv.get_formatted_version()
        assert "-b3" in ver

    def test_build_number_not_on_master(self):
        gv = self._gv("master", build=3, fields=[1, 2, 3])
        ver = gv.get_formatted_version()
        assert "-b3" not in ver

    def test_result_is_lowercase(self):
        gv = self._gv("Feature/Foo", fields=[1, 2, 0])
        ver = gv.get_formatted_version()
        assert ver == ver.lower()

    def test_want_branch_override_false(self):
        gv = self._gv("develop", fields=[1, 2, 0])
        ver = gv.get_formatted_version(want_branch=False)
        assert "develop" not in ver

    def test_want_branch_override_true_on_master(self):
        gv = self._gv("master", fields=[1, 2, 3])
        ver = gv.get_formatted_version(want_branch=True)
        assert "master" in ver

    def test_slashes_replaced_in_branch(self):
        gv = self._gv("feature/my-thing", fields=[1, 2, 0])
        ver = gv.get_formatted_version()
        assert "/" not in ver


# ===========================================================================
# validate
# ===========================================================================


class TestValidate:
    def test_master_zero_trailing_raises(self):
        gv = GitVersion(branch="master", is_single_trunk=False)
        gv.fields = [1, 2, 0]
        gv.commit_distance = 0
        with pytest.raises(VersionError):
            gv.validate()

    def test_master_nonzero_distance_raises(self):
        gv = GitVersion(branch="master", is_single_trunk=False)
        gv.fields = [1, 2, 3]
        gv.commit_distance = 2
        with pytest.raises(VersionError):
            gv.validate()

    def test_master_valid_passes(self):
        gv = GitVersion(branch="master")
        gv.fields = [1, 2, 3]
        gv.commit_distance = 0
        # Should not raise
        gv.validate()

    def test_develop_nonzero_trailing_throws(self):
        gv = GitVersion(branch="develop")
        gv.fields = [1, 2, 3]  # does NOT end in 0
        gv.commit_distance = 0
        gv.is_single_trunk = False
        with pytest.raises(VersionError):
            gv.validate()


# ===========================================================================
# ensure_latest
# ===========================================================================


class TestEnsureLatest:
    _SHOW_REF = (
        "aaa111 refs/tags/v1.2.0\n"
        "aaa111 refs/tags/v1.2.0^{}\n"
        "aaa111 refs/tags/v1.3.0\n"
        "aaa111 refs/tags/v1.3.0^{}\n"
    )

    def test_upgrades_to_higher_tag(self):
        gv = GitVersion(branch="master")
        gv.fields = [1, 2, 0]
        with patch("subprocess.check_output", return_value=self._SHOW_REF):
            gv.ensure_latest("v1.2.0")
        assert gv.fields == [1, 3, 0]

    def test_no_upgrade_when_already_highest(self):
        gv = GitVersion(branch="master")
        gv.fields = [1, 3, 0]
        with patch("subprocess.check_output", return_value=self._SHOW_REF):
            gv.ensure_latest("v1.3.0")
        assert gv.fields == [1, 3, 0]

    def test_show_ref_throws_version_error_on_missing_tag(self):
        gv = GitVersion(branch="master")
        gv.fields = [1, 0, 0]
        with patch("subprocess.check_output", return_value=""):
            with pytest.raises(VersionError):
                gv.ensure_latest("v1.0.0")


# ===========================================================================
# load
# ===========================================================================


class TestLoad:
    def test_simple_tag_no_extra(self):
        gv = GitVersion(branch="master")
        with patch("subprocess.check_output", return_value="v1.2.3\n"):
            with patch.object(gv, "ensure_latest"):
                gv.load()
        assert gv.commit_distance == 0
        assert gv.commit_hash is None

    def test_tag_with_commit_info(self):
        gv = GitVersion(branch="develop")
        describe = "v1.2.0-4-gabcdef1\n"
        with patch("subprocess.check_output", return_value=describe):
            with patch.object(gv, "ensure_latest"):
                gv.load()
        assert gv.commit_distance == 4
        assert gv.commit_hash == "abcdef1"

    def test_no_tag_raises(self):
        gv = GitVersion(branch="master")
        with patch(
            "subprocess.check_output",
            side_effect=subprocess.CalledProcessError(128, "git"),
        ):
            with pytest.raises(VersionError):
                gv.load()

    def test_invalid_extra_raises(self):
        gv = GitVersion(branch="develop")
        with patch("subprocess.check_output", return_value="v1.2.0-BAD\n"):
            with patch.object(gv, "ensure_latest"):
                with pytest.raises(VersionError):
                    gv.load()


# ===========================================================================
# save
# ===========================================================================


class TestSave:
    def test_calls_git_tag(self):
        gv = GitVersion(branch="master")
        gv.fields = [1, 2, 3]
        with patch("subprocess.run") as mock_run:
            mock_run.return_value = MagicMock(returncode=0)
            gv.save()
        mock_run.assert_called_once()
        cmd = mock_run.call_args[0][0]
        assert cmd[0] == "git"
        assert cmd[1] == "tag"
        assert "-a" in cmd

    def test_failure_raises(self):
        gv = GitVersion(branch="master")
        gv.fields = [1, 2, 3]
        with patch(
            "subprocess.run",
            side_effect=subprocess.CalledProcessError(1, "git"),
        ):
            with pytest.raises(VersionError):
                gv.save()
