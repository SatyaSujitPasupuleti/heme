# Heme

**Built for Blood**

Heme is a native archive manager for Apple silicon Macs with a portable ZIP command written in Blood.

## ZIP benchmarks

The CLI won **27 of 27 packing trials** and **24 of 27 extraction trials** against system tools. All outputs passed integrity checks. Peak memory reached **8.28 MiB** on macOS, **7.90 MiB** on Windows and **5.96 MiB** on Linux.

Each pair shows **Heme / system tool** in median seconds across three runs. Lower is faster. The inputs were one 4,097 MiB repetitive file, 1,025 CSV files totaling 2,050 MiB, and one 2,096 MiB binary file.

| Runner | Input | Pack (s) | Extract (s) | Extraction wins |
| --- | --- | ---: | ---: | ---: |
| macOS | ZIP64 | 2.71 / 16.35 | 3.39 / 13.73 | 3/3 |
| macOS | Many files | 0.38 / 5.11 | 1.58 / 1.25 | 2/3 |
| macOS | Binary | 1.61 / 38.71 | 0.86 / 2.30 | 3/3 |
| Windows | ZIP64 | 2.39 / 23.23 | 20.09 / 26.10 | 3/3 |
| Windows | Many files | 1.09 / 11.52 | 1.84 / 2.66 | 3/3 |
| Windows | Binary | 16.81 / 61.34 | 11.28 / 1.78 | 1/3 |
| Linux | ZIP64 | 0.77 / 15.80 | 23.60 / 24.36 | 3/3 |
| Linux | Many files | 0.47 / 8.07 | 5.67 / 8.94 | 3/3 |
| Linux | Binary | 15.84 / 46.54 | 6.26 / 9.92 | 3/3 |

The system tools produced smaller archives on repetitive inputs. They also had faster median extraction for macOS CSV files and Windows binary data. [See archive sizes, test conditions and reproduction steps](docs/BENCHMARKS.md#portable-zip-results).

## Choose a build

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
