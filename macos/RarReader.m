#include <wchar.h>
// Single-volume RAR. Decode in test mode so the SDK never chooses output paths.
#define _UNIX
#include "vendor/unrar/dll.hpp"
#undef LONG
#undef UINT
#undef HANDLE
#undef LPARAM
typedef struct {
    void *handle;
    struct RARHeaderDataEx header;
    uint64_t remaining, total;
    FILE *output;
    BOOL consumed, failed, needsPassword, seven;
    __strong NSString *password;
} RarStream;
#include "RarStored.inc"

static int rarData(unsigned msg, long context, long data, long size) {
    RarStream *s = (RarStream *)context;
    if (msg == UCM_NEEDPASSWORDW || msg == UCM_NEEDPASSWORD) {
        if (!s->password.length) {
            s->needsPassword = YES;
            return -1;
        }
        if (size <= 1)
            return -1;
        BOOL wide = msg == UCM_NEEDPASSWORDW;
        NSData *encoded = [s->password
            dataUsingEncoding:wide ? NSUTF32LittleEndianStringEncoding : NSUTF8StringEncoding];
        size_t unit = wide ? sizeof(wchar_t) : 1;
        if (!encoded || encoded.length >= (size_t)size * unit)
            return -1;
        memcpy((void *)data, encoded.bytes, encoded.length);
        memset((char *)data + encoded.length, 0, unit);
        return 1;
    }
    if (msg == FG_STORED)
        return rarStored(s, (struct FGStored *)data);
    if (msg != UCM_PROCESSDATA)
        return -1;
    if (size < 0 || (uint64_t)size > s->remaining) {
        s->failed = YES;
        return -1;
    }
    if (s->output && fwrite((void *)data, 1, size, s->output) != (size_t)size) {
        s->failed = YES;
        return -1;
    }
    s->remaining -= size;
    return 1;
}
static int rarOpen(RarStream *s, NSURL *url, int mode) {
    const char *path = url.fileSystemRepresentation;
    FILE *f = fopen(path, "rb");
    if (!f)
        return 0;
    unsigned char sig[8];
    size_t n = fread(sig, 1, sizeof sig, f);
    fclose(f);
    s->seven = n >= 6 && !memcmp(sig, "7z\xbc\xaf\x27\x1c", 6);
    if (n < 7 || memcmp(sig, "Rar!\x1a\x07", 6) ||
        (sig[6] != 0 && !(n == 8 && sig[6] == 1 && !sig[7])))
        return 0;
    struct RAROpenArchiveDataEx a = {0};
    a.ArcName = (char *)path;
    a.OpenMode = (mode || s->password.length) ? RAR_OM_EXTRACT : RAR_OM_LIST;
    a.Callback = rarData;
    a.UserData = (long)s;
    s->handle = RAROpenArchiveEx(&a);
    return !s->handle || a.OpenResult || (a.Flags & ROADF_VOLUME) ? -1 : 1;
}
static int rarNext(RarStream *s) {
    memset(&s->header, 0, sizeof s->header);
    int r = RARReadHeaderEx(s->handle, &s->header);
    if (r)
        return r == ERAR_END_ARCHIVE ? 1 : -1;
    s->consumed = NO;
    s->output = NULL;
    s->remaining = ((uint64_t)s->header.UnpSizeHigh << 32) | s->header.UnpSize;
    return 0;
}
static int64_t rarDecode(RarStream *s, FILE *output) {
    if (s->consumed)
        return 0;
    s->consumed = YES;
    s->output = output;
    int64_t size = s->remaining;
    int r = RARProcessFile(s->handle, RAR_TEST, NULL, NULL);
    s->output = NULL;
    return r || s->remaining || s->failed ? -1 : size;
}
extern void fgWindowMode(int);
extern int fgNeedsHistory(void);
