"""Offline regression checks for the combined archive and in-place update feeds."""
import copy
import json
from pathlib import Path
import plistlib
import sys
import tempfile
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / ".github"))
from configure_combined import configure
from gh_release import asset_for, local_sidestore
from unittest.mock import patch
from ipa import (BUNDLE, COMBINED, IDENTITY, PACKAGES, STANDALONE, SIDE_ID,
                 HOST, SIDE, WIDGET, inspect, semver, validate_upgrade)
from update_json import FILES, generate, nightly, source_template, version_entry

SOURCE = "Xarber/LiveContainer27"
SERVER = dict(version="0.7.0-20260101.1+12345678", build="0700", commit="12345678" + "0" * 32)
VERSION = plistlib.loads((ROOT / "LiveContainer/Info.plist").read_bytes())["CFBundleShortVersionString"]


def fixture_info(identifier, version, executable):
    return dict(CFBundleIdentifier=identifier, CFBundleExecutable=executable, DTPlatformName="iphoneos",
                CFBundleVersion=version, CFBundleShortVersionString=version, MinimumOSVersion="15.0",
                LCVersionInfo="Release (test/1234567)")


def entry_pair(tag, version):
    pair = {}
    for name in PACKAGES:
        info = dict(version=version, buildVersion=version, size=48, sha256="d" * 64)
        if name == COMBINED:
            info["sideStoreVersion"] = SERVER["version"]
        pair[name] = version_entry(info, SOURCE, tag, name, "2026-01-01T00:00:00Z", "Fixture")
    return pair


class DistributionChecks(unittest.TestCase):
    def test_explicit_false_only(self):
        for value in (None, "", "0", "True", "true"):
            self.assertTrue(nightly(value))
        for value in ("FALSE", "false", False):
            self.assertFalse(nightly(value))

    def test_clean_template_and_release_selection(self):
        template = source_template()
        stable = entry_pair("3.8.10", "3.8.10")
        daily = entry_pair("nightly", VERSION)
        result = generate(template, stable, daily)
        self.assertEqual(set(result), set(FILES))
        self.assertEqual(template, source_template())
        for name, source in result.items():
            self.assertEqual(source["news"], [])
            self.assertEqual(len(source["apps"]), 1)
            app = source["apps"][0]
            self.assertEqual(app["bundleIdentifier"], BUNDLE)
            self.assertEqual(len(app["versions"]), 1)
            variant = STANDALONE if name == "apps_standalone.json" else COMBINED
            if name == "apps_ss_lc.json":
                self.assertNotIn("releaseChannels", app)
                self.assertEqual(app["versions"], [daily[COMBINED]])
                self.assertIn("nightly/LiveContainer%2BSideStore.ipa", app["downloadURL"])
                self.assertIn(SERVER["version"], app["versionDescription"])
                self.assertGreater(semver(app["version"]), semver(IDENTITY["version"]))
                hook = (ROOT / "SideStoreSupport/SideStoreHooks.m").read_text()
                self.assertIn("/1.0/apps_ss_lc.json", hook)
            else:
                self.assertEqual(app["versions"], [stable[variant]])
                self.assertEqual(app["releaseChannels"], [
                    dict(track="stable", releases=[stable[variant]]),
                    dict(track="nightly", releases=[daily[variant]])])
            self.assertNotIn("](", json.dumps(source))

    def test_promotion_has_no_duplicates(self):
        daily = entry_pair("nightly", VERSION)
        promoted = generate(source_template(), entry_pair(VERSION, VERSION), daily)
        self.assertEqual(len(promoted["apps.json"]["apps"][0]["releaseChannels"]), 1)

    def test_configure_archive_twice(self):
        with tempfile.TemporaryDirectory() as tmp:
            host = Path(tmp)
            (host / "Settings.bundle").mkdir()
            (host / "Info.plist").write_bytes((ROOT / "LiveContainer/Info.plist").read_bytes())
            root = host / "Settings.bundle/Root.plist"
            root.write_bytes((ROOT / "Resources/Settings.bundle/Root.plist").read_bytes())
            configure(host)
            configure(host)
            settings = plistlib.loads(root.read_bytes())["PreferenceSpecifiers"]
            self.assertEqual([x.get("Type") for x in settings if x.get("Key") == "LCOpenSideStore"], ["PSToggleSwitchSpecifier"])
            info = plistlib.loads((host / "Info.plist").read_bytes())
            self.assertEqual(info["ALTAppGroups"], IDENTITY["appGroups"])
            self.assertEqual(len(info["CFBundleURLTypes"]), 3)

    def test_in_place_guards(self):
        host = dict(CFBundleShortVersionString=VERSION, ALTAppGroups=IDENTITY["appGroups"])
        side = dict(CFBundleShortVersionString=SERVER["version"], CFBundleVersion=SERVER["build"])
        container = plistlib.loads((ROOT / ".github/sidelc/LCAppInfo.plist").read_bytes())
        values = [host, side, side.copy(), container, SERVER]
        validate_upgrade(*values)
        for i, key, wrong in ((0, "ALTAppGroups", []), (0, "CFBundleShortVersionString", "3.8.16"),
                              (1, "CFBundleVersion", "999"), (2, "CFBundleShortVersionString", "0.1.0"),
                              (3, "LCDataUUID", "different"), (4, "commit", "wrong")):
            changed = copy.deepcopy(values)
            changed[i][key] = wrong
            with self.assertRaises(ValueError):
                validate_upgrade(*changed)

    def test_zip_variant_and_device_architecture(self):
        def write_bundle(archive, folder, identity, version, kind, platform="iphoneos"):
            info = fixture_info(identity, version, "binary")
            info["DTPlatformName"] = platform
            archive.writestr(folder + "Info.plist", plistlib.dumps(info))
            archive.writestr(folder + "binary", bytes.fromhex("cffaedfe0c00000100000000") + kind.to_bytes(4, "little"))
        with tempfile.TemporaryDirectory() as tmp:
            for name in PACKAGES:
                path = Path(tmp, name)
                with zipfile.ZipFile(path, "w") as archive:
                    write_bundle(archive, HOST, BUNDLE, VERSION, 2)
                    if name == COMBINED:
                        write_bundle(archive, SIDE, SIDE_ID, SERVER["version"], 6)
                        write_bundle(archive, WIDGET, BUNDLE + ".LiveWidget", SERVER["version"], 2)
                self.assertEqual(inspect(path).get("sideStoreVersion"), SERVER["version"] if name == COMBINED else None)
            for identity, platform in ((BUNDLE, "iphonesimulator"), ("other", "iphoneos")):
                with zipfile.ZipFile(path, "w") as archive:
                    write_bundle(archive, HOST, identity, VERSION, 2, platform)
                with self.assertRaises(ValueError):
                    inspect(path)

    def test_local_source_disallowed_in_actions(self):
        with patch.dict("os.environ", {"GITHUB_ACTIONS": "true"}):
            with self.assertRaisesRegex(ValueError, "verified nightly"):
                local_sidestore(None, None, {})

    def test_release_asset_guard(self):
        valid = dict(name=COMBINED, digest="sha256:" + "f" * 64, state="uploaded")
        self.assertEqual(asset_for(dict(draft=False, assets=[valid]), COMBINED), valid)
        for files in ([], [valid, valid], [dict(valid, digest=None)], [dict(valid, state="starter")]):
            with self.assertRaises(ValueError):
                asset_for(dict(draft=False, assets=files), COMBINED)


if __name__ == "__main__":
    unittest.main()
