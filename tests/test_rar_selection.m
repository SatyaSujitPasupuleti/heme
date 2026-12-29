// Exercise the same selection API as the table view without opening a window.
#define main heme_main
#import "App.m"
#undef main

int main(int argc, const char **argv) {
    @autoreleasepool {
        if (argc != 4)
            return 2;
        setlocale(LC_ALL, "");
        NSURL *src = [NSURL fileURLWithPath:@(argv[1])];
        NSURL *out = [NSURL fileURLWithPath:@(argv[2])];
        NSString *err = process(2, @[ src ], out, [NSSet setWithObject:@(argv[3])], nil);
        if (err)
            NSLog(@"%@", err);
        return err != nil;
    }
}
