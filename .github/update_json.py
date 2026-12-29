"""Generate sources from verified IPA files. Never read history back from 1.0."""
import argparse
from copy import deepcopy
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import tempfile
from urllib.parse import urlparse

from gh_release import api, asset_for, asset_url, download
from ipa import BUNDLE, COMBINED, PACKAGES, ROOT, STANDALONE, checksum, inspect, require, semver

OUTPUT = Path("tmp/sources")
FILES = ("apps.json", "apps_standalone.json", "apps_ss_lc.json")


def nightly(value=None):
    return str(value).strip().lower() != "false"


def source_template():
    base = json.loads((ROOT / ".github/apps.json").read_text())
    require(len(base["apps"]) == 1 and base["apps"][0]["bundleIdentifier"] == BUNDLE, "Expected one host app")
    app = base["apps"][0]
    require(not base.get("news") and not app.get("versions") and not app.get("version")
            and not any(track.get("releases") for track in app.get("releaseChannels", [])),
            "The source template must be history-free")
    for url in (base["website"], base["iconURL"], base["headerURL"], app["iconURL"], *app["screenshots"]):
        require(urlparse(url).scheme == "https" and urlparse(url).hostname and "](" not in url, "Expected a raw URL")
    return base


def version_entry(info, repository, tag, filename, date, notes):
    entry = dict(info, date=date, downloadURL=asset_url(repository, tag, filename))
    heading = f"LiveContainer {info['version']}"
    if filename == COMBINED:
        heading += f" with SideStore {info['sideStoreVersion']}"
    entry["localizedDescription"] = f"{heading} ({tag}).\n{notes}".strip()
    return entry


def generate(base, stable, daily):
    sources = {}
    for filename, asset in zip(FILES, (COMBINED, STANDALONE, COMBINED)):
        data = deepcopy(base)
        app = data["apps"][0]
        app.pop("releaseChannels", None)
        if filename == "apps_ss_lc.json":
            # The embedded reader defaults to the stable track when beta updates
            # are disabled. This URL is explicitly the combined nightly stream.
            data.update(name="LiveContainer + SideStore Nightly", identifier="com.livecontainer.source.combined.nightly",
                        subtitle="Combined nightly updates from Xarber/LiveContainer27.")
            chosen = daily[asset]
            app["localizedDescription"] = chosen["localizedDescription"]
        else:
            if asset == STANDALONE:
                data.update(name="LiveContainer Standalone", identifier="com.livecontainer.source.standalone",
                            description="Standalone LiveContainer without bundled SideStore.")
                app.update(name="LiveContainer", localizedDescription="Standalone LiveContainer without bundled SideStore.")
            chosen = stable[asset]
            tracks = [("stable", chosen), ("nightly", daily[asset])]
            # Core Data keys AppVersion by source, bundle, version and build.
            # A promotion of the identical build must not duplicate that key.
            if (chosen["version"], chosen["buildVersion"]) == (daily[asset]["version"], daily[asset]["buildVersion"]):
                tracks = tracks[:1]
            app["releaseChannels"] = [{"track": name, "releases": [entry]} for name, entry in tracks]
        app["versions"] = [chosen]
        app.update(version=chosen["version"], versionDate=chosen["date"], versionDescription=chosen["localizedDescription"],
                   downloadURL=chosen["downloadURL"], size=chosen["size"])
        if asset == COMBINED:
            app["sideStoreVersion"] = chosen["sideStoreVersion"]
        sources[filename] = data
    return sources


def published_entries(repository, release):
    tag = release["tag_name"]
    entries = {}
    with tempfile.TemporaryDirectory() as tmp:
        for name in PACKAGES:
            path = Path(tmp, name)
            asset = download(repository, release, path)
            info = inspect(path)
            require(tag == "nightly" or tag == info["version"], "Stable release and IPA versions differ")
            entries[name] = version_entry(info, repository, tag, name, asset["updated_at"], "")
    return entries


def change_notes(version, commit):
    notes = ROOT / "docs" / "releases" / f"{version}.md"
    if notes.exists():
        return notes.read_text().strip()
    return f"Source build of LiveContainer {version} from revision {commit[:8]}."


def prepare(repo, is_nightly, commit):
    require(re.fullmatch(r"[a-f0-9]{40}", commit), "Expected a full source revision")
    current = {}
    side = json.loads(Path("tmp/sidestore.json").read_text())
    require(checksum("tmp/SideStore.ipa") == side["sha256"], "SideStore input changed after verification")
    for name in PACKAGES:
        current[name] = inspect(name, commit=commit, expected_side=side)
    main = current[COMBINED]
    version = main["version"]
    require(version == current[STANDALONE]["version"], "Mismatched variants")
    tag = "nightly" if is_nightly else version
    require(os.getenv("RELEASE_TAG", tag) == tag, "Release tag mismatch")
    now = datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    notes = change_notes(version, commit)
    description = notes.split("\n\n", 1)[-1].split("\n## ", 1)[0].strip()
    entries = {name: version_entry(info, repo, tag, name, now, description if name == COMBINED else
                                  "Standalone build. SideStore authentication changes apply to the combined IPA only.")
               for name, info in current.items()}
    if is_nightly:
        releases = api(repo, "releases?per_page=100")
        valid = [r for r in releases if not r["prerelease"] and not r["draft"]
                 and re.fullmatch(r"\d+\.\d+\.\d+", r["tag_name"])]
        require(valid, "No published stable app release. The 1.0 metadata release is never a fallback.")
        stable = published_entries(repo, max(valid, key=lambda r: semver(r["tag_name"])))
        daily = entries
    else:
        stable = entries
        daily = published_entries(repo, api(repo, "releases/tags/nightly"))
        require(semver(version) >= semver(daily[COMBINED]["version"]), "Stable release would downgrade the nightly")
    sources = generate(source_template(), stable, daily)
    OUTPUT.mkdir(exist_ok=True, parents=True)
    for name, source in sources.items():
        (OUTPUT / name).write_text(json.dumps(source, indent=2, ensure_ascii=False) + "\n")
    receipt = dict(repository=repo, tag=tag, commit=commit, generated=now, packages=current,
                   sideStore=side, workflow=os.getenv("WORKFLOW_URL", ""))
    Path("tmp/receipt.json").write_text(json.dumps(receipt, indent=2) + "\n")
    body = (f"{notes}\n\n## Build details\n\nLiveContainer {version} ({commit})\n\n"
            f"SideStore {side['version']}\n\n{side['run']}\n\n{receipt['workflow']}\n\n"
            "## SHA-256\n\n" + "".join(f"- {name}  {item['sha256']}\n" for name, item in current.items()))
    Path("tmp/release.md").write_text(body)
    print(f"Prepared {tag} version {version} with SideStore {side['version']}")


def verify(repo, metadata):
    receipt = json.loads(Path("tmp/receipt.json").read_text())
    require(receipt["repository"] == repo, "Repository changed")
    release = api(repo, "releases/tags/" + ("1.0" if metadata else receipt["tag"]))
    for name in FILES if metadata else PACKAGES:
        asset = asset_for(release, name)
        file = OUTPUT / name if metadata else Path(name)
        digest = checksum(file)
        if not metadata:
            require(digest == receipt["packages"][name]["sha256"], "Package changed after validation")
        require(asset["digest"] == "sha256:" + digest and asset["size"] == file.stat().st_size,
                f"Published file differs from reviewed file: {name}")
        print(f"Verified published {name} SHA-256 {digest}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--repository", required=True)
    parser.add_argument("--verify", choices=["packages", "sources"])
    args = parser.parse_args()
    if args.verify:
        verify(args.repository, args.verify == "sources")
    else:
        prepare(args.repository, nightly(os.getenv("IS_NIGHTLY")), os.environ["COMMIT_SHA"])
