# Distribution

The pre-existing main push and manual workflow use .github/workflows/build.yml. Pull requests cannot publish. Only an explicit false release__nightly dispatch requests stable. This change keeps the original branches and permissions for the established releases.

1. Build SideStore27 on develop. Its workflow applies the reviewed SideSign patch to the pinned source. The LiveContainer job checks the SideStore nightly tag, commit ancestry from config/release-metadata.json, successful run, asset date, digest, IPA identifier, Xcode generation and version. The packaging tool dylibify is verified by a pinned SHA-256.
2. Archive LiveContainer from its own source. .github/build_github.sh makes the standalone IPA before adding SideStoreSupport and converting the verified SideStore executable to a framework. .github/configure_combined.py changes only the archived host. Preserve .github/sidelc/LCAppInfo.plist and the widget's existing app group.
3. .github/ipa.py checks both ZIPs, Mach-O types, platform, executable IDs, version and embedded SideStore pair. config/ipa-identity.json records the 3.8.16 entitlement digests after parsing ldid output and serializing sorted XML with plistlib. An identity change requires review.
4. .github/update_json.py stages feeds and a receipt in tmp. Only verified release assets supply the other channel. A clean .github/apps.json contains no history. The updater never imports previously published 1.0 JSON. The digest checks bracket publication of the sources. The CI distribution artifact retains the receipt, notes and generated files.
5. The general feed apps.json contains one combined app with stable and nightly tracks. Its versions array is the stable fallback. apps_standalone.json uses the same real bundle ID in a separate source. SideStore model 17_7 keys AppVersion by source, bundle ID, version and build, excluding track. Standalone tracks in the same source would collide. The built-in URL apps_ss_lc.json explicitly serves the combined nightly in versions so the installed copy can find it with or without the beta switch. A version bump above 3.8.16 is required by InstalledApp.hasUpdate.
6. If only a metadata upload fails, preserve the packages. Retrieve that run's distribution artifact, compare each receipt digest with the live release, and restore only the matching JSON files to release 1.0. Recheck all three sources. Never point a source at a mutable filename that no longer has the recorded digest. Use the saved IPA pair and matching sources for deliberate rollback.

These remain unsigned for distribution to a personal signing tool. Existing stable binaries stay separate. No signing team, bundle ID or app group migration is part of this release.

## Local Xcode 27 verification

Use clean, separate clones for both forks and initialize their pinned submodules. Keep the clones, HOME, CFFIXED_USER_HOME, TMPDIR, package cache, DerivedData, module caches and archives on the selected build volume. Set DEVELOPER_DIR to the local Xcode 27 developer directory. Use the same device Release settings as the workflows. For SideStore, run bash scripts/prepare-sidesign.sh before archiving and pass MARKETING_VERSION on the xcodebuild command line using the nightly version with its commit suffix. Run make fakesign and make ipa from that checkout. Do not edit Build.xcconfig locally.

In a fresh LiveContainer build directory, copy the host archive to package.xcarchive. The assembly script consumes the copy. Use the following from the LiveContainer checkout.

    scheme=LiveContainer archive_path=package bash .github/build_github.sh --local-sidestore "$SIDE_CHECKOUT"

The local path checks the pinned revision or its ancestry, tracked changes, submodules, applied patch, device binary, version, Xcode generation and archive contents. It records a local receipt in tmp/sidestore.json. Pass it as expected_side to ipa.inspect with the host HEAD before distributing a test copy. GitHub Actions rejects this input and obtains the verified nightly independently. Keep local and published IPAs separately named. A local build is not a GitHub release.
