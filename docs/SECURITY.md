# Release and account boundaries

The LiveContainer job accepts SideStore only from the fork's verified nightly. Public downloads follow HTTPS and must match the GitHub asset digest. GitHub API credentials stay in the job and are never forwarded to release asset hosts. Do not include an authenticated IPA, pairing records, Apple identifiers, passwords, signing keys or real ADI data in fixtures or reports.

SideStore27 handles Apple Account sign-in. See its [authentication notes](https://github.com/Xarber/SideStore27/blob/develop/docs/AUTHENTICATION.md) for credential isolation and recovery limits. Remote V3 providers process sensitive provisioning material. Choose a trusted server and turn off automatic rotation for strict pinning. A successful health probe does not establish that Apple accepts provisioning.

Keep the user's signed app identifier, signing team and app groups unchanged during an in-place installation. The IPA's ad hoc entitlements are compared before distribution. The external signing tool and device determine the final entitlements and sandbox access.

## External build verification trust boundary

The repository_dispatch recovery entry point accepts only the repository owner's event on main. It consumes hashes and IDs from JSON, never through shell interpolation. A changed commit, different IPA digest, ambiguous filename, changed SideStore nightly or a non-allocation failure stops recovery. A privileged owner or a compromised build Mac could still submit malicious binaries with matching digests. Use a clean checkout, review the external archive and package logs, and compare the unpublished draft against the locally verified pair. Uploaded IPAs are parsed as data and are never launched in CI. The GitHub token is passed to the GitHub API using curl's standard input. Credentials are excluded from receipts. Keep recovery drafts private until reviewed and remove the temporary staging draft after verification.
