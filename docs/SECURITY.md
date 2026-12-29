# Release and account boundaries

The LiveContainer job accepts SideStore only from the fork's verified nightly. Public downloads follow HTTPS and must match the GitHub asset digest. GitHub API credentials stay in the job and are never forwarded to release asset hosts. Do not include an authenticated IPA, pairing records, Apple identifiers, passwords, signing keys or real ADI data in fixtures or reports.

SideStore27 handles Apple Account sign-in. See its [authentication notes](https://github.com/Xarber/SideStore27/blob/develop/docs/AUTHENTICATION.md) for credential isolation and recovery limits. Remote V3 providers process sensitive provisioning material. Choose a trusted server and turn off automatic rotation for strict pinning. A successful health probe does not establish that Apple accepts provisioning.

Keep the user's signed app identifier, signing team and app groups unchanged during an in-place installation. The IPA's ad hoc entitlements are compared before distribution. The external signing tool and device determine the final entitlements and sandbox access.
