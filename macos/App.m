#import "FastZip.m"
#import <Cocoa/Cocoa.h>
#import "engine.h"
// Public libarchive ABI (the macOS SDK ships the library without headers).
typedef struct archive A;
typedef struct archive_entry E;
A *archive_read_new(void), *archive_write_new(void);
int archive_read_support_filter_all(A *), archive_read_support_format_all(A *),
    archive_read_open_filename(A *, const char *, size_t), archive_read_next_header(A *, E **),
    archive_read_free(A *), archive_write_set_format_zip(A *),
    archive_write_open_filename(A *, const char *), archive_write_header(A *, E *),
    archive_write_finish_entry(A *), archive_write_close(A *), archive_write_free(A *);
const char *archive_entry_pathname(E *), *archive_entry_hardlink(E *), *archive_error_string(A *);
int archive_entry_is_encrypted(E *);
int64_t archive_entry_size(E *);
mode_t archive_entry_filetype(E *);
ssize_t archive_read_data(A *, void *, size_t), archive_write_data(A *, const void *, size_t);
E *archive_entry_new(void);
void archive_entry_free(E *), archive_entry_set_pathname(E *, const char *),
    archive_entry_set_size(E *, int64_t), archive_entry_set_filetype(E *, mode_t),
    archive_entry_set_perm(E *, mode_t);

#import "RarReader.m"
typedef struct {
    RarStream *rar;
    void *buffer;
    A *a;
    E *e;
    FILE *file;
    int mode;
    BOOL locked;
    __strong NSString *dest, *name, *error;
    __strong NSMutableArray *rows;
    __strong NSEnumerator *sources;
    __strong NSDirectoryEnumerator *walk;
    __strong NSURL *root, *item;
    __strong NSSet *chosen;
} Job;
#define J Job *j = (Job *)handle
int rr_next(uint64_t handle) {
    J;
    @autoreleasepool {
        if (j->mode != 3) {
            if (j->rar) {
                int r = rarNext(j->rar);
                if (!r && (j->rar->header.Flags & RHDF_ENCRYPTED) && !j->rar->password.length) {
                    j->locked = YES;
                    return -1;
                }
                return r;
            }
            int r = archive_read_next_header(j->a, &j->e);
            if (!r && archive_entry_is_encrypted(j->e) > 0) {
                j->locked = YES;
                return -1;
            }
            return r == 1 ? 1 : r == 0 ? 0 : -1;
        }
        if (j->error)
            return -1;
        j->item = j->walk.nextObject;
        if (!j->item) {
            j->root = j->item = j->sources.nextObject;
            j->walk = nil;
            if (!j->root)
                return 1;
        }
        return 0;
    }
}
int rr_begin(uint64_t handle) {
    J;
    @autoreleasepool {
        NSFileManager *fm = NSFileManager.defaultManager;
        if (j->mode == 3) {
            NSString *p = j->item.path;
            NSDictionary *attr = [fm attributesOfItemAtPath:p error:nil];
            BOOL dir = [attr.fileType isEqual:NSFileTypeDirectory];
            if (!dir && ![attr.fileType isEqual:NSFileTypeRegular]) {
                j->error = @"Only regular files and folders can be packed.";
                return -1;
            }
            if (dir && j->item == j->root)
                j->walk = [fm enumeratorAtURL:j->root
                    includingPropertiesForKeys:nil
                                       options:0
                                  errorHandler:^BOOL(NSURL *u, NSError *err) {
                                      j->error = err.localizedDescription;
                                      return NO;
                                  }];
            NSString *name = j->root.lastPathComponent;
            if (j->item != j->root) {
                NSUInteger depth = j->walk.level;
                NSArray *parts = p.pathComponents;
                if (!depth || depth >= parts.count)
                    return -1;
                NSString *relative = [NSString
                    pathWithComponents:[parts subarrayWithRange:NSMakeRange(parts.count - depth,
                                                                            depth)]];
                name = [name stringByAppendingPathComponent:relative];
            }
            if (!rr_safe((const uint8_t *)name.UTF8String, strlen(name.UTF8String)))
                return -1;
            E *e = archive_entry_new();
            archive_entry_set_pathname(e, name.fileSystemRepresentation);
            archive_entry_set_filetype(e, dir ? S_IFDIR : S_IFREG);
            archive_entry_set_perm(e, dir ? 0755 : 0644);
            archive_entry_set_size(e, dir ? 0 : attr.fileSize);
            int r = archive_write_header(j->a, e);
            archive_entry_free(e);
            if (r)
                return -1;
            if (!dir && !(j->file = fopen(p.fileSystemRepresentation, "rb")))
                return -1;
            return 1;
        }
        RarStream *s = j->rar;
        BOOL dir;
        int64_t size;
        if (s) {
            struct RARHeaderDataEx *h = &s->header;
            size_t n = wcslen(h->FileNameW);
            if (!n || n >= 1023 || s->remaining > INT64_MAX)
                return -1;
            j->name = [[NSString alloc] initWithBytes:h->FileNameW
                                               length:n * sizeof(wchar_t)
                                             encoding:NSUTF32LittleEndianStringEncoding];
            if (!j->name)
                return -1;
            dir = (h->Flags & RHDF_DIRECTORY) != 0;
            if (dir && ![j->name hasSuffix:@"/"])
                j->name = [j->name stringByAppendingString:@"/"];
            size = s->remaining;
            if (j->mode || s->password.length) {
                if (h->Flags & (RHDF_SPLITBEFORE | RHDF_SPLITAFTER) || h->RedirType ||
                    (h->HostOS == 3 && (h->FileAttr & S_IFMT) &&
                     (h->FileAttr & S_IFMT) != (dir ? S_IFDIR : S_IFREG)) ||
                    (dir && size))
                    return -1;
                if (!rr_fits(s->total, s->remaining)) {
                    j->error = @"RAR output exceeds 64 GiB.";
                    return -1;
                }
                s->total += size;
            }
        } else {
            const char *raw = archive_entry_pathname(j->e);
            if (!raw || !(j->name = @(raw)))
                return -1;
            dir = archive_entry_filetype(j->e) == S_IFDIR;
            size = archive_entry_size(j->e);
        }
        if (!j->mode) {
            [j->rows addObject:@[
                j->name, dir ? @"Folder" : j->name.pathExtension.uppercaseString, @(size)
            ]];
            if (s && s->password.length)
                return rarDecode(s, NULL) < 0 ? -1 : 0;
            return s && RARProcessFile(s->handle, RAR_SKIP, NULL, NULL) ? -1 : 0;
        }
        if (j->mode == 1)
            return 1;
        // Prior unselected members still feed the solid dictionary.
        if (j->chosen.count && ![j->chosen containsObject:j->name]) {
            BOOL match = NO;
            for (NSString *dirName in j->chosen)
                if ([dirName hasSuffix:@"/"] && [j->name hasPrefix:dirName]) {
                    match = YES;
                    break;
                }
            if (!match)
                return s ? 1 : 0;
        }
        const char *raw = j->name.UTF8String;
        if (!raw || !rr_safe((const uint8_t *)raw, strlen(raw)) ||
            (!s &&
             (archive_entry_hardlink(j->e) || (!dir && archive_entry_filetype(j->e) != S_IFREG)))) {
            j->error = @"Unsafe path or unsupported link.";
            return -1;
        }
        NSString *p = [j->dest stringByAppendingPathComponent:j->name];
        NSError *err = nil;
        if (![fm createDirectoryAtPath:dir ? p : p.stringByDeletingLastPathComponent
                withIntermediateDirectories:YES
                                 attributes:nil
                                      error:&err]) {
            j->error = err.localizedDescription;
            return -1;
        }
        if (dir)
            return s ? 1 : 0;
        j->file = fopen(p.fileSystemRepresentation, "wbx");
        if (!j->file) {
            j->error = @(strerror(errno));
            return -1;
        }
        if (s && size >= 1048576) {
            setvbuf(j->file, NULL, _IONBF, 0);
            fstore_t space = {
                .fst_flags = F_ALLOCATEALL, .fst_posmode = F_PEOFPOSMODE, .fst_length = size};
            (void)fcntl(fileno(j->file), F_PREALLOCATE, &space);
        }
        return 1;
    }
}
int64_t rr_chunk(uint64_t handle, size_t len) {
    void *buf = ((Job *)handle)->buffer;
    J;
    if (j->mode == 3) {
        if (!j->file)
            return 0;
        ssize_t n = fread(buf, 1, len, j->file);
        if (ferror(j->file) || (n && archive_write_data(j->a, buf, n) != n))
            return -1;
        return n;
    }
    if (j->rar)
        return rarDecode(j->rar, j->file);
    ssize_t n = archive_read_data(j->a, buf, len);
    if (n > 0 && j->file && fwrite(buf, 1, n, j->file) != n)
        return -1;
    return n;
}
int rr_finish(uint64_t handle) {
    J;
    if (j->file) {
        int r = fclose(j->file);
        j->file = NULL;
        if (r)
            return -1;
    }
    return j->mode == 3 ? archive_write_finish_entry(j->a) : 0;
}
#import "Protected.m"
static NSString *processWindow(int mode, NSArray *inputs, NSURL *output, NSSet *chosen,
                               NSMutableArray *rows, BOOL compact, NSString *password) {
    NSFileManager *fm = NSFileManager.defaultManager;
    NSURL *stage =
        [output.URLByDeletingLastPathComponent URLByAppendingPathComponent:NSUUID.UUID.UUIDString];
    NSError *err = nil;
    if (output && ![fm createDirectoryAtURL:stage
                      withIntermediateDirectories:NO
                                       attributes:@{
                                           NSFilePosixPermissions : @0700
                                       }
                                            error:&err])
        return err.localizedDescription;
    BOOL seven = mode == 3 && [output.pathExtension.lowercaseString isEqual:@"7z"];
    NSURL *tmp = mode == 3
                     ? [stage URLByAppendingPathComponent:seven ? @"archive.7z" : @"archive.zip"]
                     : stage;
    int fast = 0;
    switch (rr_route(mode, seven, password.length != 0, inputs.count, chosen.count)) {
    case 1:
        fast = protectedPack(inputs, tmp, password) ? 1 : -1;
        break;
    case 2:
        fast = pack(inputs.firstObject, tmp);
        break;
    case 3:
        fast = unpack(inputs.firstObject, tmp);
        break;
    }
    Job j = {0};
    if (fast < 0)
        j.error = @"Archive operation failed. Check file integrity, names and available space.";
    if (!fast) {
        j.mode = mode;
        j.dest = tmp.path;
        j.sources = inputs.objectEnumerator;
        j.rows = rows;
        j.chosen = chosen;
        int r;
        RarStream stream = {0};
        stream.password = password;
        int rar = mode == 3 ? 0 : rarOpen(&stream, inputs.firstObject, mode);
        int decoded = 0;
        if (rr_use_bridge(mode, rar, stream.seven, password.length != 0)) {
            decoded = heme_decode([inputs.firstObject fileSystemRepresentation],
                                  password.UTF8String ?: "", stream.seven, mode, (uintptr_t)&j,
                                  acceptEntry);
            if (rr_finish((uintptr_t)&j))
                decoded = -1;
        }
        if (decoded) {
            if (decoded == 2)
                j.error = NeedsPassword;
            else if (decoded < 0 && !j.error)
                j.error = password.length ? UnlockFailed : @"Unable to read this archive.";
        } else if (rar) {
            j.rar = &stream;
            fgWindowMode(compact && mode != 0);
            r = rar > 0 ? rr_run((uint64_t)&j, mode) : -1;
            if (stream.handle && RARCloseArchive(stream.handle))
                r = -1;
            if (j.file)
                fclose(j.file);
            BOOL retry = fgNeedsHistory();
            fgWindowMode(0);
            if (retry && compact) {
                if (output && ![fm removeItemAtURL:stage error:&err])
                    return err.localizedDescription;
                return processWindow(mode, inputs, output, chosen, rows, NO, password);
            }
            if (stream.needsPassword || j.locked)
                j.error = NeedsPassword;
            if (r != 1 && !j.error && password.length)
                j.error = UnlockFailed;
            if (r != 1 && !j.error)
                j.error = @"RAR read failed. Check integrity, entry limits, encryption and volume "
                          @"support.";
        } else {
            if (mode == 3) {
                j.a = archive_write_new();
                archive_write_set_format_zip(j.a);
                r = archive_write_open_filename(j.a, tmp.fileSystemRepresentation);
            } else {
                j.a = archive_read_new();
                archive_read_support_filter_all(j.a);
                archive_read_support_format_all(j.a);
                r = archive_read_open_filename(j.a, [inputs.firstObject fileSystemRepresentation],
                                               65536);
            }
            j.buffer = malloc(1048576);
            if (!r && j.buffer)
                r = rr_run((uint64_t)&j, mode);
            free(j.buffer);
            if (j.file)
                fclose(j.file);
            if (mode == 3 && archive_write_close(j.a))
                r = -1;
            if (j.locked)
                j.error = NeedsPassword;
            if (r != 1 && !j.error) {
                const char *msg = archive_error_string(j.a);
                j.error = r == -2 ? @"Limit reached (500,000 entries or 64 GiB)."
                          : msg   ? @(msg)
                                  : @"Archive operation failed. Check paths, permissions and "
                                  @"available space.";
            }
            if (mode == 3)
                archive_write_free(j.a);
            else
                archive_read_free(j.a);
        }
    }
    if (output) {
        if (!j.error && ![fm moveItemAtURL:tmp toURL:output error:&err])
            j.error = err.localizedDescription;
        if (j.error || mode == 3)
            [fm removeItemAtURL:stage error:nil];
    }
    return j.error;
}

static NSString *process(int mode, NSArray *inputs, NSURL *output, NSSet *chosen,
                         NSMutableArray *rows) {
    return processWindow(mode, inputs, output, chosen, rows, YES, nil);
}

// A quiet backing for the sidebar material, including reduced transparency.
@interface HemeRail : NSView
@end
@implementation HemeRail
- (void)drawRect:(NSRect)dirty {
    BOOL dark = [[self.effectiveAppearance
        bestMatchFromAppearancesWithNames:@[ NSAppearanceNameAqua, NSAppearanceNameDarkAqua ]]
        isEqual:NSAppearanceNameDarkAqua];
    NSColor *tone = dark ? NSColor.whiteColor : NSColor.blackColor;
    NSBezierPath *shape = [NSBezierPath bezierPathWithRoundedRect:NSInsetRect(self.bounds, 0.5, 0.5)
                                                          xRadius:21
                                                          yRadius:21];
    [shape addClip];
    NSGradient *wash = [[NSGradient alloc] initWithColors:@[
        [tone colorWithAlphaComponent:dark ? 0.055 : 0.045],
        [tone colorWithAlphaComponent:dark ? 0.085 : 0.055],
        [NSColor.systemPinkColor colorWithAlphaComponent:dark ? 0.16 : 0.095]
    ]];
    [wash drawInRect:self.bounds angle:78];
    [[tone colorWithAlphaComponent:0.08] setStroke];
    [shape stroke];
}
@end

#import "Passwords.m"
static NSString *archiveName(NSString *name, NSString *ext) {
    NSString *old = name.pathExtension.lowercaseString;
    if ([old isEqual:ext])
        return name;
    if ([old isEqual:@"zip"] || [old isEqual:@"7z"])
        name = name.stringByDeletingPathExtension;
    return [(name.length ? name : @"Archive") stringByAppendingPathExtension:ext];
}

@interface App : NSObject <NSApplicationDelegate, NSTableViewDataSource, NSTableViewDelegate,
                           NSSearchFieldDelegate> {
    NSWindow *window;
    NSTableView *table;
    NSTextField *heading, *status, *hint;
    NSSearchField *search;
    NSProgressIndicator *spin;
    NSArray *all, *shown, *buttons;
    NSURL *current;
    BOOL busy;
    NSString *sessionPassword, *savedKey;
    NSButton *more;
    __weak NSSavePanel *creationPanel;
}
@end
@implementation App
- (BOOL)applicationShouldTerminateAfterLastWindowClosed:(NSApplication *)sender {
    return YES;
}
- (void)applicationDidFinishLaunching:(NSNotification *)note {
    NSMenu *menu = [NSMenu new];
    NSMenu *app = [NSMenu new];
    NSMenuItem *top = [NSMenuItem new];
    [menu addItem:top];
    top.submenu = app;
    [app addItemWithTitle:@"About Heme"
                   action:@selector(orderFrontStandardAboutPanel:)
            keyEquivalent:@""];
    [app addItem:NSMenuItem.separatorItem];
    [app addItemWithTitle:@"Quit Heme" action:@selector(terminate:) keyEquivalent:@"q"];
    NSMenu *edit = [NSMenu new];
    [menu addItemWithTitle:@"Edit" action:nil keyEquivalent:@""].submenu = edit;
    [edit addItemWithTitle:@"Copy" action:@selector(copy:) keyEquivalent:@"c"];
    [edit addItemWithTitle:@"Paste" action:@selector(paste:) keyEquivalent:@"v"];
    [edit addItemWithTitle:@"Select All" action:@selector(selectAll:) keyEquivalent:@"a"];
    NSApp.mainMenu = menu;
    window = [[NSWindow alloc] initWithContentRect:NSMakeRect(0, 0, 940, 574)
                                         styleMask:15 | NSWindowStyleMaskFullSizeContentView
                                           backing:NSBackingStoreBuffered
                                             defer:NO];
    window.title = @"Heme";
    window.titleVisibility = NSWindowTitleHidden;
    window.minSize = NSMakeSize(790, 440);
    window.releasedWhenClosed = NO;
    window.titlebarAppearsTransparent = YES;
    window.backgroundColor = NSColor.controlBackgroundColor;
    NSView *v = window.contentView;
    NSRect rail = NSMakeRect(10, 10, 186, 530);
    NSView *sidebar = [[HemeRail alloc] initWithFrame:NSMakeRect(0, 0, 186, 530)];
    sidebar.autoresizingMask = NSViewWidthSizable | NSViewHeightSizable;
    Class glassClass = NSClassFromString(@"NSGlassEffectView");
    if (glassClass && [glassClass instancesRespondToSelector:@selector(setContentView:)]) {
        NSView *glass = [[glassClass alloc] initWithFrame:rail];
        if ([glass respondsToSelector:@selector(setCornerRadius:)])
            [glass setValue:@21 forKey:@"cornerRadius"];
        glass.autoresizingMask = NSViewHeightSizable;
        [glass setValue:sidebar forKey:@"contentView"];
        [v addSubview:glass];
    } else {
        NSVisualEffectView *blur = [[NSVisualEffectView alloc] initWithFrame:rail];
        blur.material = NSVisualEffectMaterialSidebar;
        blur.autoresizingMask = NSViewHeightSizable;
        blur.wantsLayer = YES;
        blur.layer.cornerRadius = 18;
        blur.layer.masksToBounds = YES;
        [blur addSubview:sidebar];
        [v addSubview:blur];
    }
    NSView *panel = [[NSView alloc] initWithFrame:NSMakeRect(212, 45, 712, 450)];
    panel.autoresizingMask = NSViewWidthSizable | NSViewHeightSizable;
    [v addSubview:panel];
    NSColor *crimson =
        [NSColor colorWithName:@"Heme Crimson"
               dynamicProvider:^NSColor *(NSAppearance *appearance) {
                   BOOL dark = [[appearance bestMatchFromAppearancesWithNames:@[
                       NSAppearanceNameAqua, NSAppearanceNameDarkAqua
                   ]] isEqual:NSAppearanceNameDarkAqua];
                   return dark ? [NSColor colorWithSRGBRed:1 green:0.38 blue:0.46 alpha:1]
                               : [NSColor colorWithSRGBRed:0.74 green:0.07 blue:0.20 alpha:1];
               }];
    NSTextField *brand = [NSTextField labelWithString:@"Heme"];
    brand.font = [NSFont systemFontOfSize:23 weight:NSFontWeightBold];
    brand.frame = NSMakeRect(47, 462, 122, 32);
    brand.autoresizingMask = NSViewMinYMargin;
    [sidebar addSubview:brand];
    NSImageView *drop = [NSImageView
        imageViewWithImage:
            [[NSImage imageWithSystemSymbolName:@"drop.fill" accessibilityDescription:nil]
                imageWithSymbolConfiguration:[NSImageSymbolConfiguration
                                                 configurationWithPointSize:25
                                                                     weight:NSFontWeightMedium]]];
    drop.frame = NSMakeRect(16, 464, 28, 32);
    drop.contentTintColor = crimson;
    drop.autoresizingMask = NSViewMinYMargin;
    [sidebar addSubview:drop];
    NSTextField *tagline = [NSTextField labelWithString:@"Built for Blood"];
    tagline.font = [NSFont systemFontOfSize:12 weight:NSFontWeightMedium];
    tagline.textColor = NSColor.secondaryLabelColor;
    tagline.frame = NSMakeRect(19, 19, 148, 18);
    [sidebar addSubview:tagline];
    NSMutableArray *bar = [NSMutableArray new];
    NSArray *labels = @[ @"Open Archive", @"New Archive", @"Extract All" ];
    NSArray *icons = @[ @"folder", @"plus.square", @"arrow.down.to.line" ];
    for (int i = 0; i < 3; i++) {
        NSImage *icon = [[NSImage imageWithSystemSymbolName:icons[i] accessibilityDescription:nil]
            imageWithSymbolConfiguration:[NSImageSymbolConfiguration
                                             configurationWithPointSize:15
                                                                 weight:NSFontWeightMedium]];
        NSButton *b = [NSButton buttonWithTitle:labels[i]
                                          image:icon
                                         target:self
                                         action:@selector(act:)];
        b.tag = i;
        b.enabled = i < 2;
        b.font = [NSFont systemFontOfSize:14 weight:NSFontWeightMedium];
        if (i == 2) {
            b.frame = NSMakeRect(782, 510, 136, 36);
            b.autoresizingMask = NSViewMinXMargin | NSViewMinYMargin;
            b.bezelStyle = NSBezelStyleRounded;
            b.controlSize = NSControlSizeLarge;
            b.keyEquivalent = @"\r";
            b.bezelColor = [NSColor colorWithSRGBRed:0.78 green:0.09 blue:0.23 alpha:1];
            b.contentTintColor = NSColor.whiteColor;
            [v addSubview:b];
        } else {
            b.frame = NSMakeRect(16, 407 - i * 41, 158, 36);
            b.autoresizingMask = NSViewMinYMargin;
            b.bordered = NO;
            b.alignment = NSTextAlignmentLeft;
            b.title = [@"  " stringByAppendingString:labels[i]];
            b.keyEquivalent = @[ @"o", @"n" ][i];
            [sidebar addSubview:b];
        }
        [bar addObject:b];
    }
    buttons = bar;
    more = [NSButton buttonWithImage:[NSImage imageWithSystemSymbolName:@"ellipsis.circle"
                                               accessibilityDescription:@"More actions"]
                              target:self
                              action:@selector(showMore:)];
    more.frame = NSMakeRect(140, 462, 32, 32);
    more.autoresizingMask = NSViewMinYMargin;
    more.bordered = NO;
    more.toolTip = @"More actions";
    [sidebar addSubview:more];
    search = [[NSSearchField alloc] initWithFrame:NSMakeRect(570, 513, 197, 30)];
    search.placeholderString = @"Search archive";
    search.delegate = self;
    search.autoresizingMask = NSViewMinXMargin | NSViewMinYMargin;
    [v addSubview:search];
    heading = [NSTextField labelWithString:@"Archives"];
    heading.font = [NSFont systemFontOfSize:21 weight:NSFontWeightSemibold];
    heading.lineBreakMode = NSLineBreakByTruncatingMiddle;
    heading.frame = NSMakeRect(229, 511, 322, 32);
    heading.autoresizingMask = NSViewWidthSizable | NSViewMinYMargin;
    [v addSubview:heading];
    NSScrollView *scroll = [[NSScrollView alloc] initWithFrame:panel.bounds];
    scroll.autoresizingMask = NSViewWidthSizable | NSViewHeightSizable;
    scroll.hasVerticalScroller = YES;
    table = [NSTableView new];
    table.rowHeight = 39;
    table.usesAlternatingRowBackgroundColors = NO;
    table.backgroundColor = NSColor.controlBackgroundColor;
    scroll.drawsBackground = YES;
    table.style = NSTableViewStyleInset;
    table.intercellSpacing = NSMakeSize(12, 3);
    table.usesAutomaticRowHeights = NO;
    table.allowsMultipleSelection = YES;
    for (NSString *s in @[ @"Path", @"Type", @"Size" ]) {
        NSTableColumn *col = [[NSTableColumn alloc] initWithIdentifier:s];
        col.title = [s isEqual:@"Path"] ? @"Name" : s;
        if ([s isEqual:@"Size"])
            col.headerCell.alignment = NSTextAlignmentRight;
        col.width = [s isEqual:@"Path"] ? 420 : 116;
        [table addTableColumn:col];
    }
    table.columnAutoresizingStyle = NSTableViewFirstColumnOnlyAutoresizingStyle;
    table.dataSource = self;
    table.delegate = self;
    scroll.documentView = table;
    [panel addSubview:scroll];
    hint = [NSTextField
        labelWithString:@"Open an archive to browse its files, or create a new archive."];
    hint.frame = NSMakeRect(0, 180, 712, 30);
    hint.alignment = NSTextAlignmentCenter;
    hint.font = [NSFont systemFontOfSize:16 weight:NSFontWeightMedium];
    hint.textColor = NSColor.secondaryLabelColor;
    hint.autoresizingMask = NSViewWidthSizable | NSViewMinYMargin | NSViewMaxYMargin;
    [panel addSubview:hint];
    NSImageView *mark =
        [NSImageView imageViewWithImage:[NSImage imageWithSystemSymbolName:@"archivebox.fill"
                                                  accessibilityDescription:@"Archive"]];
    mark.frame = NSMakeRect(323, 228, 66, 66);
    mark.imageScaling = NSImageScaleProportionallyUpOrDown;
    mark.contentTintColor = crimson;
    mark.autoresizingMask =
        NSViewMinXMargin | NSViewMaxXMargin | NSViewMinYMargin | NSViewMaxYMargin;
    mark.tag = 77;
    [panel addSubview:mark];
    status = [NSTextField labelWithString:@"ZIP   /   RAR   /   7Z   /   TAR"];
    status.frame = NSMakeRect(229, 12, 620, 20);
    status.font = [NSFont systemFontOfSize:12];
    status.autoresizingMask = NSViewWidthSizable;
    status.textColor = NSColor.secondaryLabelColor;
    [v addSubview:status];
    spin = [[NSProgressIndicator alloc] initWithFrame:NSMakeRect(890, 12, 20, 20)];
    spin.style = NSProgressIndicatorStyleSpinning;
    spin.displayedWhenStopped = NO;
    spin.autoresizingMask = NSViewMinXMargin;
    [v addSubview:spin];
    [window setInitialFirstResponder:table];
    [window center];
    [window makeKeyAndOrderFront:nil];
    [NSApp activateIgnoringOtherApps:YES];
}
- (NSInteger)numberOfRowsInTableView:(NSTableView *)tv {
    return shown.count;
}
- (NSView *)tableView:(NSTableView *)tv viewForTableColumn:(NSTableColumn *)col row:(NSInteger)i {
    NSArray *row = shown[i];
    BOOL name = [col.identifier isEqual:@"Path"], size = [col.identifier isEqual:@"Size"],
         folder = [row[1] isEqual:@"Folder"];
    NSTableCellView *cell = [tv makeViewWithIdentifier:col.identifier owner:self];
    if (!cell) {
        cell = [[NSTableCellView alloc] initWithFrame:NSMakeRect(0, 0, col.width, 39)];
        cell.identifier = col.identifier;
        CGFloat inset = name ? 33 : 0;
        NSTextField *text = [NSTextField labelWithString:@""];
        text.frame = NSMakeRect(inset, 10, col.width - inset - 3, 19);
        text.autoresizingMask = NSViewWidthSizable;
        text.font = [NSFont systemFontOfSize:name ? 14 : 13
                                      weight:name ? NSFontWeightMedium : NSFontWeightRegular];
        text.textColor = name ? NSColor.labelColor : NSColor.secondaryLabelColor;
        text.lineBreakMode = NSLineBreakByTruncatingMiddle;
        if (size)
            text.alignment = NSTextAlignmentRight;
        [cell addSubview:text];
        cell.textField = text;
        if (name) {
            NSImageView *image = [[NSImageView alloc] initWithFrame:NSMakeRect(1, 8, 23, 23)];
            [cell addSubview:image];
            cell.imageView = image;
        }
    }
    if (name) {
        NSString *path = row[0];
        cell.textField.stringValue = path;
        cell.toolTip = path;
        static NSDictionary *symbols;
        static dispatch_once_t once;
        dispatch_once(&once, ^{
            symbols = @{
                @"pdf" : @[ @"doc.richtext.fill", NSColor.systemRedColor ],
                @"jpg" : @[ @"photo.fill", NSColor.systemTealColor ],
                @"png" : @[ @"photo.fill", NSColor.systemTealColor ],
                @"mov" : @[ @"film.fill", NSColor.systemPurpleColor ],
                @"mp4" : @[ @"film.fill", NSColor.systemPurpleColor ],
                @"7z" : @[ @"archivebox.fill", NSColor.systemOrangeColor ],
                @"zip" : @[ @"archivebox.fill", NSColor.systemOrangeColor ],
                @"rar" : @[ @"archivebox.fill", NSColor.systemOrangeColor ],
                @"csv" : @[ @"tablecells.fill", NSColor.systemGreenColor ],
                @"wav" : @[ @"waveform", NSColor.systemPinkColor ]
            };
        });
        NSArray *style=folder?@[@"folder.fill",NSColor.systemBlueColor]:symbols[path.pathExtension.lowercaseString]?:@[@"doc.text.fill",NSColor.systemGrayColor];
        cell.imageView.image = [[NSImage imageWithSystemSymbolName:style[0]
                                          accessibilityDescription:nil]
            imageWithSymbolConfiguration:[NSImageSymbolConfiguration
                                             configurationWithPointSize:18
                                                                 weight:NSFontWeightRegular]];
        cell.imageView.contentTintColor = style[1];
    } else if (size)
        cell.textField.stringValue =
            folder ? @"—"
                   : [NSByteCountFormatter stringFromByteCount:[row[2] longLongValue]
                                                    countStyle:NSByteCountFormatterCountStyleFile];
    else
        cell.textField.stringValue = [row[1] length] ? row[1] : @"File";
    return cell;
}
- (void)tableViewSelectionDidChange:(NSNotification *)note {
    if (busy || !current)
        return;
    NSInteger n = table.numberOfSelectedRows;
    [buttons[2] setTitle:n ? @"Extract" : @"Extract All"];
    NSString *count =
        shown.count == all.count
            ? [NSString stringWithFormat:@"%lu %@", all.count, all.count == 1 ? @"item" : @"items"]
            : [NSString stringWithFormat:@"%lu of %lu items", shown.count, all.count];
    status.stringValue = n ? [NSString stringWithFormat:@"%@   ·   %ld selected", count, n]
                           : [NSString stringWithFormat:@"%@   ·   %@ archive", count,
                                                        current.pathExtension.uppercaseString];
}
- (void)controlTextDidChange:(NSNotification *)n {
    NSString *q = search.stringValue;
    shown = q.length ? [all filteredArrayUsingPredicate:[NSPredicate predicateWithBlock:^BOOL(
                                                                         NSArray *entry,
                                                                         NSDictionary *bindings) {
                                return [entry[0] localizedStandardContainsString:q];
                            }]]
                     : all;
    [table deselectAll:nil];
    [table reloadData];
    hint.hidden = shown.count > 0;
    [hint.superview viewWithTag:77].hidden = hint.hidden;
    if (current)
        hint.stringValue = q.length ? @"No matching entries" : @"Empty archive";
    [self tableViewSelectionDidChange:[NSNotification notificationWithName:@"Refresh" object:self]];
}
- (void)showMore:(NSButton *)sender {
    NSMenu *menu = [NSMenu new];
    menu.autoenablesItems = NO;
    NSMenuItem *verify = [menu addItemWithTitle:@"Verify Archive"
                                         action:@selector(act:)
                                  keyEquivalent:@""];
    verify.target = self;
    verify.tag = 3;
    verify.enabled = current && !busy;
    verify.image = [NSImage imageWithSystemSymbolName:@"checkmark.shield"
                             accessibilityDescription:nil];
    if (sessionPassword) {
        [menu addItem:NSMenuItem.separatorItem];
        if (savedKey)
            [menu addItemWithTitle:@"Forget Saved Password"
                            action:@selector(forget:)
                     keyEquivalent:@""]
                .target = self;
        [menu addItemWithTitle:@"Lock Archive" action:@selector(lockArchive:) keyEquivalent:@""]
            .target = self;
    }
    [menu popUpMenuPositioningItem:nil atLocation:NSMakePoint(0, -3) inView:sender];
}
- (void)forget:(id)sender {
    if (!savedKey || busy)
        return;
    OSStatus code = SecItemDelete((__bridge CFDictionaryRef)keyQuery(savedKey));
    if (!code || code == errSecItemNotFound) {
        savedKey = nil;
        status.stringValue = @"Saved password removed.";
    } else
        status.stringValue = @"Could not remove the saved password.";
}
- (void)lockArchive:(id)sender {
    if (busy)
        return;
    current = nil;
    all = nil;
    shown = nil;
    sessionPassword = nil;
    savedKey = nil;
    heading.stringValue = @"Archives";
    search.stringValue = @"";
    hint.stringValue = @"Open an archive to browse its files, or create a new archive.";
    [self controlTextDidChange:[NSNotification notificationWithName:@"Refresh" object:self]];
    [buttons[2] setEnabled:NO];
    status.stringValue = @"Archive locked.";
}
- (void)formatChanged:(NSPopUpButton *)picker {
    creationPanel.nameFieldStringValue =
        archiveName(creationPanel.nameFieldStringValue, picker.titleOfSelectedItem.lowercaseString);
}
- (void)act:(id)sender {
    if (busy)
        return;
    NSInteger tag = [sender tag];
    if (tag < 0 || tag > 3 || (tag >= 2 && !current))
        return;
    int mode = (int[]){0, 3, 2, 1}[tag];
    HemeSecret *creation = nil;
    NSArray *inputs = current ? @[ current ] : @[];
    NSURL *out = nil;
    NSMutableSet *selected = [NSMutableSet new];
    if (mode == 0 || mode == 3) {
        NSOpenPanel *p = NSOpenPanel.openPanel;
        p.allowsMultipleSelection = p.canChooseDirectories = mode == 3;
        p.prompt = mode ? @"Add to Archive" : @"Open";
        if ([p runModal] != NSModalResponseOK)
            return;
        inputs = p.URLs;
    }
    if (mode == 3) {
        NSSavePanel *p = NSSavePanel.savePanel;
        p.title = @"New Archive";
        p.prompt = @"Create";
        p.nameFieldStringValue = @"Archive.zip";
        NSView *options = [[NSView alloc] initWithFrame:NSMakeRect(0, 0, 252, 66)];
        NSTextField *label = [NSTextField labelWithString:@"Format"];
        label.frame = NSMakeRect(4, 38, 65, 20);
        [options addSubview:label];
        NSPopUpButton *format = [[NSPopUpButton alloc] initWithFrame:NSMakeRect(70, 34, 176, 28)
                                                           pullsDown:NO];
        [format addItemsWithTitles:@[ @"ZIP", @"7Z" ]];
        format.accessibilityLabel = @"Archive format";
        format.target = self;
        format.action = @selector(formatChanged:);
        [options addSubview:format];
        NSButton *protect = [NSButton checkboxWithTitle:@"Protect with password"
                                                 target:nil
                                                 action:nil];
        protect.frame = NSMakeRect(4, 5, 242, 22);
        [options addSubview:protect];
        p.accessoryView = options;
        creationPanel = p;
        NSModalResponse response = [p runModal];
        creationPanel = nil;
        if (response != NSModalResponseOK)
            return;
        NSString *filename =
            archiveName(p.URL.lastPathComponent, format.titleOfSelectedItem.lowercaseString);
        out = [p.URL.URLByDeletingLastPathComponent URLByAppendingPathComponent:filename];
        if (protect.state == NSControlStateValueOn) {
            creation = askPassword(out, YES, NO, nil);
            if (!creation)
                return;
        }
        NSMutableSet *names = [NSMutableSet new];
        for (NSURL *u in inputs) {
            if ([out.path.stringByResolvingSymlinksInPath
                    hasPrefix:[u.path.stringByResolvingSymlinksInPath
                                  stringByAppendingString:@"/"]] ||
                [names containsObject:u.lastPathComponent.lowercaseString]) {
                status.stringValue =
                    @"Choose unique input names and save outside the source folders.";
                return;
            }
            [names addObject:u.lastPathComponent.lowercaseString];
        }
    }
    if (mode == 2) {
        NSOpenPanel *p = NSOpenPanel.openPanel;
        p.canChooseFiles = NO;
        p.canChooseDirectories = YES;
        p.prompt = @"Extract here";
        if ([p runModal] != NSModalResponseOK)
            return;
        out = [p.URL
            URLByAppendingPathComponent:[current.lastPathComponent.stringByDeletingPathExtension
                                            stringByAppendingString:@" extracted"]];
        [table.selectedRowIndexes enumerateIndexesUsingBlock:^(NSUInteger i, BOOL *stop) {
            [selected addObject:shown[i][0]];
        }];
    }
    if (out && [NSFileManager.defaultManager fileExistsAtPath:out.path]) {
        status.stringValue = @"Destination exists. Choose a different name or location.";
        return;
    }
    NSString *existing = (mode == 1 || mode == 2) ? sessionPassword : nil;
    busy = YES;
    more.enabled = NO;
    for (NSButton *b in buttons)
        b.enabled = NO;
    [spin startAnimation:nil];
    status.stringValue = @[ @"Reading…", @"Verifying…", @"Extracting…", @"Compressing…" ][mode];
    dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{
        @autoreleasepool {
            NSMutableArray *rows = [NSMutableArray new];
            NSString *password = creation.text ?: existing;
            NSString *key = nil, *warning = nil;
            BOOL remember = creation.remember, stored = NO;
            NSString *error = processWindow(mode, inputs, out, selected, rows, YES, password);
            if (!error && mode == 3)
                error = processWindow(0, @[ out ], nil, nil, rows, YES, password);
            if (error == NeedsPassword || (existing && error == UnlockFailed)) {
                key = archiveKey(inputs.firstObject);
                stored = hasKey(key);
                NSString *message = nil;
                while (error == NeedsPassword || error == UnlockFailed) {
                    __block HemeSecret *choice = nil;
                    dispatch_sync(dispatch_get_main_queue(), ^{
                        choice = askPassword(inputs.firstObject, NO, stored, message);
                    });
                    if (!choice) {
                        error = @"Unlock cancelled.";
                        break;
                    }
                    password = choice.useKey ? authenticatedKey(key) : choice.text;
                    if (!password) {
                        message = @"Keychain unlock was cancelled or unavailable. Enter the "
                                  @"archive password.";
                        continue;
                    }
                    remember = choice.remember;
                    [rows removeAllObjects];
                    error = processWindow(mode, inputs, out, selected, rows, YES, password);
                    message = @"Couldn’t unlock the archive. Check the password or cancel to "
                              @"inspect the file.";
                }
            }
            if (!error && remember) {
                key = key ?: archiveKey(mode == 3 ? out : inputs.firstObject);
                stored = saveKey(key, password);
                if (!stored)
                    warning = @"Password wasn’t saved in Keychain.";
            }
            dispatch_async(dispatch_get_main_queue(), ^{
                self->busy = NO;
                self->more.enabled = YES;
                [self->spin stopAnimation:nil];
                if (!error && password.length) {
                    self->sessionPassword = password;
                    if (key)
                        self->savedKey = stored ? key : nil;
                }
                if (!error && (mode == 0 || mode == 3)) {
                    self->sessionPassword = password;
                    self->savedKey = stored ? key : nil;
                    self->current = out ?: inputs.firstObject;
                    self->all = rows;
                    self->heading.stringValue = self->current.lastPathComponent;
                    self->search.stringValue = @"";
                    [self controlTextDidChange:[NSNotification notificationWithName:@"Refresh"
                                                                             object:self]];
                } else
                    self->status.stringValue =
                        error ?: (mode == 1 ? @"Archive verified" : @"Extraction complete");
                if (warning)
                    self->status.stringValue = warning;
                for (NSButton *b in self->buttons)
                    b.enabled = b.tag < 2 || self->current;
                if (out && !error)
                    [NSWorkspace.sharedWorkspace activateFileViewerSelectingURLs:@[ out ]];
            });
        }
    });
}
@end

int main(int argc, const char **argv) {
    @autoreleasepool {
        setlocale(LC_ALL, "");
        if (argc == 4 && strlen(argv[1]) == 1 && argv[1][0] >= 48 && argv[1][0] <= 51) {
            int mode = atoi(argv[1]);
            NSURL *src = [NSURL fileURLWithPath:@(argv[2])];
            NSMutableArray *rows = [NSMutableArray new];
            NSString *err = process(
                mode, @[ src ], mode >= 2 ? [NSURL fileURLWithPath:@(argv[3])] : nil, nil, rows);
            NSLog(@"%@", err ?: rows);
            return err ? 1 : 0;
        }
        [NSApplication sharedApplication];
        [NSApp setActivationPolicy:NSApplicationActivationPolicyRegular];
        static App *delegate;
        delegate = [App new];
        NSApp.delegate = delegate;
        [NSApp run];
        (void)delegate;
        return 0;
    }
}
