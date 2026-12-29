# LiveContainer27

This iOS and iPadOS fork has standalone and bundled SideStore builds. The project is LiveContainer.xcodeproj. Check out recursive submodules and use the LiveContainer scheme. CI builds for arm64 iPhoneOS with Xcode 27. The existing main branch produces nightlies unless a manual run explicitly selects stable.

The review started at 4adfe19. LiveContainer contains the host entry point and Info.plist. LiveContainerSwiftUI presents the [app library](features/app-library.md), settings, installations and guest containers. LiveProcess, ShareExtension and LaunchAppExtension provide separate extension targets. TweakLoader, litehook and Dependencies support guest loading. SideStoreSupport/SideStoreHooks.m links the host identity, app group, bundled source and version overlay. Resources includes the localized strings and Settings.bundle. Guest installations and data are managed by the host, separate from the embedded SideStore framework.

This review covers distribution, app identity, update selection and authentication integration. The guest runtime, JIT, isolation, translations and every UI flow have not been independently audited. See [release procedure](RELEASES.md), [testing](TESTING.md), [security](SECURITY.md), [quality checks](UADS_REQUIREMENTS.md), [current tasks](ACTIVE_TASKS.md) and [3.8.17 changes](releases/3.8.17.md).
