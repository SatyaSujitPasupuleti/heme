#include "RarStored.h"
// Feed the writer directly from two reusable read buffers.
static int rarStored(RarStream *s, struct FGStored *block) {
    if (!s->output)
        return 0;
    if (block->length != s->remaining || block->offset < 0)
        return -1;
    enum { chunk = 524288 };
    struct radvisory ahead = {.ra_offset = block->offset, .ra_count = 8 * chunk};
    (void)fcntl(block->input, F_RDADVISE, &ahead);
    int fd = fileno(s->output);
    unsigned char *buf = malloc(2 * chunk);
    if (!buf)
        return 0;
    dispatch_queue_t queue = dispatch_queue_create("heme.rar.stored", DISPATCH_QUEUE_SERIAL);
    __block BOOL failed = NO;
    int64_t pos = 0;
    while (pos < block->length) {
        unsigned char *part = buf + (pos / chunk % 2) * chunk;
        ssize_t n = MIN(block->length - pos, chunk);
        if (pread(block->input, part, n, block->offset + pos) != n)
            break;
        block->crc = libdeflate_crc32(block->crc, part, n);
        dispatch_sync(queue, ^{
                      });
        if (failed)
            break;
        dispatch_async(queue, ^{
            if (write(fd, part, n) != n)
                failed = YES;
        });
        pos += n;
    }
    dispatch_sync(queue, ^{
                  });
    free(buf);
    if (failed || pos != block->length)
        return -1;
    s->remaining = 0;
    return 1;
}
