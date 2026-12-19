"""Check that the repo is ready to release the version in manifest.json.

Used by .github/workflows/release.yml, on pull requests and on pushes to main.

- The version must look like x.y.z.
- The hdmimatrix pin must be the same in manifest.json, requirements_test.txt
  and the install command in CLAUDE.md.
- If a v<version> tag already exists, there is nothing to release.
- Otherwise the version must be higher than every existing release tag, and
  CHANGELOG.md must have a non-empty "## [<version>]" section, which becomes
  the release notes.

Writes version, tag and release (true or false) to $GITHUB_OUTPUT when set.
Exits non-zero, with GitHub error annotations, if a check fails.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

VERSION_RE = re.compile(r"^(\d+)\.(\d+)\.(\d+)$")
PIN_RE = re.compile(r"hdmimatrix==([^\s\"']+)")

MANIFEST = Path("custom_components/avgear_matrix/manifest.json")
REQUIREMENTS = Path("requirements_test.txt")
CLAUDE_MD = Path("CLAUDE.md")
CHANGELOG = Path("CHANGELOG.md")


def parse_version(text: str) -> tuple[int, int, int] | None:
    m = VERSION_RE.match(text)
    return (int(m[1]), int(m[2]), int(m[3])) if m else None


def release_tags(root: Path) -> list[str]:
    out = subprocess.run(
        ["git", "tag", "--list", "v*"], cwd=root, capture_output=True, text=True, check=True
    ).stdout
    return [t for t in out.split() if parse_version(t[1:])]


def changelog_section(changelog: str, version: str) -> str | None:
    """Return the body of "## [version]", or None if there is no such heading."""
    lines = changelog.splitlines()
    heading = re.compile(rf"^## \[{re.escape(version)}\]")
    for i, line in enumerate(lines):
        if heading.match(line):
            body = []
            for rest in lines[i + 1 :]:
                if rest.startswith("## ["):
                    break
                body.append(rest)
            return "\n".join(body).strip()
    return None


def check(root: Path, tags: list[str]) -> tuple[dict[str, str], str | None, list[str]]:
    """Run the checks. Returns (outputs, release notes or None, errors)."""
    errors: list[str] = []
    manifest = json.loads((root / MANIFEST).read_text())
    version = str(manifest.get("version", ""))
    tag = f"v{version}"
    outputs = {"version": version, "tag": tag, "release": "false"}

    if not parse_version(version):
        return outputs, None, [f"{MANIFEST}: version {version!r} is not of the form x.y.z"]

    pins = {
        str(MANIFEST): PIN_RE.findall(" ".join(manifest.get("requirements", []))),
        str(REQUIREMENTS): PIN_RE.findall((root / REQUIREMENTS).read_text()),
        str(CLAUDE_MD): PIN_RE.findall((root / CLAUDE_MD).read_text()),
    }
    for path, found in pins.items():
        if len(found) != 1:
            errors.append(f"{path}: expected one hdmimatrix==<version> pin, found {len(found)}")
    found_versions = {found[0] for found in pins.values() if len(found) == 1}
    if len(found_versions) > 1:
        detail = ", ".join(f"{p} has {f[0]}" for p, f in pins.items() if len(f) == 1)
        errors.append(f"The hdmimatrix pins don't match: {detail}")

    if tag in tags:
        return outputs, None, errors  # Already released: nothing to do

    released = sorted((parse_version(t[1:]) for t in tags), reverse=True)
    latest = released[0] if released else None
    if latest and parse_version(version) <= latest:  # type: ignore[operator]
        errors.append(
            f"{MANIFEST}: version {version} is not higher than the latest release "
            f"v{'.'.join(map(str, latest))}, and has no tag of its own"
        )

    notes = changelog_section((root / CHANGELOG).read_text(), version)
    if notes is None:
        errors.append(f"{CHANGELOG}: no '## [{version}]' section for this release")
    elif not notes:
        errors.append(f"{CHANGELOG}: the '## [{version}]' section is empty")
    elif latest and os.environ.get("GITHUB_REPOSITORY"):
        server = os.environ.get("GITHUB_SERVER_URL", "https://github.com")
        previous = "v" + ".".join(map(str, latest))
        notes += (
            f"\n\n**Full Changelog**: {server}/{os.environ['GITHUB_REPOSITORY']}"
            f"/compare/{previous}...{tag}"
        )

    if not errors:
        outputs["release"] = "true"
    return outputs, notes, errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--notes", type=Path, help="write the release notes to this file")
    args = parser.parse_args()

    root = Path.cwd()
    outputs, notes, errors = check(root, release_tags(root))

    for error in errors:
        print(f"::error::{error}")
    if errors:
        return 1

    if outputs["release"] == "true":
        print(f"Ready to release {outputs['tag']}.")
        if args.notes and notes:
            args.notes.write_text(notes + "\n")
    else:
        print(f"{outputs['tag']} is already released; nothing to release.")

    if github_output := os.environ.get("GITHUB_OUTPUT"):
        with open(github_output, "a") as f:
            for key, value in outputs.items():
                f.write(f"{key}={value}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
