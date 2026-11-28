"""Creates the issues from issues.md on GitHub and assigns them to the team.

Needs: GitHub CLI (`gh`), logged in:       winget install GitHub.cli  ->  gh auth login
Run (from the repo root):                  python liberhack-issues/create_issues.py
Preview without changing anything:         python liberhack-issues/create_issues.py --dry-run

Safe to run again: an issue whose title already exists is not created twice and its
description is not touched (so ticked boxes survive). Only a missing assignee is added.
"""

import json
import subprocess
import sys
from pathlib import Path

REPO = "UMMustafa23/liberhack-team"
USERS = {
    "Ulvie": "UMMustafa23",
    "Mikita": "mvolkov22",
    "Sheniz": "SHIAli23",
    "Valeria": "VMDamyanova23",
    "Mariela": "MQApostolova24",
    "Desi": "DVPeeva23",
}
COLORS = {
    "All": "6b7280",
    "Ulvie": "4f46e5",
    "Mikita": "0891b2",
    "Sheniz": "7c3aed",
    "Valeria": "db2777",
    "Mariela": "ea580c",
    "Desi": "16a34a",
    "saturday": "facc15",
    "stretch": "cbd5e1",
}

DRY = "--dry-run" in sys.argv


def gh(*args: str, stdin: str | None = None) -> str:
    result = subprocess.run(
        ["gh", *args], input=stdin, capture_output=True, text=True, encoding="utf-8"
    )
    if result.returncode != 0:
        sys.exit(f"gh {args[0]} {args[1]} failed:\n{result.stderr}")
    return result.stdout


def change(*args: str, stdin: str | None = None) -> None:
    """A gh call that changes something on GitHub. Skipped in a dry run."""
    if not DRY:
        gh(*args, stdin=stdin)


def parse(path: Path) -> list[tuple[str, str, str]]:
    issues, current = [], None
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("## ") and " | " in line:
            if current:
                issues.append(current)
            label, title = line[3:].split(" | ", 1)
            current = [label.strip(), title.strip(), []]
        elif current:
            current[2].append(line)
    if current:
        issues.append(current)
    return [(label, title, "\n".join(body).strip()) for label, title, body in issues]


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    issues = parse(Path(__file__).with_name("issues.md"))
    print(f"{len(issues)} issues -> {REPO}" + (" (dry run)" if DRY else ""))

    for name, color in COLORS.items():
        change("label", "create", name, "--repo", REPO, "--color", color, "--force")

    existing = {
        i["title"]: i
        for i in json.loads(
            gh("issue", "list", "--repo", REPO, "--state", "all", "--limit", "500",
               "--json", "number,title,assignees")
        )
    }
    # Only people who accepted the repository invitation can be assigned.
    assignable = {u.lower() for u in gh("api", f"repos/{REPO}/assignees", "--jq", ".[].login").split()}
    skipped = set()

    for label, title, body in issues:
        wanted = list(USERS.values()) if label == "All" else [USERS[label]]
        skipped.update(u for u in wanted if u.lower() not in assignable)
        wanted = [u for u in wanted if u.lower() in assignable]
        found = existing.get(title)

        if found:
            current = {a["login"].lower() for a in found["assignees"]}
            missing = [u for u in wanted if u.lower() not in current]
            if missing:
                print(f"assign #{found['number']} -> {', '.join(missing)}")
                change("issue", "edit", str(found["number"]), "--repo", REPO,
                       "--add-assignee", ",".join(missing))
            continue

        print(f"create [{label}] {title}")
        args = ["issue", "create", "--repo", REPO, "--title", title, "--body-file", "-",
                "--label", label, "--label", "saturday"]
        if title.startswith("[Stretch]"):
            args += ["--label", "stretch"]
        if wanted:
            args += ["--assignee", ",".join(wanted)]
        change(*args, stdin=body)

    if skipped:
        print(f"Not assigned (invitation not accepted yet): {', '.join(sorted(skipped))}. Run again later.")
    print("Done.")


if __name__ == "__main__":
    main()
