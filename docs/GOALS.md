# Heme roadmap

## Product target

All first-party implementation in Blood, with a complete desktop app and command-line tools on macOS, Linux and Windows. This includes archive codecs, password handling, UI, build tools, tests and benchmarks. Track external dependencies separately and retire them only after equivalent behavior is verified.

## Current priorities

- Keep the shared Blood tests running on all three systems. Then test archive interchange in both directions across every OS pair.

- Verify every output against its source and leave no partial files on failure.
- Keep portable ZIP below 10 MiB per process and other measured engine profiles below 20 MiB. Automate the stricter ZIP gate and investigate Windows stored extraction and macOS many-file variance.
- Improve repetitive 7Z compression time and size while retaining encrypted interoperability.
- Keep archive operations responsive and accessible on macOS.

## Feature comparison

Reference inventory from [RustyRAR 0.3.1](https://github.com/Sujalx77/Rustyrar/tree/5b1c36ffdac931165b5559409bda660a5fbf18fb) and its [CLI](https://github.com/Sujalx77/Rustyrar/blob/5b1c36ffdac931165b5559409bda660a5fbf18fb/crates/rustyrar-cli/src/main.rs). Reference features are documented capabilities. Desktop features vary by platform.

RustyRAR feature | Heme today | Next acceptance goal
---|---|---
Archive browser, filters, ratios, archive-only disk view | Search paths, type and size in an opened archive | P1 Add sortable columns, compressed size, ratio and folder navigation
Light, dark and soft gray themes | Opaque workspace, native glass sidebar and teal accents | P1 Check contrast across wallpapers and Reduce Transparency
ZIP, 7z, TAR, TGZ, TAR.ZST, GZ and ZST read/write | ZIP and 7Z round trips verified, other reads depend on system decoder | P1 Add per-format fixtures and writers, including single-stream handling
RAR browse, extract, test | Large RAR4, RAR5 and solid extraction, selected entries and CRC rollback | Test larger dictionaries and broaden the corpus. Keep creation out of scope
Selected entries, extract here or to folder, overwrite policy | Selection or whole archive into a fresh folder | P0 Add destination conflict choices and explicit filtered-selection counts
Background operations and standalone progress box with speed, ETA, pause, resume and cancel | Background jobs with spinner | P0 Show bytes and speed, cancel with cleanup, then pause and resume
Integrity checks and path protection | Verify Archive, path checks, rejects links during extraction, staged output | P0 Add corruption, traversal, collision and resource-limit regression tests
Buffered I/O, compression levels, thread controls and multithreaded Zstd | Adaptive ZIP storage, bounded parallel workers and 1 MiB fallback streaming | P1 Expand support for extra fields and data descriptors
AES-256 ZIP and 7z create/read, encrypted RAR read | AES-256 ZIP and 7Z creation, protected ZIP, RAR and 7Z reading, Keychain and Touch ID | Test more third-party archives
Split creation and multipart extraction | Single archives | P2 Verify split and missing-volume handling
Text, code, image and hex preview | No preview | P1 Space opens a size-limited Quick Look preview
Drag in, drag out and Windows Explorer actions | Open and Save panels | P1 Finder Open With, drop to open or pack, drag entries out
CLI list, create, extract, test, JSON options | Portable ZIP pack and unpack, internal app modes for tests | P2 Publish named commands, structured results and stable exit codes
Installer, portable release and in-app updates | Local Apple silicon build | P2 Sign, notarize and verify updates
No ads or telemetry | Local processing | Keep evaluations local and opt-in

## Evaluation gates

- [x] Verify streaming ZIP64, parallel extraction and stored transfers on all three systems in [three hosted trials per platform](BENCHMARKS.md#portable-zip-results).

- [x] Run all three tools on identical ZIP and RAR inputs. Check every file path and byte digest.
- [x] Record raw trials, median elapsed time and ZIP size.
- [ ] Add nested, Unicode, many-small-file and large compressed RAR workloads. Report peak memory, throughput and p95 over at least 30 trials.
- [ ] Compare launch-to-first-row and filtering latency on 100,000 entries separately from CLI runtime.

- [x] Track per-process peak RSS on ZIP creation and extraction using macOS wait4.
- [x] Stream ZIP entries beyond 128 MiB and support ZIP64 sizes and offsets.

- [x] Compare nine extraction workloads with per-run peak RSS, through 10,000 files and ZIP64 members over 4 GiB.
- [x] Independently verify generated sources, ZIP member CRCs and extracted payload hashes across every reader.
