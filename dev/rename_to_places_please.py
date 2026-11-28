"""One-off: brings a branch started before the Worklight -> Places, Please rename up to date.

Run it on your feature branch, from the repository root, before merging main in:

    git switch my-feature-branch
    python3 dev/rename_to_places_please.py      # get the script from main first, see below
    git commit -am "Rename to Places, Please"
    git merge origin/main

To get the script on a branch that doesn't have it yet:
    git show origin/main:dev/rename_to_places_please.py > /tmp/rename.py && python3 /tmp/rename.py

It makes the same file moves and text replacements the rename made on main, so the merge only
conflicts where your branch and main changed the same lines. Afterwards, grep for anything left:
    git grep -niE 'work[-_ ]?light'

Delete this script once no open branch predates the rename.
"""

import re
import subprocess
from pathlib import Path

MOVES = [
    ("backend/src/worklight", "backend/src/places_please"),
    ("infra/worklight_infra", "infra/places_please_infra"),
]

# Order matters: specific identifiers first, the display name last.
REPLACEMENTS = [
    (r"\bworklight_infra\b", "places_please_infra"),
    (r"WorklightGithubDeploy-", "PlacesPleaseGithubDeploy-"),
    (r"WorklightStack", "PlacesPleaseStack"),
    (r"\bWorklight-(?=\{|\$|staging|production|<)", "PlacesPlease-"),
    (r"src/worklight\b", "src/places_please"),
    (r"(from|import) worklight\b", r"\1 places_please"),
    (r"\bworklight\.(?=[a-z_*])(?!test\b|example\b|session\b|pkce\b)", "places_please."),
    (r"brand/worklight-", "brand/places-please-"),
    (r"worklight\.test\b", "places-please.test"),
    (r"worklight\.example\.org", "places-please.example.org"),
    (r'"worklight-safety"', '"places-please-safety"'),
    (r'DynamoStore\("worklight"', 'DynamoStore("places-please"'),
    (r"tcprescott/worklight\b", "tcprescott/places-please"),
    (r"acme/worklight\b", "acme/places-please"),
    (r'"worklight-', '"places-please-'),
    (r"WORKLIGHT_", "PLACES_PLEASE_"),
    (r'"worklight([.:])', r'"places-please\1'),
    (r"@worklight\b", "@places-please"),
    (r'\["worklight"', '["places_please"'),
    (r'/ "worklight"', '/ "places_please"'),
    (r"the worklight package", "the places_please package"),
    (r'name: str = "worklight"', 'name: str = "places-please"'),
    (r'"worklight-test"', '"places-please-test"'),
    (r'"worklight/google"', '"places-please/google"'),
    (r'"scope": "worklight"', '"scope": "places-please"'),
    (r'"wla_"', '"ppa_"'),
    (r'"wlr_"', '"ppr_"'),
    (r"\bwl_", "pp_"),
    (r"(?<![\w/.-])worklight/", "places_please/"),
    (r"\bWorklight usage/", "Places, Please usage/"),
    (r"\bWorklight\b", "Places, Please"),
]

SKIP = {"uv.lock", "web/package-lock.json", "dev/rename_to_places_please.py"}


def git(*args: str) -> str:
    return subprocess.run(["git", *args], check=True, capture_output=True, text=True).stdout


def old_path(path: str) -> str:
    for old, new in MOVES:
        if path.startswith(new + "/"):
            return old + path[len(new) :]
    return path.replace("brand/places-please-", "brand/worklight-")


def main() -> None:
    main_ref = "origin/main"
    base = git("merge-base", "HEAD", main_ref).strip()
    touched = set(git("diff", "--name-only", base, "HEAD").splitlines())
    for old, new in MOVES:
        if Path(old).is_dir():
            if Path(new).is_dir():
                for f in git("ls-files", old).splitlines():
                    dest = Path(new) / Path(f).relative_to(old)
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    git("mv", "-f", f, str(dest))
            else:
                git("mv", old, new)
    for f in git("ls-files", "web/public/brand").splitlines():
        if "/worklight-" in f:
            git("mv", f, f.replace("/worklight-", "/places-please-"))

    changed = 0
    for f in git("ls-files").splitlines():
        if f in SKIP or not Path(f).is_file():
            continue
        try:
            text = Path(f).read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        new = text
        for pattern, repl in REPLACEMENTS:
            new = re.sub(pattern, repl, new)
        if new != text:
            Path(f).write_text(new, encoding="utf-8")
            changed += 1
    # Files this branch never changed: take main's copy, so main's hand edits don't show up as conflicts.
    on_main = set(git("ls-tree", "-r", "--name-only", main_ref).splitlines())
    for f in git("ls-files").splitlines():
        if f in on_main and old_path(f) not in touched and f not in SKIP:
            git("checkout", main_ref, "--", f)
    print(f"Moved the worklight folders and updated {changed} files. Sorting imports and formatting...")
    subprocess.run(["uv", "run", "ruff", "check", "--fix", "-q", "--select", "I", "backend", "infra", "dev"])
    subprocess.run(["uv", "run", "ruff", "format", "-q", "backend", "infra"])
    print("Check what's left with: git grep -niE 'work[-_ ]?light'")
    print("Lines over 110 columns may need wrapping by hand: uv run ruff check backend infra")


if __name__ == "__main__":
    main()
