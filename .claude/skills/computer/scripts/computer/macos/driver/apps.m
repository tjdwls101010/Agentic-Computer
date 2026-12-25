#import "driver.h"
#import <sys/sysctl.h>

static double StartOf(pid_t pid) {
    struct kinfo_proc info;
    size_t size = sizeof info;
    int name[] = {CTL_KERN, KERN_PROC, KERN_PROC_PID, pid};
    if (sysctl(name, 4, &info, &size, NULL, 0) != 0 || size == 0) return 0;
    return info.kp_proc.p_starttime.tv_sec + info.kp_proc.p_starttime.tv_usec / 1e6;
}

static NSDictionary *Facts(NSRunningApplication *each) {
    NSDate *built = [NSFileManager.defaultManager attributesOfItemAtPath:each.executableURL.path ?: @"" error:nil].fileModificationDate;
    double started = StartOf(each.processIdentifier);
    NSString *kind = each.activationPolicy == NSApplicationActivationPolicyRegular ? @"regular" : each.activationPolicy == NSApplicationActivationPolicyAccessory ? @"accessory" : @"background";
    // localizedName can be nil while an app is starting.
    return @{@"pid": @(each.processIdentifier), @"name": PlainText(each.localizedName), @"bundle": each.bundleIdentifier ?: @"", @"path": each.bundleURL.path ?: each.executableURL.path ?: @"", @"kind": kind,
             @"stale": @(built && started > 0 && built.timeIntervalSince1970 > started)};
}

Reply *RunningApps(void) {
    NSMutableArray *all = [NSMutableArray array];
    for (NSRunningApplication *each in NSWorkspace.sharedWorkspace.runningApplications) if (!each.terminated) [all addObject:Facts(each)];
    return @{@"apps": all};
}

static BOOL SameName(NSString *one, NSString *other) { return one.length && [one.precomposedStringWithCanonicalMapping caseInsensitiveCompare:other.precomposedStringWithCanonicalMapping] == NSOrderedSame; }

/// The path of an installed app by bundle id or by the name the Finder shows, in the person's language or the file's own.
Reply *LocateApp(NSString *name) {
    NSURL *byId = [NSWorkspace.sharedWorkspace URLForApplicationWithBundleIdentifier:name];
    if (byId) return @{@"path": byId.path};
    NSFileManager *files = NSFileManager.defaultManager;
    NSArray *folders = @[@"/Applications", @"/System/Applications", [NSHomeDirectory() stringByAppendingPathComponent:@"Applications"], @"/System/Applications/Utilities", @"/Applications/Utilities", @"/System/Library/CoreServices", @"/System/Library/CoreServices/Applications"];
    NSMutableArray *inside = [NSMutableArray array];
    for (NSString *folder in folders) {
        for (NSString *entry in [files contentsOfDirectoryAtPath:folder error:nil]) {
            NSString *path = [folder stringByAppendingPathComponent:entry];
            if ([entry.pathExtension isEqual:@"app"]) {
                if (SameName(entry.stringByDeletingPathExtension, name) || SameName([files displayNameAtPath:path].stringByDeletingPathExtension, name) || SameName([files displayNameAtPath:path], name)) return @{@"path": path};
            } else if ([folder isEqual:@"/Applications"] && !entry.pathExtension.length) {
                [inside addObject:path];
            }
        }
    }
    for (NSString *folder in inside) for (NSString *entry in [files contentsOfDirectoryAtPath:folder error:nil]) {
        if ([entry.pathExtension isEqual:@"app"] && SameName(entry.stringByDeletingPathExtension, name)) return @{@"path": [folder stringByAppendingPathComponent:entry]};
    }
    return @{};
}

Reply *LaunchApp(NSString *path) {
    pid_t before = FrontmostPid();
    NSWorkspaceOpenConfiguration *options = [NSWorkspaceOpenConfiguration configuration];
    options.activates = NO;
    options.addsToRecentItems = NO;
    dispatch_semaphore_t opened = dispatch_semaphore_create(0);
    __block NSRunningApplication *started = nil;
    __block NSString *problem = nil;
    [NSWorkspace.sharedWorkspace openApplicationAtURL:[NSURL fileURLWithPath:path] configuration:options completionHandler:^(NSRunningApplication *result, NSError *error) {
        started = result;
        problem = error.localizedDescription;
        dispatch_semaphore_signal(opened);
    }];
    if (dispatch_semaphore_wait(opened, dispatch_time(DISPATCH_TIME_NOW, 20 * NSEC_PER_SEC)) != 0) return Failure(@"it did not start within 20 s");
    if (!started) return Failure(problem);
    for (int i = 0; i < 200 && !started.finishedLaunching && !started.terminated; i++) usleep(50000);
    if (started.terminated) return Failure(@"it quit while starting");
    // Some apps put themselves in front when they start, whatever they were asked.
    if (before != started.processIdentifier && FrontmostPid() == started.processIdentifier) {
        Element previous = CFBridgingRelease(AXUIElementCreateApplication(before));
        AXUIElementSetAttributeValue(REF(previous), kAXFrontmostAttribute, kCFBooleanTrue);
    }
    return @{@"app": Facts(started)};
}

static void CollectText(Element element, int depth, NSMutableArray *into) {
    if (depth > 8 || into.count > 6) return;
    if ([PlainText(Attribute(element, @"AXRole")) isEqual:@"AXStaticText"]) {
        NSString *text = PlainText(Attribute(element, @"AXValue"));
        if (text.length) [into addObject:text];
    }
    id children = Attribute(element, @"AXChildren");
    for (Element child in [children isKindOfClass:NSArray.class] ? children : @[]) CollectText(child, depth + 1, into);
}

/// Windows with which macOS asks whether a person agrees. They are read and reported, never operated.
NSArray *PermissionWindows(void) {
    NSMutableArray *found = [NSMutableArray array];
    for (NSDictionary *each in (NSArray *)CFBridgingRelease(CGWindowListCopyWindowInfo(kCGWindowListOptionOnScreenOnly, 0))) {
        NSString *owner = each[@"kCGWindowOwnerName"];
        if (![owner isEqual:@"SecurityAgent"] && ![owner isEqual:@"UserNotificationCenter"]) continue;
        Element asker = CFBridgingRelease(AXUIElementCreateApplication([each[@"kCGWindowOwnerPID"] intValue]));
        AXUIElementSetMessagingTimeout(REF(asker), 0.5);
        NSMutableArray *text = [NSMutableArray array];
        CollectText(asker, 0, text);
        [found addObject:@{@"owner": owner, @"asks": [text componentsJoinedByString:@" "], @"window": each[@"kCGWindowNumber"]}];
    }
    return found;
}
