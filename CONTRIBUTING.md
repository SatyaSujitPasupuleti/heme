# Contributing to Heme

Use your GitHub no-reply address for Git author and committer metadata. Set it with `git config --local user.email "YOUR_GITHUB_NOREPLY_ADDRESS"`.

1. Follow the [build guide](README.md). Create a topic branch from main.
2. Review .githooks/pre-commit and run `git config --local core.hooksPath .githooks` once per clone. The hook checks staged whitespace, negative integrity controls, generated files and common secret patterns before Git creates the commit.
3. Keep changes focused. Add a failing test for the original bug and verify it passes after the fix. Keep the Rust lockfile in sync and document vendored changes.
4. Run `sh scripts/regression.sh` before opening a PR. It builds Blood and the app, checks ZIP integrity and exercises protected archives. RAR password cases require the separate [fixture tool](docs/BENCHMARKS.md). The hosted job skips those cases.
5. Include the test commands, results and skipped coverage in the PR. For UI changes add a screenshot using synthetic filenames. For performance changes report equivalent workloads, memory and integrity.

Review your Git author email and staged diff before committing. The hook cannot detect all sensitive information. Use generated fixtures and disposable passwords. Keep archives, credentials, app bundles and toolchain caches out of Git. Report sensitive issues privately to the repository owner.
