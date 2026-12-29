# Verification

Run the following checks from the repository root with Python 3, Node, Ajv 8 and Bash. The source tests have no network calls. CI also verifies the real packages before publication.

    python3 -B scripts/test-release.py
    bash -n .github/build_github.sh
    node scripts/validate-uads.cjs

The eight tests exercise rejection of local IPA inputs on Actions, history isolation, the explicit stable switch, split sources, duplicate promotion, settings injection, container and version mismatches, both archive shapes, wrong bundle or simulator packages and missing asset digests. The ZIP unit tests use synthetic Mach-O headers. The real gate parses actual IPAs, compares entitlements with run 51063273363 and verifies the SideStore release receipt. Neither test performs an iPhone installation.

On an iPhone 17 with iOS 27.4, back up guest data and update the signed 3.8.16 app in place. Verify the app group, library order and folders, a guest's stored data, the widget and the combined version overlay. Verify source refresh, sign-in, 2FA and app refresh. Keep automatic rotation disabled when isolating a specific server. Stop on account errors. A working alternate provider cannot verify X-Center's PTM/TK path.

No new application screen was introduced. The existing library screenshot is retained for the unchanged library. Physical screenshots, the Settings switch, VoiceOver, performance, account access and signing continuity require device validation.

Recovery checks run with python3 -B scripts/test-recovery.py. The six offline tests distinguish failed allocation from executed jobs and other cancellations, reject wrong or substituted drafts, enforce source ancestry, detect application or validator drift, check endpoint-specific GitHub media types and reject changed delivery inputs after verification. Owner validation and release use the same package gates, SHA-256 pins, nightly SideStore input and update scripts. Always verify the external Xcode 27 build separately and run the dispatch in validation mode before publication. Successful validation on a Mac with an Intel CPU verifies the arm64 archive contents, not runtime behavior or iPhone account authentication.
