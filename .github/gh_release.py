"""Fetch the fork's own source-built SideStore artifact and verify GitHub provenance."""
import argparse
import json
import os
import re
import shutil
import subprocess
import zipfile
from pathlib import Path
from urllib.parse import quote

from ipa import ROOT, SIDE_ID, app_info, checksum, require, validate_zip


def api(repo, route):
    require(re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repo), "Invalid repository")
    command = ["curl", "--silent", "--show-error", "--fail", "--max-time", "40", "--retry", "2",
               "--proto", "=https", "--config", "-", f"https://api.github.com/repos/{repo}/{route}"]
    token = os.environ.get("GITHUB_TOKEN")
    header = f'header = "Authorization: Bearer {token}"\n' if token else ""
    return json.loads(subprocess.check_output(command, input=header.encode()))


def asset_for(release, name):
    require(not release["draft"], "Cannot publish a draft artifact")
    files = [a for a in release["assets"] if a["name"] == name and a["state"] == "uploaded"]
    require(len(files) == 1, f"Missing or ambiguous GitHub asset {name}")
    asset = files[0]
    require(re.fullmatch(r"sha256:[0-9a-f]{64}", asset.get("digest") or ""), f"Missing digest for {name}")
    return asset


def asset_url(repo, tag, name):
    return f"https://github.com/{repo}/releases/download/{quote(tag, safe='')}/{quote(name, safe='')}"


def download(repo, release, path):
    asset = asset_for(release, path.name)
    url = asset_url(repo, release["tag_name"], path.name)
    subprocess.run(["curl", "--fail", "--location", "--silent", "--show-error", "--proto", "=https",
                    "--retry", "2", "--max-time", "180", "--output", str(path), url], check=True)
    require(path.stat().st_size == asset["size"] and asset["digest"] == "sha256:" + checksum(path),
            f"GitHub asset changed or download incomplete: {path.name}")
    return asset


def sidestore(directory, source):
    repo = source["repository"]
    release = api(repo, "releases/tags/nightly")
    commit = api(repo, "git/ref/tags/nightly")["object"]["sha"]
    require(re.fullmatch("[0-9a-f]{40}", commit) and commit in release["body"], "Inconsistent SideStore tag")
    if commit != source["minimumCommit"]:
        comparison = api(repo, f"compare/{source['minimumCommit']}...{commit}")
        require(comparison["status"] == "ahead", "SideStore nightly is missing the required authentication patch")
    runs = api(repo, f"actions/workflows/nightly.yml/runs?head_sha={commit}&status=success&per_page=20")
    asset = asset_for(release, "SideStore.ipa")
    candidates = [r for r in runs["workflow_runs"] if r["head_sha"] == commit and r["head_branch"] == "develop"
                  and r["created_at"] <= asset["updated_at"] <= r["updated_at"] and r["conclusion"] == "success"]
    require(candidates, "No successful SideStore nightly produced this asset")
    run = candidates[0]
    directory.mkdir(exist_ok=True, parents=True)
    ipa = directory / "SideStore.ipa"
    download(repo, release, ipa)
    with zipfile.ZipFile(ipa) as archive:
        validate_zip(archive)
        info = app_info(archive, "Payload/SideStore.app/", SIDE_ID)
        version = info["CFBundleShortVersionString"]
        base, _, revision = version.rpartition("+")
        require(base.endswith(f".{run['run_number']}") and len(revision) >= 7 and commit.startswith(revision),
                "SideStore version and CI run differ")
        require(str(info["DTXcode"]).startswith("27"), "SideStore must use Xcode 27")
    receipt = dict(version=version, build=info["CFBundleVersion"], commit=commit, run=run["html_url"],
                   sha256=checksum(ipa), assetID=asset["id"])
    print(f"{receipt['sha256']}  SideStore.ipa")
    print(f"Verified SideStore {version} from {receipt['run']}")
    (directory / "sidestore.json").write_text(json.dumps(receipt, indent=2) + "\n")
    return receipt


def local_sidestore(directory, checkout, source):
    """Package a local source build only outside Actions. Never substitute it for a CI release."""
    require(not os.environ.get("GITHUB_ACTIONS"), "Actions requires a verified nightly")
    checkout = checkout.resolve(strict=True)
    git = ["git", "-C", str(checkout)]
    commit = subprocess.check_output(git + ["rev-parse", "HEAD"], text=True).strip()
    subprocess.run(git + ["merge-base", "--is-ancestor", source["minimumCommit"], commit], check=True)
    subprocess.run(git + ["diff", "--quiet", "--ignore-submodules=dirty", "HEAD"], check=True)
    modules = subprocess.check_output(git + ["submodule", "status", "--recursive"], text=True).splitlines()
    require(modules and all(line.startswith(" ") for line in modules), "Unexpected SideStore submodule revision")
    subprocess.run(git + ["-C", "Dependencies/SideSign", "apply", "--reverse", "--check",
                          str(checkout / "patches/SideSign.patch")], check=True)
    directory.mkdir(exist_ok=True, parents=True)
    ipa = directory / "SideStore.ipa"
    shutil.copyfile(checkout / ipa.name, ipa)
    app = checkout / "SideStore.xcarchive/Products/Applications/SideStore.app"
    with zipfile.ZipFile(ipa) as archive:
        validate_zip(archive)
        info = app_info(archive, "Payload/SideStore.app/", SIDE_ID)
        version = info["CFBundleShortVersionString"]
        revision = version.rpartition("+")[2]
        require(len(revision) >= 7 and commit.startswith(revision), "Local archive and revision differ")
        require(str(info["DTXcode"]).startswith("27"), "SideStore must use Xcode 27")
        for name in ("Info.plist", info["CFBundleExecutable"]):
            require(archive.read("Payload/SideStore.app/" + name) == (app / name).read_bytes(),
                    "Local SideStore IPA does not match the archive")
    receipt = dict(version=version, build=info["CFBundleVersion"], commit=commit,
                   run="local", sha256=checksum(ipa))
    (directory / "sidestore.json").write_text(json.dumps(receipt, indent=2) + "\n")
    print(f"{receipt['sha256']}  SideStore.ipa (local Xcode {info['DTXcode']} build)")
    return receipt


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("directory", type=Path)
    parser.add_argument("--local-sidestore", type=Path)
    args = parser.parse_args()
    settings = json.loads((ROOT / "config/release-metadata.json").read_text())
    if args.local_sidestore:
        local_sidestore(args.directory, args.local_sidestore, settings["sideStore"])
    else:
        sidestore(args.directory, settings["sideStore"])
