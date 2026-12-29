// Return working pages to the OS as each file finishes, even when GCD
// schedules a later batch on a different malloc arena.
typedef union {
    size_t bytes;
    max_align_t alignment;
} Workspace;
static void *codecAlloc(size_t n) {
    if (n > SIZE_MAX - sizeof(Workspace))
        return NULL;
    size_t bytes = n + sizeof(Workspace);
    Workspace *p = mmap(NULL, bytes, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANON, -1, 0);
    if (p == MAP_FAILED)
        return NULL;
    p->bytes = bytes;
    return p + 1;
}
static void codecFree(void *ptr) {
    if (!ptr)
        return;
    Workspace *p = (Workspace *)ptr - 1;
    munmap(p, p->bytes);
}
static struct libdeflate_compressor *newCodec(int level) {
    const struct libdeflate_options options = {
        .sizeof_options = sizeof(options), .malloc_func = codecAlloc, .free_func = codecFree};
    return libdeflate_alloc_compressor_ex(level, &options);
}
// Raw Deflate sections are independent and byte-aligned.
enum { CHUNK = 1024 * 1024, SECTION = 256 * 1024, LANES = 8, SPACE = SECTION + 4096 };
typedef struct {
    struct libdeflate_compressor *codec;
    unsigned char *bytes;
    size_t len, source;
    uint32_t crc;
    BOOL ready;
} Piece;

// If a file starts with repeated blocks, emit the already verified Deflate
// section until the first difference. Leave the last block for Z_FINISH.
// No CRC-only matches: the source bytes must be identical.
static BOOL repeatedPrefix(int fd, Item *it, FILE *dst, uint64_t *start) {
    if (it->size <= 2 * CHUNK)
        return YES;
    const size_t cap = 3 * CHUNK + 4096;
    unsigned char *mem = mmap(NULL, cap, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANON, -1, 0);
    if (mem == MAP_FAILED)
        return YES;
    BOOL ok = YES;
    if (pread(fd, mem, 2 * CHUNK, 0) == 2 * CHUNK && !memcmp(mem, mem + CHUNK, CHUNK)) {
        z_stream z = {0};
        if (deflateInit2(&z, 6, Z_DEFLATED, -15, 8, Z_DEFAULT_STRATEGY) == Z_OK) {
            z.next_in = mem;
            z.avail_in = CHUNK;
            z.next_out = mem + 2 * CHUNK;
            z.avail_out = cap - 2 * CHUNK;
            if (deflate(&z, Z_SYNC_FLUSH) == Z_OK && !z.avail_in && z.avail_out) {
                uint32_t crc = libdeflate_crc32(0, mem, CHUNK);
                while (*start + CHUNK < it->size) {
                    if (*start >= 2 * CHUNK) {
                        if (pread(fd, mem + CHUNK, CHUNK, *start) != CHUNK) {
                            ok = NO;
                            break;
                        }
                        if (memcmp(mem, mem + CHUNK, CHUNK))
                            break;
                    }
                    if (fwrite(mem + 2 * CHUNK, 1, z.total_out, dst) != z.total_out) {
                        ok = NO;
                        break;
                    }
                    it->packed += z.total_out;
                    it->h.f.crc = crc32_combine(it->h.f.crc, crc, CHUNK);
                    *start += CHUNK;
                }
            }
            deflateEnd(&z);
        }
    }
    munmap(mem, cap);
    return ok;
}

size_t heme_section(struct libdeflate_compressor *, const void *, size_t, void *, size_t);

// Keep preads and CRC calculation ahead of the sequential writer, without
// holding the entire input or allocating another output buffer for STORE.
static BOOL storeFile(int fd, Item *it, FILE *dst) {
    enum { Depth = 4 };
    // Reserve only when the exact stored length is known. On file systems
    // without preallocation, normal sequential writes remain valid.
    if (it->size >= 32 * CHUNK && fflush(dst) == 0) {
        fstore_t reserve = {
            .fst_flags = F_ALLOCATEALL, .fst_posmode = F_PEOFPOSMODE, .fst_length = it->size};
        (void)fcntl(fileno(dst), F_PREALLOCATE, &reserve);
    }
    typedef struct {
        uint32_t crc;
        size_t length;
    } Result;
    unsigned char *pool =
        mmap(NULL, Depth * CHUNK, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANON, -1, 0);
    if (pool == MAP_FAILED)
        return NO;
    Result slots[Depth] = {0}, *results = slots;
    dispatch_group_t done[Depth];
    for (size_t i = 0; i < Depth; i++)
        done[i] = dispatch_group_create();
    dispatch_queue_t queue = dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0);
    size_t blocks = (it->size + CHUNK - 1) / CHUNK;
    BOOL ok = YES;
    for (size_t i = 0; i < blocks + Depth && ok; i++) {
        size_t lane = i % Depth;
        unsigned char *data = pool + lane * CHUNK;
        if (i >= Depth) {
            dispatch_group_wait(done[lane], DISPATCH_TIME_FOREVER);
            size_t n = results[lane].length;
            if (!n || fwrite(data, 1, n, dst) != n) {
                ok = NO;
                break;
            }
            it->h.f.crc = crc32_combine(it->h.f.crc, results[lane].crc, n);
            it->packed += n;
        }
        if (i < blocks) {
            size_t pos = i * CHUNK, n = MIN(CHUNK, it->size - pos);
            dispatch_group_async(done[lane], queue, ^{
                results[lane].length = 0;
                if (pread(fd, data, n, pos) != n)
                    return;
                results[lane].crc = libdeflate_crc32(0, data, n);
                results[lane].length = n;
            });
        }
    }
    for (size_t i = 0; i < Depth; i++)
        dispatch_group_wait(done[i], DISPATCH_TIME_FOREVER);
    munmap(pool, Depth * CHUNK);
    return ok;
}

static BOOL streamPack(Item *it, FILE *dst) {
    int fd = open(it->path, O_RDONLY | O_NOFOLLOW | O_NONBLOCK);
    if (fd < 0)
        return NO;
    struct stat st;
    BOOL ok = !fstat(fd, &st) && S_ISREG(st.st_mode) && st.st_size == it->size;
    size_t probe = 0;
    struct libdeflate_compressor *codec = newCodec(2);
    if (!codec)
        ok = NO;
    for (int i = 0; ok && i < 3; i++) {
        unsigned char sample[16384], scratch[17000];
        if (pread(fd, sample, sizeof sample, i * ((it->size - sizeof sample) / 2)) !=
            sizeof sample) {
            ok = NO;
            break;
        }
        probe += libdeflate_deflate_compress(codec, sample, sizeof sample, scratch, sizeof scratch);
    }
    libdeflate_free_compressor(codec);
    BOOL compress = rr_method(it->size, probe) != 0;
    it->h.f.method = compress ? 8 : 0;
    if (!compress) {
        BOOL stored = ok && storeFile(fd, it, dst);
        close(fd);
        return stored;
    }
    uint64_t start = 0;
    if (ok && probe < 36864)
        ok = repeatedPrefix(fd, it, dst, &start);
    const size_t step = SECTION;
    const size_t stride = SECTION + SPACE;
    const size_t capacity = MIN(LANES, (it->size - start + step - 1) / step);
    unsigned char *pool =
        mmap(NULL, capacity * stride, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANON, -1, 0);
    if (pool == MAP_FAILED)
        ok = NO;
    Piece slots[LANES] = {0}, *parts = slots;
    for (size_t i = 0; i < capacity && ok; i++) {
        parts[i].codec = newCodec(probe < 8192 ? 1 : 2);
        if (!parts[i].codec)
            ok = NO;
    }
    for (uint64_t base = start; ok && base < it->size; base += capacity * step) {
        size_t count = MIN(capacity, (it->size - base + step - 1) / step);
        dispatch_apply(count, DISPATCH_APPLY_AUTO, ^(size_t i) {
            uint64_t offset = base + i * step;
            size_t n = MIN(step, it->size - offset);
            Piece *p = parts + i;
            p->ready = NO;
            unsigned char *lane = pool + i * stride;
            unsigned char *src = lane;
            if (pread(fd, src, n, offset) != n)
                return;
            BOOL last = offset + n == it->size;
            p->source = n;
            p->crc = libdeflate_crc32(0, src, n);
            p->bytes = lane + SECTION;
            p->len = last ? libdeflate_deflate_compress(p->codec, src, n, p->bytes, SPACE)
                          : heme_section(p->codec, src, n, p->bytes, SPACE);
            p->ready = p->len != 0;
        });
        for (size_t i = 0; i < count; i++) {
            Piece *p = parts + i;
            if (!p->ready || !p->len || fwrite(p->bytes, 1, p->len, dst) != p->len) {
                ok = NO;
                break;
            }
            it->packed += p->len;
            it->h.f.crc = crc32_combine(it->h.f.crc, p->crc, p->source);
        }
    }
    for (size_t i = 0; i < capacity; i++)
        libdeflate_free_compressor(parts[i].codec);
    if (pool != MAP_FAILED)
        munmap(pool, capacity * stride);
    close(fd);
    return ok;
}

#pragma pack(push, 1)
typedef struct {
    uint32_t magic;
    uint64_t length;
    uint16_t creator, version;
    uint32_t disk, start;
    uint64_t count, total, bytes, offset;
} WideEnd;
typedef struct {
    uint32_t magic, disk;
    uint64_t offset;
    uint32_t disks;
} Locator;
typedef struct {
    uint16_t tag, length;
    uint64_t v[3];
} Extra;
#pragma pack(pop)

static BOOL emitHeader(FILE *dst, Item *it, BOOL central) {
    Central c = it->h;
    Extra x = {.tag = 1};
    int n = 0;
    if (it->size >= 0xff000000ULL) {
        c.f.size = c.f.packed = UINT32_MAX;
        x.v[n++] = it->size;
        x.v[n++] = it->packed;
    } else {
        if (it->packed >= UINT32_MAX)
            return NO;
        c.f.size = it->size;
        c.f.packed = it->packed;
    }
    if (central && it->offset >= UINT32_MAX) {
        c.offset = UINT32_MAX;
        x.v[n++] = it->offset;
    } else
        c.offset = it->offset;
    if (n) {
        x.length = n * 8;
        c.f.extra = 4 + x.length;
        c.f.version = 45;
        c.creator = 0x032d;
    }
    Local l = {0x04034b50, c.f};
    if (central)
        fwrite(&c, 1, sizeof c, dst);
    else
        fwrite(&l, 1, sizeof l, dst);
    fwrite(it->name, 1, c.f.names, dst);
    if (n)
        fwrite(&x, 1, c.f.extra, dst);
    return !ferror(dst);
}

static BOOL emitDirectory(FILE *dst, Item *items, size_t count) {
    uint64_t offset = ftello(dst);
    BOOL wide = offset >= UINT32_MAX;
    for (size_t i = 0; i < count; i++) {
        wide |= items[i].size >= 0xff000000ULL;
        if (!emitHeader(dst, items + i, YES))
            return NO;
    }
    uint64_t pos = ftello(dst), length = pos - offset;
    End end = {.magic = 0x06054b50,
               .count = count,
               .total = count,
               .offset = MIN(offset, UINT32_MAX),
               .length = MIN(length, UINT32_MAX)};
    if (wide || length >= UINT32_MAX) {
        WideEnd w = {0x06064b50, 44, 0x032d, 45, 0, 0, count, count, length, offset};
        Locator loc = {0x07064b50, 0, pos, 1};
        fwrite(&w, 1, sizeof w, dst);
        fwrite(&loc, 1, sizeof loc, dst);
    }
    fwrite(&end, 1, sizeof end, dst);
    return !ferror(dst);
}

// Resolve only canonical ZIP64 extras. Unknown metadata stays on the system reader.
static BOOL resolveWide(Fields f, uint32_t offset, const unsigned char *bytes, uint64_t *size,
                        uint64_t *packed, uint64_t *where) {
    *size = f.size;
    *packed = f.packed;
    *where = offset;
    int n = (f.size == UINT32_MAX) + (f.packed == UINT32_MAX) + (offset == UINT32_MAX);
    if (n == 0)
        return !f.extra;
    if (f.extra != 4 + 8 * n)
        return NO;
    Extra x = {0};
    memcpy(&x, bytes, f.extra);
    if (x.tag != 1 || x.length != 8 * n)
        return NO;
    int j = 0;
    if (f.size == UINT32_MAX)
        *size = x.v[j++];
    if (f.packed == UINT32_MAX)
        *packed = x.v[j++];
    if (offset == UINT32_MAX)
        *where = x.v[j++];
    return YES;
}

static BOOL directoryAt(int fd, uint64_t fileSize, End *e, uint64_t *dir) {
    if (fileSize < sizeof *e)
        return NO;
    uint64_t pos = fileSize - sizeof *e;
    if (pread(fd, e, sizeof *e, pos) != sizeof *e || e->magic != 0x06054b50 || e->comment ||
        e->disk || e->start || !e->count || e->count != e->total || e->total == 65535 ||
        e->length > 32 * 1024 * 1024)
        return NO;
    *dir = e->offset;
    if (*dir != UINT32_MAX && *dir + e->length == pos)
        return YES;
    Locator loc;
    WideEnd wide;
    if (pos < sizeof loc + sizeof wide)
        return NO;
    pos -= sizeof loc;
    if (pread(fd, &loc, sizeof loc, pos) != sizeof loc || loc.magic != 0x07064b50 || loc.disk ||
        loc.disks != 1 || loc.offset != pos - sizeof wide)
        return NO;
    if (pread(fd, &wide, sizeof wide, loc.offset) != sizeof wide || wide.magic != 0x06064b50 ||
        wide.length != 44 || wide.disk || wide.start || wide.count != e->count ||
        wide.total != e->total || wide.bytes != e->length || wide.offset > loc.offset ||
        loc.offset - wide.offset != wide.bytes || (*dir != UINT32_MAX && *dir != wide.offset))
        return NO;
    *dir = wide.offset;
    return YES;
}
