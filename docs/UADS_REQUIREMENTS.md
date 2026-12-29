# Quality and evidence

This fork uses the supplied sections 0–52 as its baseline. uads.json and config/uads-requirements.json register checks for the reviewed source, packaging and distribution boundary. scripts/validate-uads.cjs checks the manifest, registry, declared evidence, budgets and exceptions. The workflow runs offline release regressions. Real package checks run in the established Xcode workflow.

A valid manifest proves structural consistency only. Pending entries include native testing, account sign-in, guest retention, unmeasured performance and work outside this review. No exception or full compliance claim is implied. docs/ACTIVE_TASKS.md tracks outstanding device checks.
