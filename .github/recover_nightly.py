"""Verify a maintainer's Xcode 27 packages after a hosted runner allocation failure."""
import json
import os
from pathlib import Path
import re
import subprocess
import zipfile
import plistlib

from gh_release import api, sidestore
from ipa import COMBINED, STANDALONE, PACKAGES, HOST, SIDE, ROOT, checksum, inspect, require

# The workflow may have gained recovery support after the source archive was made.
# Never permit source, build settings, identity checks or dependency drift.
CONTROL_FILES = {
    ".github/workflows/build.yml", ".github/recover_nightly.py", "scripts/test-recovery.py",
    "docs/RELEASES.md", "docs/ACTIVE_TASKS.md", "docs/TESTING.md", "docs/INDEX.md",
    "docs/SECURITY.md", "docs/releases/3.8.17.md",
}
ALLOCATION = "The job was not acquired by Runner of type hosted even after multiple attempts"


def require_allocator_failure(repo, run_id, revision):
    require(type(run_id) is int and run_id > 0, "Invalid source run ID")
    prefix = f"actions/runs/{run_id}"
    run = api(repo, prefix)
    require(run["head_sha"] == revision and run["head_branch"] == "main"
            and run["path"] == ".github/workflows/build.yml"
            and run["event"] in ("push", "workflow_dispatch")
            and run["status"] == "completed" and run["conclusion"] == "failure",
            "The named workflow is not a failed main build at the requested revision")
    jobs = api(repo, prefix + "/jobs")
    require(jobs["total_count"] == 1, "Unexpected job count")
    job, = jobs["jobs"]
    require(job["conclusion"] == "cancelled" and not job["runner_id"]
            and not job["steps"] and "xcode-27" in job["labels"], "A build step ran. Fix it before releasing")
    annotations = api(repo, f'check-runs/{job["id"]}/annotations')
    require(any(ALLOCATION in (a.get("message") or "") for a in annotations), "Missing hosted allocation failure")
    return run


def validate_history(archive, controller):
    for sha in (archive, controller):
        require(isinstance(sha, str) and re.fullmatch("[0-9a-f]{40}", sha), "Full revision required")
    subprocess.run(["git", "merge-base", "--is-ancestor", archive, controller], check=True)
    names = subprocess.check_output(["git", "diff", "--name-only", "-z", "--no-renames", archive, controller])
    changed = {os.fsdecode(name) for name in names.split(b"\0") if name}
    require(changed <= CONTROL_FILES, "Application or release validation code changed after the archive")


def verify_draft(draft, revision, pins):
    require(draft["draft"] and draft["prerelease"] and draft["target_commitish"] == revision
            and draft["tag_name"] == "recovery-" + revision, "Incorrect recovery draft")
    require(len(draft["assets"]) == len(PACKAGES) and set(pins) == set(PACKAGES), "Expected two reviewed IPA digests")
    for name in PACKAGES:
        require(isinstance(pins[name], str) and re.fullmatch("[0-9a-f]{64}", pins[name]), "Missing package digest")
        matches = [a for a in draft["assets"] if a["name"] == name]
        require(len(matches) == 1 and matches[0]["state"] == "uploaded"
                and 0 < matches[0]["size"] <= 150 * 1024 * 1024
                and matches[0]["digest"] == "sha256:" + pins[name], f"Staging asset mismatch for {name}")


def verify_packages(revision, pins, side, directory):
    for name in PACKAGES:
        file = Path(name)
        require(checksum(file) == pins[name], f"{name} failed its SHA-256 check")
        inspect(file, commit=revision, expected_side=side)
    with zipfile.ZipFile(COMBINED) as combined, zipfile.ZipFile(STANDALONE) as standalone, \
            zipfile.ZipFile(directory / "SideStore.ipa") as source:
        for ipa in (combined, standalone):
            host = plistlib.loads(ipa.read(HOST + "Info.plist"))
            require(str(host["DTXcode"]).startswith("27"), "The host archive must be built by Xcode 27")
        exe = HOST + host["CFBundleExecutable"]
        require(combined.read(exe) == standalone.read(exe), "Different host executables")
        require(combined.read(SIDE + "Info.plist") == source.read("Payload/SideStore.app/Info.plist"),
                "SideStore plist differs from the verified nightly")
    print("Both Xcode 27 packages match the reviewed SSD hashes and identity checks.")


def get_file(repo, path, output, size):
    # The Actions archive API redirects to a ZIP but rejects the release-asset media type.
    accept = "application/vnd.github+json" if path.startswith("actions/artifacts/") else "application/octet-stream"
    auth = 'header = "Authorization: Bearer ' + os.environ["GITHUB_TOKEN"] + '"\n'
    subprocess.run(["curl", "--silent", "--show-error", "--fail", "--location", "--proto", "=https",
                    "--max-time", "180", "--max-filesize", str(size), "--config", "-",
                    "-H", "Accept: " + accept, "-o", str(output),
                    f"https://api.github.com/repos/{repo}/{path}"], input=auth.encode(), check=True)


def require_validation(repo, run_id, evidence):
    require(type(run_id) is int and run_id > 0, "A successful verification run is required")
    base = f"actions/runs/{run_id}"
    run = api(repo, base)
    require(run["head_sha"] == evidence["controller"] and run["head_branch"] == "main"
            and run["event"] == "repository_dispatch" and run["path"] == ".github/workflows/build.yml"
            and run["conclusion"] == "success", "Unverified workflow")
    name = "distribution-" + evidence["source"]
    assets = api(repo, base + "/artifacts")["artifacts"]
    found = [a for a in assets if a["name"] == name and not a["expired"]]
    require(len(found) == 1, "Missing or ambiguous verification receipt")
    item = found[0]
    require(0 < item["size_in_bytes"] <= 1024 * 1024, "Unexpected receipt size")
    file = Path("tmp/validated.zip")
    get_file(repo, f'actions/artifacts/{int(item["id"])}/zip', file, 1024 * 1024)
    require("sha256:" + checksum(file) == item["digest"], "Verification artifact digest changed")
    with zipfile.ZipFile(file) as bundle:
        require(bundle.namelist().count("recovery.json") == 1
                and bundle.getinfo("recovery.json").file_size < 16384, "Invalid verification record")
        previous = json.loads(bundle.read("recovery.json"))
    require(previous == dict(evidence, publish=False), "The staged package pair has changed since verification")


def recover():
    event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_bytes())
    repo = os.environ["GITHUB_REPOSITORY"]
    require(repo == "Xarber/LiveContainer27" and os.environ["GITHUB_REF"] == "refs/heads/main"
            and os.environ["GITHUB_EVENT_NAME"] == "repository_dispatch"
            and event["action"] == "verify-ssd-nightly"
            and event["sender"]["login"].lower() == repo.split("/")[0].lower(), "Owner dispatch required")
    data = event["client_payload"]
    require(type(data.get("publish")) is bool, "Explicit boolean publication choice required")
    revision, controller = data["source"], os.environ["GITHUB_SHA"]
    require(data["controller"] == controller and api(repo, "commits/main")["sha"] == controller,
            "The reviewed workflow revision is no longer current")
    validate_history(revision, controller)
    run = require_allocator_failure(repo, data["source_run"], revision)
    if controller != revision:
        require_allocator_failure(repo, data["controller_run"], controller)
    nightly = api(repo, "releases/tags/nightly")
    require(all(a["updated_at"] < run["created_at"] for a in nightly["assets"] if a["name"] in PACKAGES),
            "Nightly assets advanced. Review before starting recovery")
    draft_id = data["draft"]
    require(type(draft_id) is int and draft_id > 0, "Invalid staging release ID")
    draft = api(repo, f"releases/{draft_id}")
    verify_draft(draft, revision, data["packages"])
    directory = Path("tmp")
    directory.mkdir()
    settings = json.loads((ROOT / "config/release-metadata.json").read_bytes())
    side = sidestore(directory, settings["sideStore"])
    require(side["sha256"] == data["sideStore"], "SideStore nightly changed since packaging")
    for asset in draft["assets"]:
        get_file(repo, f'releases/assets/{int(asset["id"])}', asset["name"], asset["size"])
    verify_packages(revision, data["packages"], side, directory)
    require(api(repo, "commits/main")["sha"] == controller, "Main changed during verification")
    evidence = {"method": "SSD Xcode 27 archive and GitHub package verification", "source": revision,
                "controller": controller, "sourceRun": run["html_url"], "draft": draft_id,
                "controllerRun": data.get("controller_run"), "publish": data["publish"],
                "packages": data["packages"], "sideStore": side["sha256"]}
    if data["publish"]:
        require_validation(repo, data["validation_run"], evidence)
        evidence["validationRun"] = data["validation_run"]
    (directory / "recovery.json").write_text(json.dumps(evidence, indent=2) + "\n")
    with open(os.environ["GITHUB_OUTPUT"], "a") as out:
        print("revision=" + revision, file=out)
    print("Validated the source-built archive", revision, "using workflow", controller)


if __name__ == "__main__":
    recover()
