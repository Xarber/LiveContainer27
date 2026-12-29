"""Integrity checks shared by packaging, release publication and AltSource generation."""
import hashlib
import json
import plistlib
import re
import struct
import subprocess
import tempfile
import zipfile
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[1]
IDENTITY = json.loads((ROOT / "config/ipa-identity.json").read_text())
HOST = "Payload/LiveContainer.app/"
SIDE = HOST + "Frameworks/SideStoreApp.framework/"
WIDGET = HOST + "PlugIns/LiveWidgetExtension.appex/"
BUNDLE = "com.kdt.livecontainer"
SIDE_ID = "com.SideStore.SideStore"
COMBINED = "LiveContainer+SideStore.ipa"
STANDALONE = "LiveContainer.ipa"
PACKAGES = (COMBINED, STANDALONE)


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def checksum(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def validate_zip(archive):
    names = archive.namelist()
    require(len(names) == len(set(names)), "Duplicate archive paths")
    require(all(not name.startswith("/") and ".." not in PurePosixPath(name).parts for name in names),
            "Unsafe archive path")
    require(archive.testzip() is None, "Damaged IPA")


def app_info(archive, folder, expected, binary_type=2):
    info = plistlib.loads(archive.read(folder + "Info.plist"))
    require(info["CFBundleIdentifier"] == expected, f"Unexpected bundle ID in {folder}")
    require(info.get("DTPlatformName") == "iphoneos", f"Not a device build in {folder}")
    with archive.open(folder + info["CFBundleExecutable"]) as stream:
        magic, cpu, _, kind = struct.unpack("<4I", stream.read(16))
    require((magic, cpu, kind) == (0xfeedfacf, 0x0100000c, binary_type), f"Invalid arm64 binary in {folder}")
    return info


def validate_entitlements(archive, folder, info):
    with tempfile.TemporaryDirectory() as directory:
        binary = Path(directory, "binary")
        binary.write_bytes(archive.read(folder + info["CFBundleExecutable"]))
        data = subprocess.check_output(["ldid", "-e", str(binary)])
    entitlements = plistlib.loads(data) if data else {}
    digest = hashlib.sha256(plistlib.dumps(entitlements, sort_keys=True)).hexdigest()
    bundle = info["CFBundleIdentifier"]
    require(digest == IDENTITY["entitlementsSHA256"][bundle], f"Entitlements changed for {bundle}")


def semver(version):
    require(re.fullmatch(r"\d+\.\d+\.\d+", version), "Expected a three-component LiveContainer version")
    return tuple(map(int, version.split(".")))


def validate_upgrade(info, side, widget, container, expected_side):
    require(semver(info["CFBundleShortVersionString"]) > semver(IDENTITY["version"]),
            "Version would not update the baseline installation")
    require(info["ALTAppGroups"] == IDENTITY["appGroups"], "App groups changed")
    require(container["LCDataUUID"] == IDENTITY["container"] and
            any(item["folderName"] == IDENTITY["container"] for item in container["LCContainers"]),
            "SideStore data container changed")
    require(side["CFBundleShortVersionString"] == widget["CFBundleShortVersionString"] == expected_side["version"],
            "SideStore application and widget must match the verified nightly")
    require(side["CFBundleVersion"] == expected_side["build"], "SideStore build differs from the verified IPA")
    revision = side["CFBundleShortVersionString"].rpartition("+")[2]
    require(len(revision) >= 7 and expected_side["commit"].startswith(revision),
            "SideStore version does not identify the expected revision")


def inspect(path, *, commit=None, expected_side=None):
    """Read both version and build from the IPA, never from mutable metadata."""
    path = Path(path)
    require(path.name in PACKAGES, "Unexpected package filename")
    combined = path.name == COMBINED
    with zipfile.ZipFile(path) as archive:
        validate_zip(archive)
        info = app_info(archive, HOST, BUNDLE)
        match = re.search(r"/([0-9a-f]{7,40})\)", info.get("LCVersionInfo", ""))
        require(match, "Missing LiveContainer commit in package")
        version = info["CFBundleShortVersionString"]
        semver(version)
        require(info["CFBundleVersion"] == version, "Inconsistent LiveContainer version and build")
        if commit:
            require(commit.startswith(match[1]), "LiveContainer archive is from another commit")
        entry = dict(version=version, buildVersion=info["CFBundleVersion"], commit=commit or match[1],
                     minOSVersion=info["MinimumOSVersion"], size=path.stat().st_size, sha256=checksum(path))
        targets = {HOST: info}
        if combined:
            side = app_info(archive, SIDE, SIDE_ID, 6)
            widget = app_info(archive, WIDGET, BUNDLE + ".LiveWidget")
            targets.update({SIDE: side, WIDGET: widget})
            entry.update(sideStoreVersion=side["CFBundleShortVersionString"], sideStoreBuild=side["CFBundleVersion"])
            if expected_side:
                container = plistlib.loads(archive.read(SIDE + "LCAppInfo.plist"))
                validate_upgrade(info, side, widget, container, expected_side)
                root = plistlib.loads(archive.read(HOST + "Settings.bundle/Root.plist"))
                require(any(row.get("Key") == "LCOpenSideStore" and row.get("Type") == "PSToggleSwitchSpecifier"
                            for row in root["PreferenceSpecifiers"]), "Open SideStore setting missing")
                require(HOST + "Frameworks/SideStoreSupport.framework/SideStoreSupport" in archive.namelist(),
                        "SideStore bridge missing")
                require("sidestore" in {scheme for row in info["CFBundleURLTypes"] for scheme in row["CFBundleURLSchemes"]},
                        "SideStore URL scheme missing")
                entry.update(sideStoreCommit=expected_side["commit"], sideStoreSHA256=expected_side["sha256"],
                             sideStoreRun=expected_side["run"])
        else:
            require(not any(name.startswith((SIDE, WIDGET, HOST + "Frameworks/SideStoreSupport.framework/"))
                            for name in archive.namelist()), "SideStore found in standalone build")
        if commit:
            for extension in ("ShareExtension", "LaunchAppExtension", "LiveProcess"):
                folder = HOST + "PlugIns/" + extension + ".appex/"
                targets[folder] = app_info(archive, folder, BUNDLE + "." + extension)
            for folder, target in targets.items():
                validate_entitlements(archive, folder, target)
        return entry
