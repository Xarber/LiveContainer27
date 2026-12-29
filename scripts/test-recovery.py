"""Offline recovery gate regressions. Use no Apple account or GitHub credentials."""
import json
import sys
import tempfile
import zipfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / ".github"))
import recover_nightly as recovery

SHA = "a" * 40
PINS = {name: str(i) * 64 for i, name in enumerate(recovery.PACKAGES)}
ASSETS = [dict(name=name, state="uploaded", size=1024, digest="sha256:" + pin) for name, pin in PINS.items()]


class RecoveryTests(unittest.TestCase):
    def test_only_allocation_errors(self):
        def probe(job, message):
            with patch.object(recovery, "api", side_effect=[
                dict(head_sha=SHA, head_branch="main", path=".github/workflows/build.yml",
                     event="push", status="completed", conclusion="failure"),
                dict(total_count=1, jobs=[job]), [dict(message=message)]
            ]):
                recovery.require_allocator_failure("test/repo", 123, SHA)
        base = dict(id=45, runner_id=0, conclusion="cancelled", steps=[], labels=["xcode-27"])
        probe(base, recovery.ALLOCATION)
        for modification in (dict(runner_id=123), dict(steps=["Archive"]), dict(conclusion="failure"), dict(labels=["ubuntu-latest"])):
            with self.assertRaises(ValueError):
                probe(dict(base, **modification), recovery.ALLOCATION)
        with self.assertRaises(ValueError):
            probe(base, "Cancelled by user")

    def test_only_owner_pinned_pair(self):
        ok = dict(tag_name="recovery-" + SHA, draft=True, prerelease=True, target_commitish=SHA, assets=ASSETS)
        recovery.verify_draft(ok, SHA, PINS)
        for change in (dict(draft=False), dict(prerelease=False), dict(target_commitish="b" * 40),
                       dict(assets=ASSETS[:1]), dict(assets=[ASSETS[0]] * 2),
                       dict(assets=[ASSETS[0], dict(ASSETS[1], digest="sha256:" + "d" * 64)])):
            with self.assertRaises(ValueError):
                recovery.verify_draft(dict(ok, **change), SHA, PINS)

    def test_no_application_or_validator_drift(self):
        with patch.object(recovery.subprocess, "run") as git, \
                patch.object(recovery.subprocess, "check_output") as changed:
            changed.return_value = b"docs/TESTING.md\0.github/workflows/build.yml\0"
            recovery.validate_history(SHA, "b" * 40)
            git.assert_called_once_with(["git", "merge-base", "--is-ancestor", SHA, "b" * 40], check=True)
            for path in (b".github/ipa.py", b"LiveContainer/Info.plist", b"config/ipa-identity.json"):
                changed.return_value = path + b"\0"
                with self.assertRaises(ValueError):
                    recovery.validate_history(SHA, "b" * 40)

    def test_download_accepts_match_the_github_endpoint(self):
        for endpoint, media in (("actions/artifacts/3/zip", "application/vnd.github+json"),
                                ("releases/assets/4", "application/octet-stream")):
            with self.subTest(endpoint=endpoint), patch.object(recovery.subprocess, "run") as curl, \
                    patch.dict("os.environ", {"GITHUB_TOKEN": "fixture-only"}):
                recovery.get_file("owner/name", endpoint, "receipt", 4096)
                args = curl.call_args.args[0]
                self.assertEqual(args[args.index("-H") + 1], "Accept: " + media)
                self.assertEqual(args[-1], "https://api.github.com/repos/owner/name/" + endpoint)
                self.assertNotIn("fixture-only", " ".join(args))
                self.assertTrue(curl.call_args.kwargs["check"])

    def test_dispatch_requires_matching_validation(self):
        with tempfile.TemporaryDirectory() as work, patch.object(recovery, "api") as api, \
                patch.object(recovery, "get_file"), patch.object(recovery, "Path") as path:
            file = Path(work) / "check.zip"
            path.return_value = file
            evidence = dict(source=SHA, controller=SHA, packages=PINS, publish=True)
            with zipfile.ZipFile(file, "w") as archive:
                archive.writestr("recovery.json", json.dumps(dict(evidence, publish=False)))
            run = dict(head_sha=SHA, head_branch="main", event="repository_dispatch",
                       path=".github/workflows/build.yml", conclusion="success")
            item = dict(expired=False, name="distribution-" + SHA, id=1, size_in_bytes=file.stat().st_size,
                        digest="sha256:" + recovery.checksum(file))
            api.side_effect = [run, dict(artifacts=[item])] * 2
            recovery.require_validation("owner/name", 3, evidence)
            with self.assertRaises(ValueError):
                recovery.require_validation("owner/name", 3, dict(evidence, packages={}))
            with self.assertRaises(ValueError):
                recovery.require_validation("owner/name", None, evidence)

    def test_unprivileged_or_nondefault_run(self):
        with patch.dict("os.environ", {"GITHUB_EVENT_PATH": "uads.json", "GITHUB_REPOSITORY": "untrusted/fork"}):
            with self.assertRaises(ValueError):
                recovery.recover()


if __name__ == "__main__":
    unittest.main()
