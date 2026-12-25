#import "driver.h"

enum { kGestureEvent = 29, kGestureKind = 110, kGesturePinch = 113, kGestureTurn = 114, kGesturePhase = 132 }; // undocumented; the testbed checks them on every run

static CGEventFlags Flags(NSArray *modifiers) {
    CGEventFlags flags = 0;
    if ([modifiers containsObject:@"cmd"]) flags |= kCGEventFlagMaskCommand;
    if ([modifiers containsObject:@"shift"]) flags |= kCGEventFlagMaskShift;
    if ([modifiers containsObject:@"alt"]) flags |= kCGEventFlagMaskAlternate;
    if ([modifiers containsObject:@"ctrl"]) flags |= kCGEventFlagMaskControl;
    return flags;
}

static Reply *Sent(NSString *why) { return why ? Failure(why) : @{@"sent": @YES}; }

#pragma mark - Keys

/// Keys go to the app's own process even when it is in front, so none can land in an app the person has just moved to.
static NSString *SendKey(CGKeyCode code, NSString *text, CGEventFlags flags, BOOL down) {
    CGEventRef event = CGEventCreateKeyboardEvent(NULL, code, down);
    CGEventSetFlags(event, (CGEventGetFlags(event) & (kCGEventFlagMaskNumericPad | kCGEventFlagMaskSecondaryFn)) | flags);
    if (text.length) {
        UniChar units[20];
        NSUInteger count = MIN(text.length, 20);
        [text getCharacters:units range:NSMakeRange(0, count)];
        CGEventKeyboardSetUnicodeString(event, count, units);
    }
    return PostInput(event, YES);
}

/// Typing into an app that is in front waits for the person like any other real input.
static NSString *ReadyForKeys(void) {
    NSString *why = WaitIfInFront();
    if (!why) NoteAction(); // not before, or the person's own way to the app would count as the app's
    return why;
}

Reply *TypeText(NSString *text) {
    __block NSString *why = ReadyForKeys();
    [text enumerateSubstringsInRange:NSMakeRange(0, text.length) options:NSStringEnumerationByComposedCharacterSequences usingBlock:^(NSString *character, NSRange range, NSRange around, BOOL *stop) {
        CGKeyCode code = [character isEqual:@"\n"] ? 36 : [character isEqual:@"\t"] ? 48 : 0;
        for (int down = 1; down >= 0 && !why; down--) {
            why = SendKey(code, code ? nil : character, 0, down);
            usleep(3000);
        }
        *stop = why != nil;
    }];
    return Sent(why);
}

Reply *PressKey(NSNumber *code, NSString *text, NSArray *modifiers, double hold) {
    NSString *why = ReadyForKeys();
    CGEventFlags flags = Flags(modifiers);
    if (!why) why = SendKey(code.unsignedShortValue, text, flags, YES);
    if (!why) why = Pause(MAX(hold, 0.02));
    if (!why) why = SendKey(code.unsignedShortValue, text, flags, NO);
    return Sent(why);
}

#pragma mark - Pointer

static Element ElementAt(CGPoint at) {
    static AXUIElementRef system;
    if (!system) system = AXUIElementCreateSystemWide();
    AXUIElementRef hit = NULL;
    AXUIElementCopyElementAtPosition(system, at.x, at.y, &hit);
    return CFBridgingRelease(hit);
}

static pid_t OwnerAt(CGPoint at, Element *hit) {
    *hit = ElementAt(at);
    pid_t owner = 0;
    if (*hit) AXUIElementGetPid(REF(*hit), &owner);
    if (owner) return owner;
    for (NSDictionary *each in (NSArray *)CFBridgingRelease(CGWindowListCopyWindowInfo(kCGWindowListOptionOnScreenOnly, 0))) {
        CGRect bounds;
        if ([each[@"kCGWindowAlpha"] doubleValue] > 0 && CGRectMakeWithDictionaryRepresentation((__bridge CFDictionaryRef)each[@"kCGWindowBounds"], &bounds) && CGRectContainsPoint(bounds, at)) return [each[@"kCGWindowOwnerPID"] intValue];
    }
    return 0;
}

BOOL PointerIsOverTargetOrDock(void) {
    CGEventRef here = CGEventCreate(NULL);
    CGPoint at = CGEventGetLocation(here);
    CFRelease(here);
    Element hit;
    pid_t owner = OwnerAt(at, &hit);
    return owner == TargetPid || [[NSRunningApplication runningApplicationWithProcessIdentifier:owner].bundleIdentifier isEqual:@"com.apple.dock"];
}

/// Why the pointer would not land on what was named, or nil when it would.
static NSString *Miss(NSDictionary *place, CGPoint at) {
    Element hit;
    pid_t owner = OwnerAt(at, &hit);
    if (owner != TargetPid) return owner ? [NSString stringWithFormat:@"%@ covers that point", NameOfPid(owner)] : @"that point is outside the app's windows";
    Element wanted = ElementNumbered(place[@"id"]);
    return !wanted || !hit || IsSameOrKin(hit, wanted) ? nil : @"something else in the window covers it";
}

static NSString *Aim(NSDictionary *place, Element window, CGPoint *at) {
    Element wanted = ElementNumbered(place[@"id"]);
    if (!wanted) {
        CGRect frame = FrameOf(window);
        *at = CGPointMake(frame.origin.x + [place[@"x"] doubleValue], frame.origin.y + [place[@"y"] doubleValue]);
        return Miss(place, *at);
    }
    NSString *miss = nil;
    for (int attempt = 0; attempt < 2; attempt++) {
        if (attempt) {
            AXUIElementPerformAction(REF(wanted), CFSTR("AXScrollToVisible"));
            usleep(250000);
        }
        CGRect frame = VisibleFrameOf(wanted);
        *at = CGPointMake(CGRectGetMidX(frame), CGRectGetMidY(frame));
        miss = frame.size.width < 1 || frame.size.height < 1 ? @"it is outside what the window shows" : Miss(place, *at);
        if (!miss) return nil;
    }
    return miss;
}

static NSString *Mouse(CGEventType type, CGPoint at, int clicks, CGEventFlags flags) {
    CGMouseButton button = type == kCGEventRightMouseDown || type == kCGEventRightMouseUp ? kCGMouseButtonRight : kCGMouseButtonLeft;
    CGEventRef event = CGEventCreateMouseEvent(NULL, type, at, button);
    CGEventSetFlags(event, flags);
    if (clicks) CGEventSetIntegerValueField(event, kCGMouseEventClickState, clicks);
    NSString *why = PostInput(event, NO);
    usleep(12000);
    return why;
}

static NSString *MoveTo(CGPoint at, CGEventFlags flags) { return Mouse(kCGEventMouseMoved, CGPointMake(at.x - 3, at.y), 0, flags) ?: Mouse(kCGEventMouseMoved, at, 0, flags) ?: Pause(0.03); }

static NSString *Click(CGPoint at, BOOL right, int clicks, double hold, CGEventFlags flags) {
    CGEventType down = right ? kCGEventRightMouseDown : kCGEventLeftMouseDown, up = right ? kCGEventRightMouseUp : kCGEventLeftMouseUp;
    NSString *why = nil;
    for (int click = 1; click <= clicks && !why; click++) why = Mouse(down, at, click, flags) ?: Pause(MAX(hold, 0.02)) ?: Mouse(up, at, click, flags);
    return why;
}

static NSString *Drag(NSArray<NSValue *> *points, CGEventFlags flags) {
    CGPoint at = points[0].pointValue;
    NSString *why = Mouse(kCGEventLeftMouseDown, at, 1, flags) ?: Pause(0.06);
    for (NSUInteger next = 1; next < points.count && !why; next++) {
        CGPoint to = points[next].pointValue;
        int steps = MIN(40, MAX(8, (int)(hypot(to.x - at.x, to.y - at.y) / 12)));
        for (int i = 1; i <= steps && !why; i++) why = Mouse(kCGEventLeftMouseDragged, CGPointMake(at.x + (to.x - at.x) * i / steps, at.y + (to.y - at.y) * i / steps), 1, flags);
        at = to;
    }
    return why ?: Pause(0.06) ?: Mouse(kCGEventLeftMouseUp, at, 1, flags);
}

static NSString *Gesture(CGPoint at, int kind, int field, double total) {
    NSString *why = nil;
    const int steps = 10;
    for (int i = 0; i <= steps + 1 && !why; i++) {
        CGEventRef event = CGEventCreate(NULL);
        CGEventSetType(event, kGestureEvent);
        CGEventSetLocation(event, at);
        CGEventSetIntegerValueField(event, kGestureKind, kind);
        CGEventSetDoubleValueField(event, field, i == 0 || i > steps ? 0 : total / steps);
        CGEventSetIntegerValueField(event, kGesturePhase, i == 0 ? 1 : i > steps ? 4 : 2);
        why = PostInput(event, NO);
        usleep(14000);
    }
    return why;
}

Reply *PointerAction(NSDictionary *request) {
    Element window = CurrentWindow(request[@"window"]);
    NSString *kind = request[@"kind"], *why = BringForward(window);
    if (why) return Failure(why);
    CGEventFlags flags = Flags(request[@"modifiers"]);
    double amount = [request[@"amount"] doubleValue];
    NSArray *places = request[@"places"];
    NSMutableArray<NSValue *> *points = [NSMutableArray array];
    for (NSDictionary *place in places) {
        CGPoint at;
        if ((why = Aim(place, window, &at))) return @{@"error": why, @"place": @(points.count)};
        [points addObject:[NSValue valueWithPoint:at]];
    }
    // Scrolling a later place into view can have moved an earlier one.
    for (NSUInteger i = 0; places.count > 1 && i < places.count; i++) {
        CGPoint at;
        if (ElementNumbered(places[i][@"id"])) {
            CGRect frame = VisibleFrameOf(ElementNumbered(places[i][@"id"]));
            at = CGPointMake(CGRectGetMidX(frame), CGRectGetMidY(frame));
            if ((why = Miss(places[i], at))) return @{@"error": why, @"place": @(i)};
            points[i] = [NSValue valueWithPoint:at];
        }
    }
    CGPoint first = points[0].pointValue;
    if ((why = MoveTo(first, flags))) return Failure(why);
    if ([kind isEqual:@"hover"]) return Sent(nil);
    // The app may have reacted to the pointer arriving.
    if ((why = Miss(places[0], first))) return Failure(why);
    if ([kind isEqual:@"click"]) why = Click(first, NO, 1, 0, flags);
    else if ([kind isEqual:@"doubleclick"]) why = Click(first, NO, 2, 0, flags);
    else if ([kind isEqual:@"rightclick"]) why = Click(first, YES, 1, 0, flags);
    else if ([kind isEqual:@"longpress"]) why = Click(first, NO, 1, amount, flags);
    else if ([kind isEqual:@"drag"]) why = Drag(points, flags);
    else if ([kind isEqual:@"pinch"]) why = Gesture(first, 8, kGesturePinch, amount - 1);
    else if ([kind isEqual:@"rotate"]) why = Gesture(first, 5, kGestureTurn, -amount);
    return Sent(why);
}

static const int64_t kOurs = 0x636f6d7075746572;
static int32_t wheelDown, wheelRight;

/// Utilities that reverse or reshape the person's wheel do the same to posted events, so ours are set right again after all of them have run. Events without the mark pass as they are.
static CGEventRef SetRight(CGEventTapProxy proxy, CGEventType type, CGEventRef event, void *unused) {
    if (type != kCGEventScrollWheel || CGEventGetIntegerValueField(event, kCGEventSourceUserData) != kOurs) return event;
    CGEventSetIntegerValueField(event, kCGScrollWheelEventDeltaAxis1, wheelDown / 10);
    CGEventSetIntegerValueField(event, kCGScrollWheelEventDeltaAxis2, wheelRight / 10);
    CGEventSetDoubleValueField(event, kCGScrollWheelEventFixedPtDeltaAxis1, wheelDown / 10.0);
    CGEventSetDoubleValueField(event, kCGScrollWheelEventFixedPtDeltaAxis2, wheelRight / 10.0);
    CGEventSetIntegerValueField(event, kCGScrollWheelEventPointDeltaAxis1, wheelDown);
    CGEventSetIntegerValueField(event, kCGScrollWheelEventPointDeltaAxis2, wheelRight);
    return event;
}

Reply *TurnWheel(NSDictionary *request) {
    Element window = CurrentWindow(request[@"window"]);
    NSString *why = BringForward(window);
    CGPoint at;
    if (!why) why = Aim(request, window, &at) ?: MoveTo(at, 0);
    double down = [request[@"down"] doubleValue], right = [request[@"right"] doubleValue];
    int turns = MAX(1, (int)ceil(MAX(fabs(down), fabs(right)) / 100));
    if ([request[@"to_end"] boolValue]) { turns = 40; down *= 40; right *= 40; }
    wheelDown = (int32_t)round(-down / turns);
    wheelRight = (int32_t)round(-right / turns);
    CFMachPortRef tap = why ? NULL : CGEventTapCreate(kCGSessionEventTap, kCGTailAppendEventTap, kCGEventTapOptionDefault, CGEventMaskBit(kCGEventScrollWheel), SetRight, NULL);
    CFRunLoopSourceRef source = tap ? CFMachPortCreateRunLoopSource(NULL, tap, 0) : NULL;
    if (source) CFRunLoopAddSource(CFRunLoopGetMain(), source, kCFRunLoopCommonModes);
    for (int i = 0; i < turns && !why; i++) {
        CGEventRef event = CGEventCreateScrollWheelEvent2(NULL, kCGScrollEventUnitPixel, 2, wheelDown, wheelRight, 0);
        CGEventSetIntegerValueField(event, kCGEventSourceUserData, kOurs);
        why = PostInput(event, NO);
        usleep(8000);
    }
    if (source) {
        usleep(100000); // the last ones are still on their way
        dispatch_sync(dispatch_get_main_queue(), ^{
            CFMachPortInvalidate(tap);
            CFRunLoopRemoveSource(CFRunLoopGetMain(), source, kCFRunLoopCommonModes);
        });
        CFRelease(source);
    }
    if (tap) CFRelease(tap);
    return Sent(why);
}

#pragma mark - Dropping a file

@interface FileSource : NSView <NSDraggingSource>
@property NSURL *file;
@property BOOL began;
@property (copy) void (^ended)(NSDragOperation);
@end

@implementation FileSource
- (BOOL)acceptsFirstMouse:(NSEvent *)event { return YES; }
- (void)mouseDown:(NSEvent *)event {}
- (void)mouseDragged:(NSEvent *)event {
    if (self.began) return;
    self.began = YES;
    NSDraggingItem *item = [[NSDraggingItem alloc] initWithPasteboardWriter:self.file];
    [item setDraggingFrame:self.bounds contents:[NSWorkspace.sharedWorkspace iconForFile:self.file.path]];
    [self beginDraggingSessionWithItems:@[item] event:event source:self];
}
- (NSDragOperation)draggingSession:(NSDraggingSession *)session sourceOperationMaskForDraggingContext:(NSDraggingContext)context { return NSDragOperationCopy | NSDragOperationGeneric; }
- (void)draggingSession:(NSDraggingSession *)session endedAtPoint:(NSPoint)point operation:(NSDragOperation)operation { if (self.ended) self.ended(operation); }
@end

Reply *DropFile(NSDictionary *request) {
    Element window = CurrentWindow(request[@"window"]);
    NSString *why = TakePointer();
    CGPoint to;
    if (!why && (why = Aim(request, window, &to))) {
        why = BringForward(window);
        if (!why) why = Aim(request, window, &to);
    }
    if (why) return Failure(why);

    CGRect screen = CGDisplayBounds(CGMainDisplayID());
    CGDirectDisplayID display;
    uint32_t count = 0;
    if (CGGetDisplaysWithPoint(to, 1, &display, &count) == kCGErrorSuccess && count) screen = CGDisplayBounds(display);
    const double side = 40, away = 90;
    CGPoint from = CGPointMake(to.x + away + side < CGRectGetMaxX(screen) ? to.x + away : to.x - away, to.y);
    dispatch_semaphore_t over = dispatch_semaphore_create(0);
    __block NSDragOperation operation = NSDragOperationNone;
    __block NSPanel *panel;
    dispatch_sync(dispatch_get_main_queue(), ^{
        CGFloat height = CGDisplayBounds(CGMainDisplayID()).size.height;
        panel = [[NSPanel alloc] initWithContentRect:NSMakeRect(from.x - side / 2, height - from.y - side / 2, side, side) styleMask:NSWindowStyleMaskBorderless | NSWindowStyleMaskNonactivatingPanel backing:NSBackingStoreBuffered defer:NO];
        panel.level = NSPopUpMenuWindowLevel;
        panel.releasedWhenClosed = NO;
        panel.backgroundColor = NSColor.controlAccentColor;
        FileSource *source = [[FileSource alloc] initWithFrame:NSMakeRect(0, 0, side, side)];
        source.file = [NSURL fileURLWithPath:request[@"path"]];
        source.ended = ^(NSDragOperation done) { operation = done; dispatch_semaphore_signal(over); };
        panel.contentView = source;
        [panel orderFrontRegardless];
    });
    why = Pause(0.15) ?: MoveTo(from, 0) ?: Mouse(kCGEventLeftMouseDown, from, 1, 0) ?: Pause(0.06);
    for (int i = 1; i <= 15 && !why; i++) why = Mouse(kCGEventLeftMouseDragged, CGPointMake(from.x + (to.x - from.x) * i / 15, to.y), 1, 0);
    if (!why) why = Pause(0.2) ?: Mouse(kCGEventLeftMouseDragged, CGPointMake(to.x + 1, to.y), 1, 0) ?: Pause(0.08) ?: Mouse(kCGEventLeftMouseUp, CGPointMake(to.x + 1, to.y), 1, 0);
    BOOL finished = dispatch_semaphore_wait(over, dispatch_time(DISPATCH_TIME_NOW, (why ? 0 : 3) * NSEC_PER_SEC)) == 0;
    dispatch_sync(dispatch_get_main_queue(), ^{ [panel orderOut:nil]; });
    if (why) return Failure(why);
    return finished && operation != NSDragOperationNone ? @{@"sent": @YES} : Failure(@"the app did not take the file there");
}
