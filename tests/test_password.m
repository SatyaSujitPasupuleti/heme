#define main hemeMain
#import "App.m"
#undef main
int main(int argc, const char **argv) {
    @autoreleasepool {
        setlocale(LC_ALL, "");
        int mode = atoi(argv[1]);
        NSMutableArray *src = [NSMutableArray arrayWithObject:[NSURL fileURLWithPath:@(argv[2])]];
        for (int i = 5; i < argc; i++)
            [src addObject:[NSURL fileURLWithPath:@(argv[i])]];
        assert([archiveName(@"my.files.zip", @"7z") isEqual:@"my.files.7z"]);
        assert([archiveName(@"Archive.7Z", @"zip") isEqual:@"Archive.zip"]);
        NSURL *dest = mode >= 2 ? [NSURL fileURLWithPath:@(argv[3])] : nil;
        NSMutableArray *rows = [NSMutableArray array];
        NSString *password = [@[ @"", @"demo-pass", @"wrong" ] objectAtIndex:atoi(argv[4])];
        NSString *err = processWindow(mode, src, dest, nil, rows, YES, password);
        if (err)
            NSLog(@"%@", err);
        else if (!mode)
            NSLog(@"%@", rows);
        return err == NeedsPassword ? 2 : err ? 1 : 0;
    }
}
