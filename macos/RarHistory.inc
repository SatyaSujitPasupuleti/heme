// One dictionary per synchronous extraction. Keep old raw, unfiltered bytes
// in an anonymous circular file only when the RAR5 window exceeds 8 MiB.
struct FoldHistory {
    FILE *file;
    uint64 written, capacity;
    int mode;
    byte cache[65536];
    uint64 cacheStart, cacheEnd;
    void reset() {
        if (file)
            fclose(file);
        file = nullptr;
        cacheStart = cacheEnd = capacity = written = 0;
    }
    [[noreturn]] void retry() {
        mode = 2;
        throw std::bad_alloc();
    }
    uint64 begin(uint64 size, bool solid) {
        if (mode != 1)
            return size;
        if (!solid)
            reset();
        if (size <= 0x800000) {
            if (capacity)
                retry();
            return size;
        }
        if (!file) {
            if (solid || size > 0x4000000)
                retry();
            file = tmpfile();
            if (!file)
                retry();
            capacity = size;
        }
        if (capacity != size)
            retry();
        return 0x400000;
    }
    void transfer(byte *p, size_t len, uint64 pos, bool store) {
        while (len) {
            size_t off = pos % capacity, n = Min(len, size_t(capacity - off));
            ssize_t done = store ? pwrite(fileno(file), p, n, off) : pread(fileno(file), p, n, off);
            if (done <= 0)
                retry();
            pos += done;
            p += done;
            len -= done;
        }
    }
    void save(byte *data, size_t n) {
        if (!file)
            return;
        transfer(data, n, written, true);
        written += n;
    }
    void restore(byte *window, size_t size, size_t &ptr, size_t pending, size_t distance,
                 size_t len) {
        uint64 end = written + pending;
        if (distance > capacity || distance > end || len > distance - pending)
            retry();
        uint64 pos = end - distance;
        // Consecutive LZ matches can read from the same old span. Key by
        // absolute position so a ring wrap cannot return a stale generation.
        if (len <= sizeof(cache)) {
            if (pos < cacheStart || pos + len > cacheEnd) {
                cacheStart = pos;
                cacheEnd = Min(written, pos + sizeof(cache));
                transfer(cache, cacheEnd - pos, pos, false);
            }
            size_t first = Min(size - ptr, len);
            memcpy(window + ptr, cache + (pos - cacheStart), first);
            if (first < len)
                memcpy(window, cache + (pos - cacheStart) + first, len - first);
            ptr = (ptr + len) % size;
            return;
        }
        size_t first = Min(size - ptr, len);
        transfer(window + ptr, first, pos, false);
        if (first < len)
            transfer(window, len - first, pos + first, false);
        ptr = (ptr + len) % size;
    }
};
static thread_local FoldHistory history = {};
extern "C" void fgWindowMode(int mode) {
    history.reset();
    history.mode = mode;
}
extern "C" int fgNeedsHistory() { return history.mode == 2; }
uint64 fgBegin(uint64 size, bool solid) { return history.begin(size, solid); }
