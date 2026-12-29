
// Build independent raw Deflate sections with an empty, nonfinal stored
// block to reach a byte boundary. The last section uses the upstream API.
size_t heme_section(struct libdeflate_compressor *c, const void *src, size_t len, void *dst,
                    size_t capacity) {
    if (!c || len <= c->max_passthrough_size || capacity < 6)
        return 0;
    struct deflate_output_bitstream os = {
        .next = dst, .end = (u8 *)dst + capacity - 6, .more_sections = true};
    (*c->impl)(c, src, len, &os);
    if (os.overflow || os.bitcount > 7)
        return 0;
    // BFINAL=0, BTYPE=00. The three zero bits follow any pending data.
    *os.next++ = (u8)os.bitbuf;
    if (os.bitcount > 5)
        *os.next++ = 0;
    put_unaligned_le16(0, os.next);
    put_unaligned_le16(0xffff, os.next + 2);
    return os.next + 4 - (u8 *)dst;
}
