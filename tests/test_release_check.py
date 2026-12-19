"""The release check run by .github/workflows/release.yml."""

import importlib.util
import json
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parent.parent / ".github" / "scripts" / "release_check.py"
_spec = importlib.util.spec_from_file_location("release_check", SCRIPT)
release_check = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(release_check)

CHANGELOG = """# Changelog

## [Unreleased]
### Added

## [1.2.0] - 2026-12-19
### Changed
- Updated `hdmimatrix` to 0.9.1

## [1.1.0] - 2026-12-18
### Changed
- Updated `hdmimatrix` to 0.8.0
"""


def make_repo(
    root: Path,
    version: str = "1.2.0",
    pins: tuple[str, str, str] = ("0.9.1", "0.9.1", "0.9.1"),
    changelog: str = CHANGELOG,
) -> Path:
    manifest = root / "custom_components" / "avgear_matrix" / "manifest.json"
    manifest.parent.mkdir(parents=True)
    manifest.write_text(
        json.dumps({"version": version, "requirements": [f"hdmimatrix=={pins[0]}"]})
    )
    (root / "requirements_test.txt").write_text(f"pytest\nhdmimatrix=={pins[1]}\n")
    (root / "CLAUDE.md").write_text(f"```bash\npip install hdmimatrix=={pins[2]}\n```\n")
    (root / "CHANGELOG.md").write_text(changelog)
    return root


def test_new_version_is_released(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GITHUB_REPOSITORY", "owner/repo")
    outputs, notes, errors = release_check.check(make_repo(tmp_path), ["v1.0.0", "v1.1.0"])
    assert errors == []
    assert outputs == {"version": "1.2.0", "tag": "v1.2.0", "release": "true"}
    assert notes.startswith("### Changed\n- Updated `hdmimatrix` to 0.9.1")
    assert "[1.1.0]" not in notes
    assert notes.endswith("compare/v1.1.0...v1.2.0")


def test_released_version_is_not_released_again(tmp_path: Path) -> None:
    """Most pushes to main don't change the version."""
    outputs, notes, errors = release_check.check(make_repo(tmp_path), ["v1.1.0", "v1.2.0"])
    assert errors == []
    assert outputs["release"] == "false"
    assert notes is None


def test_missing_changelog_section(tmp_path: Path) -> None:
    _, _, errors = release_check.check(make_repo(tmp_path, version="1.3.0"), ["v1.2.0"])
    assert errors == ["CHANGELOG.md: no '## [1.3.0]' section for this release"]


def test_empty_changelog_section(tmp_path: Path) -> None:
    changelog = CHANGELOG.replace("### Changed\n- Updated `hdmimatrix` to 0.9.1\n", "", 1)
    _, _, errors = release_check.check(make_repo(tmp_path, changelog=changelog), ["v1.1.0"])
    assert errors == ["CHANGELOG.md: the '## [1.2.0]' section is empty"]


def test_version_must_be_higher_than_latest_release(tmp_path: Path) -> None:
    _, _, errors = release_check.check(make_repo(tmp_path, version="1.1.0"), ["v1.0.0", "v1.2.0"])
    assert errors == [
        "custom_components/avgear_matrix/manifest.json: version 1.1.0 is not higher than "
        "the latest release v1.2.0, and has no tag of its own"
    ]


def test_version_must_be_x_y_z(tmp_path: Path) -> None:
    _, _, errors = release_check.check(make_repo(tmp_path, version="1.2"), [])
    assert errors == [
        "custom_components/avgear_matrix/manifest.json: version '1.2' is not of the form x.y.z"
    ]


@pytest.mark.parametrize("released", [False, True])
def test_hdmimatrix_pins_must_match(tmp_path: Path, released: bool) -> None:
    """Checked on every run, released or not."""
    repo = make_repo(tmp_path, pins=("0.9.1", "0.8.0", "0.9.1"))
    _, _, errors = release_check.check(repo, ["v1.2.0"] if released else ["v1.1.0"])
    assert errors == [
        "The hdmimatrix pins don't match: custom_components/avgear_matrix/manifest.json "
        "has 0.9.1, requirements_test.txt has 0.8.0, CLAUDE.md has 0.9.1"
    ]


def test_first_release_has_no_compare_link(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GITHUB_REPOSITORY", "owner/repo")
    outputs, notes, errors = release_check.check(make_repo(tmp_path), [])
    assert errors == []
    assert outputs["release"] == "true"
    assert "compare" not in notes
