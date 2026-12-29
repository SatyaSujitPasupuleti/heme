"""Extend the pinned libdeflate 1.24 source in the build directory only."""

from pathlib import Path

source = Path("vendor/libdeflate/lib/deflate_compress.c").read_text()


def inject(marker, statement):
    global source
    if source.count(marker) != 1:
        raise ValueError(
            "Unexpected libdeflate source. Check the pinned v1.24 checkout."
        )
    source = source.replace(marker, marker + "\n\t" + statement)


inject("struct deflate_output_bitstream {", "bool more_sections;")
inject("os.overflow = false;", "os.more_sections = false;")
inject(
    "(is_final_block && block_length > 0));",
    "if (os->more_sections) is_final_block = false;",
)
Path(".codec/deflate_compress.c").write_text(
    source + Path("macos/section_codec.inc").read_text()
)
