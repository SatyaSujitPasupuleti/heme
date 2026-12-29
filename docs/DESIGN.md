# Heme design

## Target architecture

Use Blood for the desktop and CLI entry points, archive engine, OS adapters, tests and tooling. Share format handling and validation across macOS, Linux and Windows. Isolate file operations, credential storage and desktop integration behind Blood interfaces. Verify path semantics, Unicode, encrypted round trips and cleanup on each system.

## Blood migration

Blood owns operation routing, streaming control, path checks, worker counts and resource decisions. The app still uses Objective-C for both macOS bindings and substantial archive processing, plus Rust for protected streams and 7Z. Python and shell drive builds and evaluation.

Move portable logic into engine/ with Blood tests before retiring each corresponding native path. The [portable ZIP CLI](ZIP.md) now implements ZIP32 and ZIP64 records, streaming Deflate, Store and worker scheduling. The desktop app shares the record code. Selection handling and the protected archive coordinator remain migration work. Keep platform calls and third-party codec APIs isolated. Compare file manifests, failure cleanup, time and peak RSS at each transition.

## Interaction

Keep the file list opaque and legible. Use native material in the sidebar and system controls for focus, keyboard access, appearance and accessibility. Keep Open, New Archive and Extract easy to reach. Put Verify Archive in the overflow menu. A filter changes visibility only. Without a selection, extraction includes every member.

## Archive pipeline

1. App.m coordinates the AppKit window and background work. The Blood static library in engine/ provides decisions and limits through a generated C header.
2. FastZip.m and ZipStream.inc handle eligible ZIP and ZIP64 operations. Sampled compression, bounded parallel work and streaming control memory. The system libarchive bridge handles fallback formats.
3. RarReader.m uses UnRAR for single-volume extraction. Solid members can depend on earlier output. Preserve history across those boundaries, including skipped members. Large dictionaries may spill history to disk or require a larger fallback window.
4. Protected.m bridges to protected/src/lib.rs. The 7Z writer chooses Copy or LZMA2 per member. Encrypted 7Z hides names. Encrypted ZIP exposes names. Passwords.m manages optional Keychain storage.
5. Validate paths, sizes and decoded checksums before publishing staged output. Reject unsafe entries and remove partial output on failure. Tests must cover cancellation or errors when changing this boundary.

## Performance decisions

Measure the same archive with each reader. Record wall time, peak process RSS, output size and a complete file manifest. Keep checksum verification outside timing. Treat unsupported formats separately. The portable ZIP review target is below 10 MiB per process. The wider engine profiles retain a 20 MiB target. GUI memory, filesystem caches and fallback dictionaries have separate costs.

See [goals](GOALS.md), [benchmark procedures](BENCHMARKS.md) and [portability research](WINDOWS-LINUX.md).
