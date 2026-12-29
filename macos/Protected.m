static NSString *const NeedsPassword = @"This archive requires a password.";
static NSString *const UnlockFailed = @"Check the password and archive integrity.";
typedef bool (*ArchiveEmit)(uintptr_t, const char *, uint64_t, bool, const uint8_t *, size_t);
extern int heme_decode(const char *, const char *, bool, int, uintptr_t, ArchiveEmit);
extern bool heme_pack(const char **, size_t, const char *, const char *, bool);

static bool acceptEntry(uintptr_t handle, const char *raw, uint64_t size, bool dir,
                        const uint8_t *bytes, size_t length) {
    Job *j = (Job *)handle;
    if (!raw)
        return !j->file || fwrite(bytes, 1, length, j->file) == length;
    @autoreleasepool {
        if (rr_finish(handle))
            return false;
        if (!rr_safe((const uint8_t *)raw, strlen(raw)))
            return false;
        NSString *name = [NSString stringWithUTF8String:raw];
        if (!name)
            return false;
        if (dir && ![name hasSuffix:@"/"])
            name = [name stringByAppendingString:@"/"];
        if (!j->mode)
            [j->rows
                addObject:@[ name, dir ? @"Folder" : name.pathExtension.uppercaseString, @(size) ]];
        if (j->mode != 2)
            return true;
        BOOL selected = !j->chosen.count || [j->chosen containsObject:name];
        if (!selected)
            for (NSString *prefix in j->chosen)
                if ([prefix hasSuffix:@"/"] && [name hasPrefix:prefix]) {
                    selected = YES;
                    break;
                }
        if (!selected)
            return true;
        NSString *path = [j->dest stringByAppendingPathComponent:name];
        NSError *err = nil;
        if (![NSFileManager.defaultManager
                      createDirectoryAtPath:dir ? path : path.stringByDeletingLastPathComponent
                withIntermediateDirectories:YES
                                 attributes:nil
                                      error:&err]) {
            j->error = err.localizedDescription;
            return false;
        }
        if (!dir)
            j->file = fopen(path.fileSystemRepresentation, "wbx");
        return dir || j->file;
    }
}
static BOOL protectedPack(NSArray<NSURL *> *inputs, NSURL *out, NSString *password) {
    const char **paths = calloc(inputs.count, sizeof(*paths));
    if (!paths)
        return NO;
    for (NSUInteger i = 0; i < inputs.count; i++)
        paths[i] = inputs[i].fileSystemRepresentation;
    BOOL ok = heme_pack(paths, inputs.count, out.fileSystemRepresentation,
                        password.UTF8String ?: "", [out.pathExtension isEqual:@"7z"]);
    free(paths);
    return ok;
}
