# Maintaining Heme

## Before merge

Review changes to build scripts, hooks and dependencies before local execution. Check the PR’s **Archive regression** job on the latest commit. Require this status in the main branch rules when repository settings allow it. Investigate unexpected skips. Keep the Actions token read-only and credentials away from PR code.

## Agent-assisted regression review

From a trusted checkout with Codex CLI signed in, fetch the base branch and run

```sh
git fetch origin main
sh scripts/agent-regression.sh origin/main
```

The command runs deterministic tests, retains a local log and asks a read-only agent to compare the diff with the evidence. Use a clean branch and synthetic data. The agent verdict is advisory. A failed test remains a failed command. Record the base and head SHAs, findings, skipped cases and reproduction steps in the PR. A human maintainer resolves findings and approves the merge.

For a suspected regression, reproduce on base and head with identical inputs. Add the smallest failing fixture generator, confirm the fix and rerun adjacent formats. Check decoded bytes, path set, checksums and cleanup after errors. Never replace a failing baseline just to pass.

## Release checks

- With the separately installed RAR fixture generator, run python3 tests/test_rar.py and python3 tests/test_password.py.
- For engine changes, repeat [benchmarks](BENCHMARKS.md) and 7Z checks serially. Report archive size, peak RSS, hardware, versions and integrity failures.
- Test VoiceOver, keyboard navigation, Reduce Transparency, Keychain consent and Touch ID cancellation on a Mac. Review third-party notices before distributing builds.
