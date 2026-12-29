# Heme

**Built for Blood**

Heme is an archive manager in development. Choose the build that fits your task.

| Build | Platforms | What you can do |
| --- | --- | --- |
| [Desktop app](#desktop-app) | Apple silicon Macs | Browse, verify, extract selected files and create protected archives |
| [Portable ZIP CLI](#portable-zip-cli) | macOS, Windows and Linux | Pack and unpack flat, unencrypted ZIP and ZIP64 archives using Blood |

Use trusted archives while testing. Both builds limit operations to 500,000 entries and 64 GiB of processed data.

## Portable ZIP CLI

With [Blood 0.0.25](https://github.com/anomalyco/blood/releases/tag/v0.0.25) on your PATH, run these commands from the repository root in a shell or PowerShell. The example packs two existing files and extracts them into a new directory.

```sh
cd engine
blood build engine.main -o heme-zip.exe
./heme-zip.exe pack demo.zip ../README.md ../CONTRIBUTING.md
./heme-zip.exe unpack demo.zip ../restored
```

Choose fresh output names for each run. The CLI uses only Blood and its standard library. It streams Deflate and Store data and extracts up to four independent files at a time. See [supported ZIP layouts and limitations](docs/ZIP.md).

### Measured performance

Across three hosted runs per platform, all 27 multi-gigabyte cases passed integrity checks. The highest CLI peak was **8.28 MiB**. Heme finished first in 27 of 27 creation comparisons and 24 of 27 extraction comparisons. Windows extracted stored data faster in two of three trials. The system tools also produced smaller archives on repetitive data. See [timings, sizes and methodology](docs/BENCHMARKS.md#portable-zip-results).

## Desktop app

| Format | Read and verify | Create | Optional protection |
| --- | --- | --- | --- |
| ZIP | Yes | Yes | AES-256 |
| 7Z | Yes | Yes | AES-256 with hidden names |
| RAR4 and RAR5 | Single volume | No | Unlock existing archives |

Other formats depend on macOS libarchive. Multipart archives, links and permission preservation are outside the current scope.

### Build and run

Install Xcode Command Line Tools, recent stable Rust with Cargo and Python 3.10 or newer. From the checkout root run

```sh
git submodule update --init
sh scripts/install.sh --version 0.0.25 --root "$PWD/.blood"
sh scripts/build.sh
open Heme.app
```

### Using Heme

- **Browse** an archive and filter by path. Select entries to extract them into a new folder. With no selection, Extract includes the entire archive, even when filtered.
- **Verify** without extracting from **••• → Verify Archive**.
- **Create** with **⌘N**. Select files or folders, choose ZIP or 7Z, and save outside the source folders.

### Passwords

Enable **Protect with password** when creating an archive. ZIP keeps names visible. 7Z encrypts names and contents. Opening a protected archive verifies its contents before listing files, which may take time. Heme supports one password per archive.

**Save in Keychain** is optional. Heme identifies an archive by its SHA-256 hash, so identical copies share a saved password. Heme requests device-owner authentication before retrieval, offering Touch ID where available and the macOS login fallback. This check is separate from the Keychain item’s own access controls.

**Forget Saved Password** deletes the saved item. The current session stays unlocked until you choose **••• → Lock Archive**, open another archive or quit.

## Repository map

| Directory | Responsibility |
| --- | --- |
| [engine](engine/main.blood) | Blood ZIP CLI, shared ZIP records, path validation, limits and worker scheduling |
| [macos](macos) | Objective-C AppKit interface, Keychain, archive I/O and native ZIP and RAR paths |
| [protected](protected) | Rust bridge for ZIP encryption and 7Z reading and writing |
| [vendor](vendor) | Third-party codecs and licenses |
| [scripts](scripts) · [tests](tests) | Build, regression checks and integration tests |
| [benchmarks](benchmarks) | Evaluation tools. Generated reports stay local. |
| [docs](docs) | Design, goals and maintainer guides |

## Development

See [Contributing](CONTRIBUTING.md) for cross-platform unit tests, the macOS regression suite and pre-commit checks. Use the [reviewer evaluations](tests/AGENT_EVALS.md) to assess agent feedback. Report security issues [privately](SECURITY.md).

- [Goals](docs/GOALS.md) and [design](docs/DESIGN.md)
- [Maintainer regression guide](docs/MAINTAINERS.md)
- [Benchmark guide](docs/BENCHMARKS.md)
- [Windows and Linux research](docs/WINDOWS-LINUX.md)

## License

Heme’s first-party code and documentation use the [MIT license](LICENSE). Third-party code retains its own terms. See [UnRAR](vendor/unrar/license.txt), [sevenz-rust](vendor/sevenz-rust/LICENSE) and [libdeflate](https://github.com/ebiggers/libdeflate/blob/v1.24/COPYING).

The [Blood installer](scripts/install.sh) is distributed under [Anomaly’s MIT license](vendor/blood/LICENSE). The build bundles notices for libdeflate, UnRAR and sevenz-rust. Review their licenses before distribution. Early benchmarks refer to Heme by its former name Foldglass.
