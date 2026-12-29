# LiveContainer27 release queue

| Order | Priority | Request | State and evidence | Next verification |
|---|---|---|---|---|
| LC-01 | High | Preserve app library, account data and signing identity during update | In Progress. Baseline 4adfe19 and SideStore27 268cba14 in run 51063273363. | Compare IPA identities, app groups and entitlements. In-place device verification requires the original signing team. |
| LC-02 | High | Publish a source-built combined nightly and repair updater discovery | In Progress. Depends on SideStore27 SS-07. The existing embedded URL points at a missing 1.0 asset. | Validate both sources, versions and packages against the nightly run. |
| LC-03 | High | Build both forks locally on external storage and deliver the combined IPA to iCloud Downloads/IPAs | In Progress. Xcode 27.1 and package checkout on the external volume. | Verify the locally built package, compare the copied digest and preserve earlier downloads. |
