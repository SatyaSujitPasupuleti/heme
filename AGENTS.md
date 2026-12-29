# Working on Heme

## Privacy and publication

- Treat all commits, workflow logs and artifacts as public. Confirm the owner, remote URL and expected visibility before pushing. Stop on any mismatch. Only change visibility with explicit owner approval. Use a topic branch and pull request for changes to protected main.
- Use the contributor’s GitHub no-reply email for both author and committer. Inspect the final commit metadata. Keep machine names, home paths and personal contact information out of messages and files.
- Stage individual paths. Include only source, necessary dependencies and licenses, tests, build configuration and maintained documentation. Keep raw measurements, generated reports, fixtures, archives, logs, screenshots, app bundles, local tools and caches out of Git.
- Review the staged diff and file list. Run `python3 scripts/check-staged.py --all` and scan a clean export of the index with Gitleaks using redaction. Review findings without printing secrets. Automated checks supplement manual review.
- Use synthetic inputs and disposable passwords. Never paste raw user data or private logs into issues, PRs or agent prompts.
- Never rewrite history without explicit authorization. For an authorized replacement, verify the old remote SHA, use an explicit force-with-lease and verify the remote history and visibility afterward.

## Implementation

- Read [design](docs/DESIGN.md) and [maintenance](docs/MAINTAINERS.md). Follow [Blood package instructions](engine/AGENTS.md) when editing the engine.
- Target **100% Blood** for all first-party code, including the UI, archive engine, platform adapters, tests, benchmarks and tooling. Migrate existing non-Blood code as it is replaced. Do not add new language dependencies without explicit owner approval.
- Target **macOS, Linux and Windows** for every feature. Keep operating-system calls isolated and provide equivalent behavior on all three. Document missing implementations and test each target before claiming support.
- Format first-party code with clang-format, rustfmt and Ruff as applicable. Preserve vendored sources and notices.

## Verification

Add a regression test for behavior changes. Run `sh scripts/regression.sh` and report skipped coverage.
Keep investigation logs local. Do not recursively invoke the agent review script or approve your own changes.
