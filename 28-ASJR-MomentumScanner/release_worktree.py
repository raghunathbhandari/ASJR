"""Prepare a pinned ASJR release checkout without changing the current checkout or IBKR."""
import argparse
import json
import re
import subprocess
from pathlib import Path
import xml.etree.ElementTree as ET

PROJECT = "28-ASJR-MomentumScanner"
MANIFEST = Path(__file__).with_name("release_manifest.json")

def git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], check=True,
                          text=True, capture_output=True).stdout.strip()

def prepare(repo, destination, version, manifest, allow_candidate=False):
    if not re.fullmatch(r"2\.0\.[0-9]+", version) or version not in manifest:
        raise ValueError("Choose a pinned release from the manifest.")
    entry = manifest[version]
    if entry.get("candidate") and not allow_candidate:
        raise ValueError("Unreleased candidate: use --allow-candidate only for isolated testing.")
    commit = entry["commit"]
    if not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise ValueError("Invalid pinned commit.")
    repo = Path(repo).resolve()
    destination = Path(destination).resolve()
    if destination.exists():
        raise ValueError("Destination already exists; refusing to overwrite any files.")
    root = Path(git(repo, "rev-parse", "--show-toplevel")).resolve()
    if root == destination or root in destination.parents:
        raise ValueError("Use a separate sibling checkout outside the active repository.")
    ref = entry.get("ref", "refs/heads/release/" + version)
    expected_prefix = "refs/heads/candidate/" if entry.get("candidate") else "refs/heads/release/"
    if not ref.startswith(expected_prefix) or not re.fullmatch(r"refs/heads/(release|candidate)/[0-9A-Za-z._-]+", ref):
        raise ValueError("Invalid release or candidate reference.")
    actual = git(root, "ls-remote", "--exit-code", "origin", ref).split()
    if actual != [commit, ref]:
        raise ValueError("Remote release reference differs from pinned commit; refusing restore.")
    git(root, "fetch", "--no-tags", "origin", ref)
    if git(root, "rev-parse", "FETCH_HEAD") != commit:
        raise ValueError("Release reference changed during fetch.")
    project = git(root, "show", f"{commit}:{PROJECT}/ASJR.Scanner.csproj")
    if ET.fromstring(project).findtext("./PropertyGroup/Version") != version:
        raise ValueError("Commit's project version does not match selected release.")
    git(root, "worktree", "add", "--detach", str(destination), commit)
    if git(destination, "rev-parse", "HEAD") != commit:
        raise RuntimeError("Checkout verification failed; do not run it.")
    return destination / PROJECT

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("version", help="e.g. 2.0.67")
    parser.add_argument("--repo", required=True, type=Path)
    parser.add_argument("--destination", required=True, type=Path)
    parser.add_argument("--allow-candidate", action="store_true", help="Allow an unreleased test snapshot; never for live trading.")
    args = parser.parse_args()
    try:
        project = prepare(args.repo, args.destination, args.version,
                          json.loads(MANIFEST.read_text(encoding="utf-8")), args.allow_candidate)
    except (ValueError, OSError, subprocess.CalledProcessError, RuntimeError, ET.ParseError) as exc:
        parser.exit(1, f"Restore stopped: {exc}\n")
    print(f"Verified separate source checkout: {project}")
    print("No application started. Build separately, keep existing live files/configuration, and reconcile orders in IBKR before switching.")

if __name__ == "__main__":
    main()
