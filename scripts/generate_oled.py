#!/usr/bin/env python3
"""Generate Stylus-updateable OLED userstyles from upstream Catppuccin source.

Run on GitHub Actions with GITHUB_REPOSITORY/GITHUB_REF_NAME/GITHUB_RUN_NUMBER
set. Does not edit the original styles/ tree.
"""
import datetime as dt
import hashlib
import os
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
REPOSITORY = os.environ.get("GITHUB_REPOSITORY", "YOUR_USERNAME/userstyles")
BRANCH = os.environ.get("GITHUB_REF_NAME", "main")
RUN_NUMBER = os.environ.get("GITHUB_RUN_NUMBER", "0")

if REPOSITORY == "YOUR_USERNAME/userstyles" or "/" not in REPOSITORY:
    raise SystemExit("Set GITHUB_REPOSITORY=owner/repository (provided by GitHub Actions)")
if not RUN_NUMBER.isdigit():
    raise SystemExit("GITHUB_RUN_NUMBER must contain only digits")

BASE = f"https://raw.githubusercontent.com/{REPOSITORY}/{BRANCH}"


def replace_metadata(source, field, value):
    pattern = rf"(?m)^(@{re.escape(field)}\s+).*$"
    updated, count = re.subn(pattern, lambda m: m.group(1) + value, source, count=1)
    if count != 1:
        raise ValueError(f"Missing @{field} in source userstyle")
    return updated


def normalized_version(source):
    return re.sub(r"(?m)^@version\s+.*$", "@version __VERSION__", source, count=1)


def main():
    lib_files = sorted(p for p in (ROOT / "lib").rglob("*") if p.is_file())
    if not lib_files:
        raise SystemExit("No lib files found")
    digest = hashlib.sha256()
    for lib_file in lib_files:
        digest.update(str(lib_file.relative_to(ROOT)).encode())
        digest.update(lib_file.read_bytes())
    revision = digest.hexdigest()[:12]

    count_new = 0
    count_same = 0
    for path in sorted((ROOT / "styles").glob("*/catppuccin.user.less")):
        slug = path.parent.name
        source = path.read_text()
        if not re.search(r"(?m)^@preprocessor\s+less\s*$", source):
            print(f"SKIP {slug}: not a LESS userstyle")
            continue
        if "https://userstyles.catppuccin.com/lib/" not in source:
            print(f"SKIP {slug}: no standard hosted library import")
            continue

        source = re.sub(
            r'https://userstyles\.catppuccin\.com/lib/([^"\s?]+\.less)(?:\?[^"\s]*)?',
            lambda m: f"{BASE}/lib/{m.group(1)}?oled={revision}",
            source,
        )
        original_name = re.search(r"(?m)^@name\s+(.+)$", source)
        if not original_name:
            raise ValueError(f"Missing @name in {path}")
        source = replace_metadata(source, "name", original_name.group(1).removesuffix(" OLED") + " OLED")
        source = replace_metadata(source, "namespace", f"github.com/{REPOSITORY}/oled/styles/{slug}")
        source = replace_metadata(source, "homepageURL", f"https://github.com/{REPOSITORY}/tree/{BRANCH}/oled/styles/{slug}")
        source = replace_metadata(source, "updateURL", f"{BASE}/oled/styles/{slug}/catppuccin.user.less")
        # Direct support questions to your own fork, not Catppuccin maintainers.
        source = re.sub(r"(?m)^@supportURL\s+.*$", f"@supportURL https://github.com/{REPOSITORY}/issues", source, count=1)

        output = ROOT / "oled" / "styles" / slug / "catppuccin.user.less"
        if output.exists() and normalized_version(output.read_text()) == normalized_version(source):
            count_same += 1
            continue

        # Monotonically increases across workflow runs on a given day.
        release = dt.datetime.now(dt.timezone.utc).strftime("%Y.%m.%d") + f".{RUN_NUMBER}"
        source = replace_metadata(source, "version", release)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(source)
        count_new += 1

    print(f"Generated/updated: {count_new}; unchanged: {count_same}; library digest: {revision}")


if __name__ == "__main__":
    main()
