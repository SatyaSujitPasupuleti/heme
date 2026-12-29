# Heme

**Built for Blood**

Heme is a lightweight native archive manager for Apple silicon Macs. Browse and verify archives, extract selected files, or create a password-protected ZIP or 7Z.

| Format | Read and verify | Create | Optional protection |
| --- | --- | --- | --- |
| ZIP | Yes | Yes | AES-256 |
| 7Z | Yes | Yes | AES-256 with hidden names |
| RAR4 and RAR5 | Single volume | No | Unlock existing archives |

Other formats depend on macOS libarchive. This prototype supports up to 500,000 entries and 64 GiB of processed data. Use trusted archives. Multipart archives, links and permission preservation are outside the current scope.

## Portability

The goal is an all-Blood application for macOS, Linux and Windows. Today the desktop build requires macOS. The [portable ZIP preview](docs/ZIP.md) builds directly from Blood on macOS, Linux and Windows. CI checks compression, extraction, data integrity and peak memory on all three systems.

## Repository map

| Directory | Responsibility |
| --- | --- |
| [engine](engine/main.blood) | Blood archive loop, path validation, routing, limits and worker scheduling |
| [macos](macos) | Objective-C AppKit interface, Keychain, archive I/O and native ZIP and RAR paths |
| [protected](protected) | Rust bridge for ZIP encryption and 7Z reading and writing |
| [vendor](vendor) | Third-party codecs and licenses |
| [scripts](scripts) · [tests](tests) | Build, regression checks and integration tests |
| [benchmarks](benchmarks) | Evaluation tools. Generated reports stay local. |
| [docs](docs) | Design, goals and maintainer guides |

## Build and run

Install Xcode Command Line Tools, recent stable Rust with Cargo and Python 3.10 or newer. From the checkout root run

```sh
git submodule update --init
sh scripts/install.sh --version 0.0.25 --root "$PWD/.blood"
sh scripts/build.sh
open Heme.app
```

## Using Heme

- **Browse** an archive and filter by path. Select entries to extract them into a new folder. With no selection, Extract includes the entire archive, even when filtered.
- **Verify** without extracting from **••• → Verify Archive**.
- **Create** with **⌘N**. Select files or folders, choose ZIP or 7Z, and save outside the source folders.

## Passwords

Enable **Protect with password** when creating an archive. ZIP keeps names visible. 7Z encrypts names and contents. Opening a protected archive verifies its contents before listing files, which may take time. Heme supports one password per archive.

**Save in Keychain** is optional. Heme identifies an archive by its SHA-256 hash, so identical copies share a saved password. Heme requests device-owner authentication before retrieval, offering Touch ID where available and the macOS login fallback. This check is separate from the Keychain item’s own access controls.

**Forget Saved Password** deletes the saved item. The current session stays unlocked until you choose **••• → Lock Archive**, open another archive or quit.

## Development

Run `sh scripts/regression.sh` for a local build and integration tests. See [Contributing](CONTRIBUTING.md) to enable pre-commit checks.

- [Goals](docs/GOALS.md) and [design](docs/DESIGN.md)
- [Maintainer regression guide](docs/MAINTAINERS.md)
- [Benchmark guide](docs/BENCHMARKS.md)
- [Windows and Linux research](docs/WINDOWS-LINUX.md)

The build bundles notices for libdeflate, UnRAR and sevenz-rust. Review their licenses before distribution. Early benchmarks refer to Heme by its former name Foldglass.
