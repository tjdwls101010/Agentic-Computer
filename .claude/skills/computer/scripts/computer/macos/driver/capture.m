#import "driver.h"
#import <ImageIO/ImageIO.h>

static const double kLongestSide = 1200;

static CGImageRef TakeWindow(CGWindowID number) CF_RETURNS_RETAINED {
    NSString *file = [NSTemporaryDirectory() stringByAppendingPathComponent:[NSString stringWithFormat:@"computer-%d-%u.png", getpid(), number]];
    NSTask *task = [NSTask new];
    task.executableURL = [NSURL fileURLWithPath:@"/usr/sbin/screencapture"];
    task.arguments = @[@"-x", @"-o", @"-a", [NSString stringWithFormat:@"-l%u", number], file];
    task.standardError = NSFileHandle.fileHandleWithNullDevice;
    CGImageRef image = NULL;
    if ([task launchAndReturnError:nil]) {
        [task waitUntilExit];
        CGImageSourceRef source = CGImageSourceCreateWithURL((__bridge CFURLRef)[NSURL fileURLWithPath:file], NULL);
        if (source) {
            // Decoded now, because the file is about to go.
            image = CGImageSourceCreateImageAtIndex(source, 0, (__bridge CFDictionaryRef)@{(id)kCGImageSourceShouldCacheImmediately: @YES});
            CFRelease(source);
        }
    }
    [NSFileManager.defaultManager removeItemAtPath:file error:nil];
    return image;
}

/// Menus, popovers and tooltips are windows of their own that accessibility does not list as windows.
static NSArray *Overlays(CGWindowID base, NSSet *others, int *offScreen) {
    NSMutableArray *found = [NSMutableArray array];
    for (NSDictionary *each in (NSArray *)CFBridgingRelease(CGWindowListCopyWindowInfo(kCGWindowListOptionOnScreenOnly, 0))) {
        NSNumber *number = each[@"kCGWindowNumber"];
        int layer = [each[@"kCGWindowLayer"] intValue];
        if ([each[@"kCGWindowOwnerPID"] intValue] != TargetPid || number.unsignedIntValue == base || [others containsObject:number]) continue;
        if (layer < 0 || layer == kCGStatusWindowLevel || layer == CGWindowLevelForKey(kCGMainMenuWindowLevelKey) || [each[@"kCGWindowAlpha"] doubleValue] <= 0) continue;
        CGRect bounds;
        uint32_t displays = 0;
        if (!CGRectMakeWithDictionaryRepresentation((__bridge CFDictionaryRef)each[@"kCGWindowBounds"], &bounds) || CGGetDisplaysWithRect(bounds, 0, NULL, &displays) != kCGErrorSuccess || !displays) { (*offScreen)++; continue; }
        [found insertObject:each atIndex:0]; // the list runs front to back; drawing runs back to front
    }
    return found;
}

Reply *CaptureWindow(NSString *path, NSNumber *chosenWindow) {
    if (!CGPreflightScreenCaptureAccess()) return Failure(@"no screen recording permission; the person can give it to the app this shell runs in, in System Settings > Privacy & Security > Screen & System Audio Recording");
    Element window = CurrentWindow(chosenWindow);
    CGWindowID base = window ? WindowNumberOf(window) : 0;
    NSMutableSet *others = [NSMutableSet set];
    id windows = Attribute(TargetApp(), @"AXWindows");
    for (Element each in [windows isKindOfClass:NSArray.class] ? windows : @[]) if (![each isEqual:window] && PlainText(Attribute(each, @"AXTitle")).length) [others addObject:@(WindowNumberOf(each))];
    NSMutableArray *parts = [NSMutableArray array];
    int missed = 0;
    if (base) {
        CGRect frame = FrameOf(window);
        [parts addObject:@{@"kCGWindowNumber": @(base), @"kCGWindowBounds": CFBridgingRelease(CGRectCreateDictionaryRepresentation(frame))}];
    }
    [parts addObjectsFromArray:Overlays(base, others, &missed)];
    if (!parts.count) return Failure(@"the app has no window to capture");

    __block CGImageRef *images = calloc(parts.count, sizeof(CGImageRef));
    dispatch_apply(parts.count, DISPATCH_APPLY_AUTO, ^(size_t i) { images[i] = TakeWindow([parts[i][@"kCGWindowNumber"] unsignedIntValue]); });
    CGRect whole = CGRectNull;
    double sharpness = 1;
    for (NSUInteger i = 0; i < parts.count; i++) {
        CGRect bounds;
        CGRectMakeWithDictionaryRepresentation((__bridge CFDictionaryRef)parts[i][@"kCGWindowBounds"], &bounds);
        if (!images[i]) { missed++; continue; }
        whole = CGRectUnion(whole, bounds);
        if (bounds.size.width > 0) sharpness = MAX(sharpness, CGImageGetWidth(images[i]) / bounds.size.width);
    }
    BOOL gotBase = images[0] != NULL;
    BOOL written = NO;
    double scale = 1;
    size_t width = 0, height = 0;
    if (gotBase && whole.size.width >= 1 && whole.size.height >= 1) {
        scale = MIN(sharpness, kLongestSide / MAX(whole.size.width, whole.size.height));
        width = MAX(1, (size_t)floor(whole.size.width * scale));
        height = MAX(1, (size_t)floor(whole.size.height * scale));
        CGColorSpaceRef space = CGColorSpaceCreateWithName(kCGColorSpaceSRGB);
        CGContextRef canvas = CGBitmapContextCreate(NULL, width, height, 8, 0, space, (CGBitmapInfo)kCGImageAlphaPremultipliedLast);
        CGContextSetInterpolationQuality(canvas, kCGInterpolationHigh);
        for (NSUInteger i = 0; i < parts.count; i++) {
            if (!images[i]) continue;
            CGRect bounds;
            CGRectMakeWithDictionaryRepresentation((__bridge CFDictionaryRef)parts[i][@"kCGWindowBounds"], &bounds);
            CGContextDrawImage(canvas, CGRectMake((bounds.origin.x - whole.origin.x) * scale, height - (CGRectGetMaxY(bounds) - whole.origin.y) * scale, bounds.size.width * scale, bounds.size.height * scale), images[i]);
        }
        CGImageRef picture = CGBitmapContextCreateImage(canvas);
        NSString *partial = [path stringByAppendingFormat:@".%d.partial", getpid()];
        CGImageDestinationRef file = CGImageDestinationCreateWithURL((__bridge CFURLRef)[NSURL fileURLWithPath:partial], CFSTR("public.png"), 1, NULL);
        if (file) {
            CGImageDestinationAddImage(file, picture, NULL);
            written = CGImageDestinationFinalize(file) && rename(partial.fileSystemRepresentation, path.fileSystemRepresentation) == 0;
            CFRelease(file);
        }
        if (!written) unlink(partial.fileSystemRepresentation);
        CGImageRelease(picture);
        CGContextRelease(canvas);
        CGColorSpaceRelease(space);
    }
    for (NSUInteger i = 0; i < parts.count; i++) CGImageRelease(images[i]);
    free(images);
    if (!gotBase) return Failure(@"macOS did not hand over the window's picture");
    if (!written) return Failure(@"the file could not be written there");
    CGPoint corner = window ? FrameOf(window).origin : whole.origin;
    return @{@"width": @(width), @"height": @(height), @"scale": @(scale), @"left": @(whole.origin.x - corner.x), @"top": @(whole.origin.y - corner.y), @"missed": @(missed)};
}
