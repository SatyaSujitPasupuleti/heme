# Maintaining Heme

## Before merge

Review changes to build scripts, hooks and dependencies before local execution. Check **Archive regression**, **Blood engine (ubuntu-24.04)** and **Blood engine (windows-2025)** on the latest commit. Keep pull requests and all three checks mandatory on the default branch, including for administrators. Require an up-to-date head and block force pushes and deletion. Investigate unexpected skips. Keep the Actions token read-only and credentials away from PR code.

## macOS runner availability

Archive regression uses the Apple silicon `macos-26` image. If GitHub cancels a job before assigning a runner, set the repository Actions variable `HEME_MACOS_RUNNER` to `macos-15` and rerun the job. Delete the variable once capacity recovers. Both images run the same required tests. If a build or test started, inspect the failure before switching images.

## Agent-assisted regression review

A human maintainer runs this on an Apple silicon Mac with the [build prerequisites](../README.md#build-and-run) and Codex CLI signed in. Use a trusted topic branch with the changes committed. Review the script and test commands first. Only the review agent runs read-only. Never invoke this script from inside an agent review. Fetch the base branch and run

```sh
git fetch origin main
sh scripts/agent-regression.sh origin/main
```

The command runs deterministic tests, retains a local log and asks a read-only agent to compare the diff with the evidence. Use a clean branch and synthetic data. The agent verdict is advisory. A zero exit status alone does not mean the reviewer issued PASS. Use the [six blind reviewer cases](../tests/AGENT_EVALS.md) to evaluate reviewer changes. A failed test remains a failed command. Record the base and head SHAs, findings, skipped cases and reproduction steps in the PR. A human maintainer resolves findings and approves the merge.

For a suspected regression, reproduce on base and head with identical inputs. Add the smallest failing fixture generator, confirm the fix and rerun adjacent formats. Check decoded bytes, path set, checksums and cleanup after errors. Never replace a failing baseline just to pass.

## Publication and privacy checks

- Obtain the owner’s approval for the visibility change and confirm the [MIT license](../LICENSE) applies only to first-party work. Verify third-party notices, including the [Blood installer license](../vendor/blood/LICENSE).
- Review every reachable branch, tag, previous Actions log, artifact and release for sensitive material. Run the staged-file check and Gitleaks on both history and a clean export. Review findings without sharing raw logs.
- Verify protection on the default branch and keep GitHub private vulnerability reporting enabled. Check [SECURITY.md](../SECURITY.md) when the reporting process changes.
- Verify the README from a clean checkout. Review [portable benchmark results](BENCHMARKS.md#portable-zip-results) separately from desktop measurements. Check every portable peak against 10 MiB even when the workflow passes.

## Release checks

- With the separately installed RAR fixture generator, run python3 tests/test_rar.py and python3 tests/test_password.py.
- For engine changes, repeat [benchmarks](BENCHMARKS.md) and 7Z checks serially. Report archive size, peak RSS, hardware, versions and integrity failures.
- Test VoiceOver, keyboard navigation, Reduce Transparency, Keychain consent and Touch ID cancellation on a Mac. Review third-party notices before distributing builds.
