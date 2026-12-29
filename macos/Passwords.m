#import <Security/Security.h>
#import <LocalAuthentication/LocalAuthentication.h>
#import <CommonCrypto/CommonDigest.h>

// Saved credentials follow identical archive bytes across moves and renames.
// Compute this off the UI thread, only for protected archives.
static NSString *archiveKey(NSURL *url) {
    FILE *file = fopen(url.fileSystemRepresentation, "rb");
    if (!file)
        return nil;
    CC_SHA256_CTX ctx;
    CC_SHA256_Init(&ctx);
    uint8_t buffer[65536], digest[CC_SHA256_DIGEST_LENGTH];
    size_t n;
    while ((n = fread(buffer, 1, sizeof buffer, file)))
        CC_SHA256_Update(&ctx, buffer, (CC_LONG)n);
    BOOL ok = !ferror(file);
    fclose(file);
    if (!ok)
        return nil;
    CC_SHA256_Final(digest, &ctx);
    return [[NSData dataWithBytes:digest length:sizeof digest] base64EncodedStringWithOptions:0];
}
static NSMutableDictionary *keyQuery(NSString *key) {
    return [@{
        (__bridge id)kSecClass : (__bridge id)kSecClassGenericPassword,
        (__bridge id)kSecAttrService : @"local.heme.archive-password",
        (__bridge id)kSecAttrAccount : key
    } mutableCopy];
}
static BOOL hasKey(NSString *key) {
    if (!key)
        return NO;
    NSMutableDictionary *q = keyQuery(key);
    q[(__bridge id)kSecReturnAttributes] = @YES;
    CFTypeRef result = NULL;
    OSStatus code = SecItemCopyMatching((__bridge CFDictionaryRef)q, &result);
    if (result)
        CFRelease(result);
    return code == errSecSuccess;
}
static BOOL saveKey(NSString *key, NSString *secret) {
    if (!key || !secret.length)
        return NO;
    NSMutableDictionary *q = keyQuery(key);
    NSDictionary *value =
        @{(__bridge id)kSecValueData : [secret dataUsingEncoding:NSUTF8StringEncoding]};
    NSMutableDictionary *item = [q mutableCopy];
    [item addEntriesFromDictionary:value];
    item[(__bridge id)kSecAttrLabel] = @"Heme archive password";
    OSStatus code = SecItemAdd((__bridge CFDictionaryRef)item, NULL);
    if (code == errSecDuplicateItem)
        code = SecItemUpdate((__bridge CFDictionaryRef)q, (__bridge CFDictionaryRef)value);
    return code == errSecSuccess;
}
// LocalAuthentication gates Heme's login Keychain lookup. Never query password
// data on cancellation. This function is called on a worker queue only.
static NSString *authenticatedKey(NSString *key) {
    if (!key)
        return nil;
    LAContext *context = [LAContext new];
    if (![context canEvaluatePolicy:LAPolicyDeviceOwnerAuthentication error:nil])
        return nil;
    dispatch_semaphore_t done = dispatch_semaphore_create(0);
    __block BOOL granted = NO;
    [context evaluatePolicy:LAPolicyDeviceOwnerAuthentication
            localizedReason:@"Unlock the saved archive password in Heme"
                      reply:^(BOOL ok, NSError *error) {
                          granted = ok;
                          dispatch_semaphore_signal(done);
                      }];
    dispatch_semaphore_wait(done, DISPATCH_TIME_FOREVER);
    if (!granted)
        return nil;
    NSMutableDictionary *q = keyQuery(key);
    q[(__bridge id)kSecReturnData] = @YES;
    CFTypeRef data = NULL;
    if (SecItemCopyMatching((__bridge CFDictionaryRef)q, &data) != errSecSuccess)
        return nil;
    return [[NSString alloc] initWithData:CFBridgingRelease(data) encoding:NSUTF8StringEncoding];
}

@interface HemeSecret : NSObject
@property(copy) NSString *text;
@property BOOL remember, useKey;
@end
@implementation HemeSecret
@end

// Only the secure fields hold typed text until the user confirms.
static HemeSecret *askPassword(NSURL *url, BOOL create, BOOL saved, NSString *message) {
    NSAlert *alert = [NSAlert new];
    BOOL seven = [url.pathExtension.lowercaseString isEqual:@"7z"];
    alert.messageText =
        create ? (seven ? @"Protect 7Z with a password" : @"Protect ZIP with a password")
               : @"Unlock archive";
    alert.informativeText =
        message
            ?: [NSString
                   stringWithFormat:
                       @"%@\n%@", url.lastPathComponent,
                       create
                           ? (seven ? @"AES-256 protects file contents and filenames."
                                    : @"AES-256 protects file contents. Filenames remain visible.")
                           : @"Enter the archive password to continue."];
    [alert addButtonWithTitle:create ? (seven ? @"Create 7Z" : @"Create ZIP") : @"Unlock"];
    [alert addButtonWithTitle:@"Cancel"].keyEquivalent = @"\033";
    if (saved) {
        LAContext *ctx = [LAContext new];
        BOOL touch = [ctx canEvaluatePolicy:LAPolicyDeviceOwnerAuthenticationWithBiometrics
                                      error:nil] &&
                     ctx.biometryType == LABiometryTypeTouchID;
        [alert addButtonWithTitle:touch ? @"Use Touch ID…" : @"Use Keychain…"];
    }
    NSView *fields = [[NSView alloc] initWithFrame:NSMakeRect(0, 0, 310, create ? 102 : 66)];
    NSSecureTextField *first =
        [[NSSecureTextField alloc] initWithFrame:NSMakeRect(0, create ? 72 : 36, 310, 26)];
    first.placeholderString = @"Password";
    [fields addSubview:first];
    NSSecureTextField *confirm =
        [[NSSecureTextField alloc] initWithFrame:NSMakeRect(0, 36, 310, 26)];
    if (create) {
        confirm.placeholderString = @"Confirm password";
        [fields addSubview:confirm];
        first.nextKeyView = confirm;
    }
    NSButton *remember = [NSButton checkboxWithTitle:@"Save in Keychain" target:nil action:nil];
    remember.frame = NSMakeRect(0, 1, 310, 22);
    [fields addSubview:remember];
    alert.accessoryView = fields;
    alert.window.initialFirstResponder = first;
    for (;;) {
        NSModalResponse answer = [alert runModal];
        HemeSecret *result = [HemeSecret new];
        if (answer == NSAlertThirdButtonReturn && saved)
            result.useKey = YES;
        else if (answer == NSAlertFirstButtonReturn) {
            if (!first.stringValue.length ||
                (create && ![first.stringValue isEqual:confirm.stringValue])) {
                alert.informativeText = @"Enter a nonempty password. Both entries must match.";
                if (!create)
                    alert.informativeText = @"Enter the archive password.";
                continue;
            }
            result.text = first.stringValue;
            result.remember = remember.state == NSControlStateValueOn;
        } else
            result = nil;
        first.stringValue = @"";
        confirm.stringValue = @"";
        return result;
    }
}
