# Contributing to Heme

Start a topic branch from the latest `main`. For a security concern, follow [private reporting instructions](SECURITY.md). For other changes, describe the behavior you want and include a minimal example with synthetic data.

## Set up

1. Choose the [portable CLI](README.md#portable-zip-cli) or [macOS desktop build](README.md#desktop-app). The CLI supports macOS, Windows and Linux. The full application suite requires an Apple silicon Mac.
2. Configure Git with your GitHub no-reply address for author and committer. Use `git config --local user.email "YOUR_GITHUB_NOREPLY_ADDRESS"` and verify both identities before committing.
3. Review [.githooks/pre-commit](.githooks/pre-commit), then run `git config --local core.hooksPath .githooks` once per clone. The hook needs a POSIX shell and Python 3 available as `python3`. It checks staged whitespace, sensitive files and the extraction verifier.

## Test the change

Add a regression case that fails on the old behavior. Keep portable logic and unit tests in Blood. Isolate platform-specific calls and retain vendored notices. From the repository root with Blood 0.0.25 on PATH, run

```sh
cd engine
blood check
blood test
blood build engine.main -o heme-zip.exe
cd ..
python3 tests/portable_zip.py engine/heme-zip.exe
```

Windows users can use `python` for Python 3.10 or later. Linux also needs GNU time. Leave Python assertions enabled. Run `python3 tests/test_unzip_checks.py` to test the independent integrity verifier. Its symlink case requires permission to create links.

On macOS run `sh scripts/regression.sh` after the [build prerequisites](README.md#build-and-run). The script runs unit, smoke, ZIP and password checks. Without the [RAR fixture generator](docs/BENCHMARKS.md#workloads), it skips RAR password cases. Run `python3 tests/test_rar.py` separately with the generator installed.

## Submit

Stage individual paths and inspect `git diff --cached`. Run `python3 scripts/check-staged.py --all`. Keep archives, raw logs, personal data and credentials out of Git. The hook cannot detect everything.

Open a pull request with the commands, results and skipped coverage. Include synthetic screenshots for interface changes and [comparable measurements](docs/BENCHMARKS.md) for performance changes. Maintainers review [agent evaluations](tests/AGENT_EVALS.md) separately. First-party contributions use the [MIT license](LICENSE).
