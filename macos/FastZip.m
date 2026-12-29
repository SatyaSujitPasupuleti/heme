#import <Foundation/Foundation.h>
#include <fts.h>
#include <stdatomic.h>
#include <zlib.h>
#include <sys/mman.h>
#include <fcntl.h>
#include <sys/stat.h>
#include "vendor/libdeflate/libdeflate.h"
#include "engine.h"

// ZIP32 and ZIP64 on little-endian Apple silicon. Unsupported inputs return 0 before writing.
#pragma pack(push, 1)
typedef struct {
    uint16_t version, flags, method, time, date;
    uint32_t crc, packed, size;
    uint16_t names, extra;
} Fields;
typedef struct {
    uint32_t magic;
    Fields f;
} Local;
typedef struct {
    uint32_t magic;
    uint16_t creator;
    Fields f;
    uint16_t comment, disk, internal;
    uint32_t attrs, offset;
} Central;
typedef struct {
    uint32_t magic;
    uint16_t disk, start, count, total;
    uint32_t length, offset;
    uint16_t comment;
} End;
#pragma pack(pop)

typedef struct {
    Central h;
    char *path, *name;
    unsigned char *data;
    uint64_t size, packed, offset;
    BOOL dir, ok;
} Item;
#include "ZipStream.inc"

static void encode(Item *it, struct libdeflate_compressor *codec) {
    Fields *f = &it->h.f;
    size_t len = f->size;
    if (it->dir) {
        it->ok = YES;
        return;
    }
    int fd = open(it->path, O_RDONLY | O_NOFOLLOW | O_NONBLOCK);
    if (fd < 0)
        return;
    struct stat st;
    unsigned char *src = malloc(len + 1);
    BOOL valid = src && !fstat(fd, &st) && S_ISREG(st.st_mode) && st.st_size == len &&
                 read(fd, src, len + 1) == (ssize_t)len;
    close(fd);
    if (!valid) {
        free(src);
        return;
    }
    f->crc = libdeflate_crc32(0, src, len);
    size_t probe = 0;
    if (len >= 262144) {
        unsigned char scratch[17000];
        for (int i = 0; i < 3; i++)
            probe += libdeflate_deflate_compress(codec, src + i * ((len - 16384) / 2), 16384,
                                                 scratch, sizeof scratch);
    }
    int method = rr_method(len, probe);
    size_t n = 0;
    if (method) {
        it->data = malloc(len);
        if (it->data)
            n = libdeflate_deflate_compress(codec, src, len, it->data, len - 1);
    }
    if (n) {
        free(src);
        f->method = 8;
        f->packed = (uint32_t)n;
    } else {
        free(it->data);
        it->data = src;
        f->packed = (uint32_t)len;
    }
    it->ok = YES;
}

static int pack(NSURL *input, NSURL *out) {
    char *root = strdup(input.fileSystemRepresentation);
    if (!root)
        return -1;
    char *paths[] = {root, NULL};
    FTS *tree = fts_open(paths, FTS_PHYSICAL | FTS_NOCHDIR, NULL);
    size_t skip = strlen(root) - strlen(input.lastPathComponent.fileSystemRepresentation);
    free(root);
    if (!tree)
        return 0;
    Item *items = calloc(65535, sizeof(Item));
    int result = 0;
    size_t count = 0, limit = 0;
    FILE *dst = NULL;
    struct libdeflate_compressor *cache[8] = {0}, **codecs = cache;
    if (!items) {
        fts_close(tree);
        return -1;
    }
    while (1) {
        errno = 0;
        FTSENT *e = fts_read(tree);
        if (!e) {
            if (errno)
                goto cleanup;
            break;
        }
        if (e->fts_info == FTS_DP)
            continue;
        if (count == 65534 || (e->fts_info != FTS_D && e->fts_info != FTS_F) ||
            e->fts_statp->st_size < 0 || strlen(e->fts_path) <= skip)
            goto cleanup;
        Item *it = items + count++;
        it->dir = e->fts_info == FTS_D;
        it->path = strdup(e->fts_path);
        if (!it->path || asprintf(&it->name, "%s%s", e->fts_path + skip, it->dir ? "/" : "") < 0)
            goto cleanup;
        size_t len = strlen(it->name);
        if (len > 65535 || !rr_safe((uint8_t *)it->name, len))
            goto cleanup;
        it->h = (Central){.magic = 0x02014b50,
                          .creator = 0x0314,
                          .attrs = it->dir ? 0x41ed0010 : 0x81a40000,
                          .f = {.version = 20,
                                .flags = 2048,
                                .date = 33,
                                .names = len,
                                .size = it->dir ? 0 : e->fts_statp->st_size}};
        it->size = it->dir ? 0 : e->fts_statp->st_size;
        if (!rr_fits(limit, it->size))
            goto cleanup;
        limit += it->size;
    }
    if (!count)
        goto cleanup;
    result = -1;
    dst = fopen(out.fileSystemRepresentation, "wbx");
    if (!dst)
        goto cleanup;
    setvbuf(dst, NULL, _IOFBF, 65536);
    for (size_t base = 0; base < count;) {
        uint64_t sizes[128];
        Item *entry = items + base;
        if (rr_stream_pack(entry->size)) {
            for (size_t i = 0; i < 8; i++) {
                libdeflate_free_compressor(codecs[i]);
                codecs[i] = NULL;
            }
            entry->offset = ftello(dst);
            if (!emitHeader(dst, entry, NO) || !streamPack(entry, dst))
                goto cleanup;
            off_t after = ftello(dst);
            if (fseeko(dst, entry->offset, SEEK_SET) || !emitHeader(dst, entry, NO) ||
                fseeko(dst, after, SEEK_SET))
                goto cleanup;
            base++;
            continue;
        }
        size_t cap = 1;
        while (cap < 128 && base + cap < count && !rr_stream_pack(items[base + cap].size))
            cap++;
        for (size_t i = 0; i < cap; i++)
            sizes[i] = items[base + i].h.f.size;
        size_t batch = rr_pack_batch(sizes, cap);
        if (!batch)
            goto cleanup;
        size_t bytes = 0;
        for (size_t i = 0; i < batch; i++)
            bytes += sizes[i];
        size_t workers = rr_pack_workers(batch, bytes);
        dispatch_apply(workers, DISPATCH_APPLY_AUTO, ^(size_t w) {
            if (!codecs[w])
                codecs[w] = newCodec(2);
            struct libdeflate_compressor *codec = codecs[w];
            if (!codec)
                return;
            for (size_t i = w; i < batch; i += workers)
                encode(items + base + i, codec);
        });
        for (size_t i = 0; i < batch; i++) {
            Item *it = items + base + i;
            if (!it->ok)
                goto cleanup;
            it->offset = ftello(dst);
            it->packed = it->h.f.packed;
            if (!emitHeader(dst, it, NO))
                goto cleanup;
            if (it->data)
                fwrite(it->data, 1, it->h.f.packed, dst);
            free(it->data);
            it->data = NULL;
        }
        base += batch;
    }
    result = emitDirectory(dst, items, count) ? 1 : -1;
cleanup:
    for (size_t i = 0; i < 8; i++)
        libdeflate_free_compressor(codecs[i]);
    if (dst && fclose(dst))
        result = -1;
    fts_close(tree);
    for (size_t i = 0; i < count; i++) {
        free(items[i].data);
        free(items[i].name);
        free(items[i].path);
    }
    free(items);
    return result;
}

enum { DecodeBytes = 512 * 1024, ReadBytes = 128 * 1024 };
static BOOL inflateLarge(int fd, int file, Item *it, unsigned char *buf, size_t stride,
                         BOOL independent) {
    z_stream z = {0};
    if (independent && lseek(fd, it->offset, SEEK_SET) != it->offset)
        return NO;
    if (inflateInit2(&z, -MAX_WBITS) != Z_OK)
        return NO;
    uint32_t crc = 0;
    BOOL valid = NO;
    size_t pos = 0;
    const size_t inputSize = stride == CHUNK ? CHUNK / 2 : ReadBytes;
    const size_t output = stride - inputSize;
    static const unsigned char zeros[CHUNK / 2] = {0};
    BOOL hole = NO;
    while (1) {
        if (!z.avail_in && pos < it->packed) {
            size_t n = MIN(inputSize, it->packed - pos);
            if ((independent ? read(fd, buf, n) : pread(fd, buf, n, it->offset + pos)) != n)
                break;
            pos += n;
            z.next_in = buf;
            z.avail_in = (uInt)n;
        }
        z.next_out = buf + inputSize;
        z.avail_out = output;
        int status = inflate(&z, Z_NO_FLUSH);
        if (z.total_out > it->size || (status != Z_OK && status != Z_STREAM_END))
            break;
        size_t n = output - z.avail_out;
        if (n) {
            crc = libdeflate_crc32(crc, buf + inputSize, n);
            // Preserve fully zero extents as sparse regions. CRC still covers
            // every decoded byte, including trailing holes.
            hole = stride == CHUNK && !buf[inputSize] && !memcmp(buf + inputSize, zeros, n);
            if (hole) {
                if (lseek(file, n, SEEK_CUR) < 0)
                    break;
            } else if (write(file, buf + inputSize, n) != n)
                break;
        }
        if (status == Z_STREAM_END) {
            valid = z.total_in == it->packed && z.total_out == it->size && crc == it->h.f.crc;
            break;
        }
    }
    inflateEnd(&z);
    return valid && (!hole || ftruncate(file, it->size) == 0);
}

// A single Deflate stream is sequential. Overlap decoding with CRC and
// sequential disk writes, retaining the staging file until the queue drains.
static BOOL pipeline(int fd, int file, Item *it, unsigned char *input) {
    enum { Depth = 3, Block = 1024 * 1024 };
    unsigned char *ring = codecAlloc(Depth * Block);
    if (!ring)
        return NO;
    z_stream z = {0};
    if (inflateInit2(&z, -MAX_WBITS) != Z_OK) {
        codecFree(ring);
        return NO;
    }
    dispatch_queue_t writer = dispatch_queue_create("local.heme.write", DISPATCH_QUEUE_SERIAL);
    dispatch_group_t slots[Depth];
    for (size_t i = 0; i < Depth; i++)
        slots[i] = dispatch_group_create();
    __block uint32_t crc = 0;
    __block atomic_bool failed = false;
    size_t pos = 0, turn = 0;
    BOOL complete = NO;
    while (!atomic_load(&failed)) {
        size_t lane = turn++ % Depth;
        dispatch_group_wait(slots[lane], DISPATCH_TIME_FOREVER);
        unsigned char *dst = ring + lane * Block;
        z.next_out = dst;
        z.avail_out = Block;
        int status = Z_OK;
        while (z.avail_out && status == Z_OK) {
            if (!z.avail_in && pos < it->packed) {
                size_t n = MIN(DecodeBytes, it->packed - pos);
                if (pread(fd, input, n, it->offset + pos) != n) {
                    status = Z_ERRNO;
                    break;
                }
                z.next_in = input;
                z.avail_in = n;
                pos += n;
            }
            status = inflate(&z, Z_NO_FLUSH);
        }
        if (z.total_out > it->size || (status != Z_OK && status != Z_STREAM_END))
            break;
        size_t n = Block - z.avail_out;
        if (n)
            dispatch_group_async(slots[lane], writer, ^{
                crc = libdeflate_crc32(crc, dst, n);
                if (write(file, dst, n) != n)
                    atomic_store(&failed, true);
            });
        if (status == Z_STREAM_END) {
            complete = z.total_in == it->packed && z.total_out == it->size;
            break;
        }
    }
    inflateEnd(&z);
    for (size_t i = 0; i < Depth; i++)
        dispatch_group_wait(slots[i], DISPATCH_TIME_FOREVER);
    codecFree(ring);
    return complete && !atomic_load(&failed) && crc == it->h.f.crc;
}

static void decode(int fd, int target, Item *it, struct libdeflate_decompressor *codec,
                   unsigned char *buf, const unsigned char *cache, BOOL single, BOOL independent,
                   size_t stride) {
    int plan = rr_decode_plan(it->size, it->packed, it->h.f.method != 0);
    if (plan == 0) {
        if (it->size + it->packed > DecodeBytes)
            return;
        unsigned char *src = cache ? (unsigned char *)cache + it->offset : buf + it->size;
        if (!cache && pread(fd, src, it->packed, it->offset) != it->packed)
            return;
        size_t used = 0;
        if (libdeflate_deflate_decompress_ex(codec, src, it->packed, buf, it->size, &used, NULL) ||
            used != it->packed || libdeflate_crc32(0, buf, it->size) != it->h.f.crc)
            return;
    }
    int file = openat(target, it->name, O_WRONLY | O_CREAT | O_EXCL | O_NOFOLLOW, 0644);
    if (file < 0)
        return;
    if (!independent && it->size >= 8388608) {
        fstore_t pre = {
            .fst_flags = F_ALLOCATEALL, .fst_posmode = F_PEOFPOSMODE, .fst_length = it->size};
        (void)fcntl(file, F_PREALLOCATE, &pre);
    }
    if (plan == 3) {
        __block uint32_t crc = 0;
        size_t pos = 0;
        if (independent && lseek(fd, it->offset, SEEK_SET) != it->offset) {
            close(file);
            return;
        }
        BOOL overlap = stride > CHUNK && it->size >= 33554432;
        dispatch_group_t check = overlap ? dispatch_group_create() : nil;
        while (pos < it->size) {
            size_t len = MIN(stride, it->size - pos);
            ssize_t got = independent ? read(fd, buf, len) : pread(fd, buf, len, it->offset + pos);
            if (got != len)
                break;
            // The writer and CRC calculation only read this buffer. Wait for both
            // before recycling it, including on a short write.
            if (overlap) {
                dispatch_group_async(check, dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0),
                                     ^{
                                         crc = libdeflate_crc32(crc, buf, len);
                                     });
            } else
                crc = libdeflate_crc32(crc, buf, len);
            ssize_t written = write(file, buf, len);
            if (overlap)
                dispatch_group_wait(check, DISPATCH_TIME_FOREVER);
            if (written != len)
                break;
            pos += len;
        }
        it->ok = pos == it->size && crc == it->h.f.crc;
    } else if (plan == 1 && single && it->size >= 134217728)
        it->ok = pipeline(fd, file, it, buf);
    else if (plan == 1)
        it->ok = inflateLarge(fd, file, it, buf, MIN(stride, CHUNK), independent);
    else
        it->ok = write(file, buf, it->size) == it->size;
    if (close(file))
        it->ok = NO;
}

// Validate the entire central directory and local headers before creating files.
// Link entries, legacy encodings, unknown extra fields and descriptors use libarchive.
static int unpack(NSURL *input, NSURL *out) {
    const char *inputPath = input.fileSystemRepresentation;
    int fd = open(inputPath, O_RDONLY | O_NONBLOCK);
    if (fd < 0)
        return 0;
    int target = -1, result = 0;
    __block atomic_size_t cursor = 0;
    struct stat st;
    End end = {0};
    Item *items = NULL;
    unsigned char *index = NULL, *cache = NULL, *pool = NULL;
    size_t total = 0;
    uint64_t dir = 0;
    if (fstat(fd, &st) || !S_ISREG(st.st_mode) || !directoryAt(fd, st.st_size, &end, &dir))
        goto done;
    index = malloc(end.length);
    items = calloc(end.count, sizeof(Item));
    if (!items || !index || pread(fd, index, end.length, dir) != end.length)
        goto done;
    if (dir && dir <= 1048576) {
        cache = codecAlloc(dir);
        if (!cache || pread(fd, cache, dir, 0) != dir)
            goto done;
    }
    size_t pos = 0, expected = 0;
    for (int i = 0; i < end.count; i++) {
        Item *it = items + i;
        if (pos + sizeof(Central) > end.length)
            goto done;
        memcpy(&it->h, index + pos, sizeof(Central));
        pos += sizeof(Central);
        Central c = it->h;
        Fields f = c.f;
        int type = (c.attrs >> 16) & S_IFMT;
        uint64_t where;
        if (c.magic != 0x02014b50 || c.disk || c.comment || !f.names || f.names >= PATH_MAX ||
            pos + f.names + f.extra > end.length || (f.flags & ~2048) ||
            (f.method != 8 && f.method != 0) || (type && type != S_IFREG && type != S_IFDIR) ||
            !rr_safe(index + pos, f.names) ||
            !resolveWide(f, c.offset, index + pos + f.names, &it->size, &it->packed, &where) ||
            where != expected || (!f.method && it->size != it->packed) || !rr_fits(total, it->size))
            goto done;
        total += it->size;
        it->name = strndup((char *)index + pos, f.names);
        if (!it->name || strlen(it->name) != f.names || ![NSString stringWithUTF8String:it->name])
            goto done;
        pos += f.names + f.extra;
        it->dir = it->name[f.names - 1] == '/';
        if ((it->dir && (it->size || it->packed || f.crc)) || (!it->dir && type == S_IFDIR))
            goto done;
        unsigned char header[sizeof(Local) + PATH_MAX + sizeof(Extra)];
        size_t len = sizeof(Local) + f.names;
        if (expected > dir || len > dir - expected)
            goto done;
        if (cache)
            memcpy(header, cache + expected, len);
        else if (pread(fd, header, len, expected) != len)
            goto done;
        Local local;
        memcpy(&local, header, sizeof local);
        Fields l = local.f;
        if (local.magic != 0x04034b50 || l.names != f.names || l.flags != f.flags ||
            l.method != f.method || l.crc != f.crc || l.extra > sizeof(Extra) ||
            memcmp(header + sizeof(Local), it->name, f.names))
            goto done;
        if (l.extra && (l.extra > dir - expected - len ||
                        pread(fd, header + len, l.extra, expected + len) != l.extra))
            goto done;
        uint64_t raw, compressed, unused;
        if (!resolveWide(l, 0, header + len, &raw, &compressed, &unused) || raw != it->size ||
            compressed != it->packed)
            goto done;
        it->offset = expected + len + l.extra;
        if (it->packed > dir - it->offset)
            goto done;
        expected = it->offset + it->packed;
    }
    if (pos != end.length || expected != dir)
        goto done;
    free(index);
    index = NULL;
    result = -1;
    target = open(out.fileSystemRepresentation, O_DIRECTORY | O_RDONLY | O_NOFOLLOW);
    if (target < 0)
        goto done;
    for (size_t i = 0; i < end.count; i++) {
        for (char *s = items[i].name; *s; s++) {
            if (*s != '/')
                continue;
            *s = 0;
            int r = mkdirat(target, items[i].name, 0755);
            *s = '/';
            if (r && errno != EEXIST)
                goto done;
        }
    }
    // After validating paths and preparing directories, start long jobs first.
    // Keep the remaining work available to workers that finish sooner.
    size_t heavy = 0;
    for (size_t i = 0; i < end.count; i++) {
        if (items[i].size < 33554432)
            continue;
        Item tmp = items[heavy];
        items[heavy++] = items[i];
        items[i] = tmp;
    }
    size_t stored = 0, deflated = 0;
    for (size_t i = 0; i < heavy; i++) {
        if (items[i].h.f.method)
            deflated++;
        else
            stored++;
    }
    BOOL wide = rr_stored_group(stored, deflated);
    size_t workers = rr_workers(end.count, wide);
    if (!workers || workers > 8)
        goto done;
    BOOL independent = rr_independent_reads(stored, deflated);
    size_t stride = wide ? 2 * CHUNK : independent ? CHUNK : DecodeBytes;
    pool = codecAlloc(workers * stride);
    if (!pool)
        goto done;
    size_t count = end.count;
    dispatch_apply(workers, DISPATCH_APPLY_AUTO, ^(size_t w) {
        struct libdeflate_decompressor *codec = libdeflate_alloc_decompressor();
        if (!codec)
            return;
        // A separate open file description gives each large stream its own
        // sequential read cursor. Never switch archives if the path was replaced.
        int reader = fd;
        if (independent) {
            struct stat other;
            reader = open(inputPath, O_RDONLY | O_NONBLOCK);
            if (reader < 0 || fstat(reader, &other) || other.st_dev != st.st_dev ||
                other.st_ino != st.st_ino || other.st_size != st.st_size) {
                if (reader >= 0)
                    close(reader);
                reader = fd;
            }
        }
        for (;;) {
            size_t i = atomic_fetch_add_explicit(&cursor, 1, memory_order_relaxed);
            if (i >= count)
                break;
            Item *it = items + i;
            if (it->dir)
                it->ok = YES;
            else
                decode(reader, target, it, codec, pool + w * stride, cache, heavy == 1,
                       reader != fd, stride);
        }
        if (reader != fd)
            close(reader);
        libdeflate_free_decompressor(codec);
    });
    for (size_t i = 0; i < count; i++)
        if (!items[i].ok)
            goto done;
    result = 1;
done:
    if (items)
        for (size_t i = 0; i < end.count; i++)
            free(items[i].name);
    codecFree(pool);
    codecFree(cache);
    free(items);
    free(index);
    close(fd);
    if (target >= 0)
        close(target);
    return result;
}
