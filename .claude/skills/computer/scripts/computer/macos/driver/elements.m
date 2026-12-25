#import "driver.h"

// Private, but the only exact link from an accessibility window to its window number; weak so that its removal costs captures of look-alike windows, not the helper.
extern AXError _AXUIElementGetWindow(AXUIElementRef element, CGWindowID *number) __attribute__((weak_import));

static const NSUInteger kMostElements = 4000;
static const NSUInteger kMostRows = 500;
static const double kLongestRead = 4;
static const float kReadTimeout = 2, kActTimeout = 0.5;

pid_t TargetPid;
static Element app;
static NSMutableArray *numbered;
static CFMutableDictionaryRef numbers;

Reply *Failure(NSString *why) { return @{@"error": why ?: @"unknown failure"}; }

void AttachTo(pid_t pid) {
    TargetPid = pid;
    app = CFBridgingRelease(AXUIElementCreateApplication(pid));
    AXUIElementSetMessagingTimeout(REF(app), kReadTimeout);
    numbered = [NSMutableArray array];
    if (numbers) CFRelease(numbers);
    numbers = CFDictionaryCreateMutable(NULL, 0, &kCFTypeDictionaryKeyCallBacks, &kCFTypeDictionaryValueCallBacks);
}

Element TargetApp(void) { return app; }

static NSNumber *NumberFor(Element element) {
    NSNumber *known = (__bridge NSNumber *)CFDictionaryGetValue(numbers, (__bridge CFTypeRef)element);
    if (known) return known;
    [numbered addObject:element];
    NSNumber *number = @(numbered.count);
    CFDictionarySetValue(numbers, (__bridge CFTypeRef)element, (__bridge CFTypeRef)number);
    return number;
}

Element ElementNumbered(NSNumber *number) {
    NSUInteger index = number.unsignedIntegerValue;
    return [number isKindOfClass:NSNumber.class] && index >= 1 && index <= numbered.count ? numbered[index - 1] : nil;
}

id Attribute(Element element, NSString *name) {
    CFTypeRef value = NULL;
    if (element) AXUIElementCopyAttributeValue(REF(element), (__bridge CFStringRef)name, &value);
    return CFBridgingRelease(value);
}

static NSArray *Elements(id value) { return [value isKindOfClass:NSArray.class] ? value : @[]; }

static BOOL IsElement(id value) { return value && CFGetTypeID((__bridge CFTypeRef)value) == AXUIElementGetTypeID(); }

NSString *PlainText(id value) {
    if ([value isKindOfClass:NSAttributedString.class]) value = [value string];
    return [value isKindOfClass:NSString.class] ? [value precomposedStringWithCanonicalMapping] : @"";
}

static BOOL ReadRect(id position, id size, CGRect *frame) {
    *frame = CGRectZero;
    if (!position || !size || CFGetTypeID((__bridge CFTypeRef)position) != AXValueGetTypeID() || CFGetTypeID((__bridge CFTypeRef)size) != AXValueGetTypeID()) return NO;
    if (!AXValueGetValue((__bridge AXValueRef)position, kAXValueCGPointType, &frame->origin) || !AXValueGetValue((__bridge AXValueRef)size, kAXValueCGSizeType, &frame->size)) return NO;
    // A view that was never laid out can report numbers that are none, which JSON cannot carry.
    if (isfinite(frame->origin.x) && isfinite(frame->origin.y) && isfinite(frame->size.width) && isfinite(frame->size.height)) return YES;
    *frame = CGRectZero;
    return NO;
}

CGRect FrameOf(Element element) {
    CGRect frame;
    ReadRect(Attribute(element, @"AXPosition"), Attribute(element, @"AXSize"), &frame);
    return frame;
}

static NSString *RoleOf(Element element) { return PlainText(Attribute(element, @"AXRole")); }

/// The part of an element a person could point at: what its window and the scroll areas around it leave visible.
CGRect VisibleFrameOf(Element element) {
    CGRect frame = FrameOf(element);
    Element parent = element;
    for (int depth = 0; depth < 60 && (parent = Attribute(parent, @"AXParent")); depth++) {
        NSString *role = RoleOf(parent);
        if ([role isEqual:@"AXApplication"] || [role isEqual:@"AXMenu"]) break;
        if ([role isEqual:@"AXScrollArea"] || [role isEqual:@"AXWindow"]) frame = CGRectIntersection(frame, FrameOf(parent));
        if (CGRectIsNull(frame)) return CGRectZero;
        if ([role isEqual:@"AXWindow"]) break;
    }
    return frame;
}

BOOL IsSameOrKin(Element one, Element other) {
    for (int swap = 0; swap < 2; swap++) {
        Element climber = swap ? other : one, goal = swap ? one : other;
        for (int depth = 0; climber && depth < 60; depth++) {
            if ([climber isEqual:goal]) return YES;
            climber = Attribute(climber, @"AXParent");
        }
    }
    return NO;
}

#pragma mark - Reading

enum { FRole, FSubrole, FTitle, FDescription, FTitleElement, FValue, FPlaceholder, FHelp, FIdentifier, FEnabled, FFocused, FSelected, FExpanded, FDisclosing, FPosition, FSize, FChildren, FMark, FKeyChar, FKeyModifiers, FKeyCode };

static NSArray *Fields(void) {
    static NSArray *names;
    if (!names) names = @[@"AXRole", @"AXSubrole", @"AXTitle", @"AXDescription", @"AXTitleUIElement", @"AXValue", @"AXPlaceholderValue", @"AXHelp", @"AXIdentifier", @"AXEnabled", @"AXFocused", @"AXSelected", @"AXExpanded", @"AXDisclosing", @"AXPosition", @"AXSize", @"AXChildren", @"AXMenuItemMarkChar", @"AXMenuItemCmdChar", @"AXMenuItemCmdModifiers", @"AXMenuItemCmdVirtualKey"];
    return names;
}

/// All fields in one round trip; a field the element lacks comes back as NSNull.
static NSArray *ReadFields(Element element, AXError *error) {
    CFArrayRef values = NULL;
    *error = AXUIElementCopyMultipleAttributeValues(REF(element), (__bridge CFArrayRef)Fields(), 0, &values);
    NSArray *raw = CFBridgingRelease(values);
    if (raw.count != Fields().count) return nil;
    NSMutableArray *clean = [NSMutableArray arrayWithCapacity:raw.count];
    for (id value in raw) {
        BOOL missing = CFGetTypeID((__bridge CFTypeRef)value) == AXValueGetTypeID() && AXValueGetType((__bridge AXValueRef)value) == kAXValueAXErrorType;
        [clean addObject:missing ? NSNull.null : value];
    }
    return clean;
}

static BOOL IsTrue(id value) { return [value isKindOfClass:NSNumber.class] && [value boolValue]; }

static NSString *NameFrom(NSArray *fields) {
    NSDictionary *windowButtons = @{@"AXCloseButton": @"close window", @"AXMinimizeButton": @"minimize window", @"AXZoomButton": @"zoom window", @"AXFullScreenButton": @"full screen"};
    NSString *button = windowButtons[PlainText(fields[FSubrole])];
    if (button) return button;
    for (NSNumber *field in @[@(FTitle), @(FDescription)]) {
        NSString *text = PlainText(fields[field.intValue]);
        if (text.length) return text;
    }
    if (IsElement(fields[FTitleElement])) {
        NSString *text = PlainText(Attribute(fields[FTitleElement], @"AXValue"));
        if (!text.length) text = PlainText(Attribute(fields[FTitleElement], @"AXTitle"));
        if (text.length) return text;
    }
    if ([PlainText(fields[FRole]) isEqual:@"AXStaticText"]) return PlainText(fields[FValue]);
    for (NSNumber *field in @[@(FPlaceholder), @(FHelp), @(FIdentifier)]) {
        NSString *text = PlainText(fields[field.intValue]);
        if (text.length && !(field.intValue == FIdentifier && [text hasPrefix:@"_"])) return text;
    }
    return @"";
}

static NSDictionary *Describe(Element element, NSArray *fields, int depth, CGPoint origin) {
    NSString *role = PlainText(fields[FRole]);
    if ([role hasPrefix:@"AX"]) role = [role substringFromIndex:2];
    NSMutableDictionary *item = [@{@"id": NumberFor(element), @"depth": @(depth), @"name": NameFrom(fields)} mutableCopy];
    NSMutableArray *states = [NSMutableArray array];
    id value = fields[FValue];
    if ([role isEqual:@"StaticText"]) role = @"text";
    else if ([value isKindOfClass:NSNumber.class] && isfinite([value doubleValue])) item[@"value"] = value;
    else if ([value isKindOfClass:NSString.class] || [value isKindOfClass:NSAttributedString.class]) item[@"value"] = PlainText(value);
    item[@"role"] = role;
    if ([fields[FEnabled] isKindOfClass:NSNumber.class] && ![fields[FEnabled] boolValue]) [states addObject:@"disabled"];
    if (IsTrue(fields[FFocused])) [states addObject:@"focused"];
    if (IsTrue(fields[FSelected])) [states addObject:@"selected"];
    if (IsTrue(fields[FExpanded]) || IsTrue(fields[FDisclosing])) [states addObject:@"expanded"];
    if ([PlainText(fields[FSubrole]) isEqual:@"AXSecureTextField"]) [states addObject:@"secure"];
    item[@"states"] = states;
    NSString *mark = PlainText(fields[FMark]);
    if (mark.length) item[@"mark"] = mark;
    CGRect frame;
    if (ReadRect(fields[FPosition], fields[FSize], &frame)) item[@"frame"] = @[@(round(frame.origin.x - origin.x)), @(round(frame.origin.y - origin.y)), @(round(frame.size.width)), @(round(frame.size.height))];
    if ([role isEqual:@"MenuItem"] || [role isEqual:@"MenuBarItem"]) {
        NSString *key = PlainText(fields[FKeyChar]);
        if (key.length) item[@"key"] = key.lowercaseString;
        if ([fields[FKeyCode] isKindOfClass:NSNumber.class]) item[@"key_code"] = fields[FKeyCode];
        if ([fields[FKeyModifiers] isKindOfClass:NSNumber.class]) {
            int bits = [fields[FKeyModifiers] intValue];
            NSMutableArray *modifiers = [NSMutableArray array];
            if (!(bits & 8)) [modifiers addObject:@"cmd"];
            if (bits & 1) [modifiers addObject:@"shift"];
            if (bits & 2) [modifiers addObject:@"alt"];
            if (bits & 4) [modifiers addObject:@"ctrl"];
            item[@"key_modifiers"] = modifiers;
        }
    }
    return item;
}

typedef struct { double deadline; BOOL cut, silent; } Reading;

static void Walk(Element element, int depth, CGPoint origin, NSMutableArray *into, Reading *reading) {
    if (reading->cut || reading->silent) return;
    if (into.count >= kMostElements || CFAbsoluteTimeGetCurrent() > reading->deadline) { reading->cut = YES; return; }
    AXError error;
    NSArray *fields = ReadFields(element, &error);
    if (error == kAXErrorCannotComplete) reading->silent = YES;
    if (!fields || [PlainText(fields[FRole]) isEqual:@"AXScrollBar"]) return;
    [into addObject:Describe(element, fields, depth, origin)];
    if (depth > 60) return;
    NSArray *children = Elements(fields[FChildren]);
    if (children.count > kMostRows) {
        NSArray *visible = Elements(Attribute(element, @"AXVisibleRows"));
        if (!visible.count) visible = Elements(Attribute(element, @"AXVisibleChildren"));
        if (visible.count && visible.count < children.count) {
            NSMutableDictionary *item = [into.lastObject mutableCopy];
            item[@"unread"] = @(children.count - visible.count);
            into[into.count - 1] = item;
            children = visible;
        }
    }
    for (Element child in children) Walk(child, depth + 1, origin, into, reading);
}

static BOOL IsRunning(void) { return kill(TargetPid, 0) == 0 || errno == EPERM; }

static NSArray *Windows(void) {
    NSArray *windows = Elements(Attribute(app, @"AXWindows"));
    if (windows.count) return windows;
    Element main = Attribute(app, @"AXMainWindow") ?: Attribute(app, @"AXFocusedWindow");
    return main ? @[main] : @[];
}

/// A window that belongs to a menu bar icon or floats without a title is part of what is open now, like a menu, not a window to switch to.
static BOOL IsPopup(Element window) {
    NSString *subrole = PlainText(Attribute(window, @"AXSubrole"));
    return [subrole isEqual:@"AXSystemDialog"] && !PlainText(Attribute(window, @"AXTitle")).length;
}

/// An alert has no title, only a description.
static NSString *WindowTitle(Element window) {
    NSString *title = PlainText(Attribute(window, @"AXTitle"));
    return title.length ? title : PlainText(Attribute(window, @"AXDescription"));
}

Element CurrentWindow(NSNumber *chosen) {
    if (chosen) return ElementNumbered(chosen);
    Element window = Attribute(app, @"AXFocusedWindow");
    if (!window || IsPopup(window)) window = Attribute(app, @"AXMainWindow");
    if (window && !IsPopup(window)) return window;
    for (Element other in Windows()) if (!IsPopup(other)) return other;
    return nil;
}

CGWindowID WindowNumberOf(Element window) {
    CGWindowID number = 0;
    if (window && _AXUIElementGetWindow && _AXUIElementGetWindow(REF(window), &number) == kAXErrorSuccess && number) return number;
    CGRect frame = FrameOf(window);
    for (NSDictionary *each in (NSArray *)CFBridgingRelease(CGWindowListCopyWindowInfo(kCGWindowListOptionAll, 0))) {
        CGRect bounds;
        if ([each[@"kCGWindowOwnerPID"] intValue] != TargetPid || !CGRectMakeWithDictionaryRepresentation((__bridge CFDictionaryRef)each[@"kCGWindowBounds"], &bounds)) continue;
        if (CGRectEqualToRect(bounds, frame)) return [each[@"kCGWindowNumber"] unsignedIntValue];
    }
    return 0;
}

/// Windows of the app that macOS lists but accessibility does not, which is how a window on another desktop space looks.
static BOOL HasWindowElsewhere(void) {
    for (NSDictionary *each in (NSArray *)CFBridgingRelease(CGWindowListCopyWindowInfo(kCGWindowListExcludeDesktopElements, 0))) {
        CGRect bounds;
        if ([each[@"kCGWindowOwnerPID"] intValue] != TargetPid || [each[@"kCGWindowLayer"] intValue] != 0 || [each[@"kCGWindowIsOnscreen"] boolValue]) continue;
        if (CGRectMakeWithDictionaryRepresentation((__bridge CFDictionaryRef)each[@"kCGWindowBounds"], &bounds) && bounds.size.width > 100 && bounds.size.height > 60 && [each[@"kCGWindowAlpha"] doubleValue] > 0) return YES;
    }
    return NO;
}

Reply *ReadScreen(NSNumber *chosenWindow) {
    if (!IsRunning()) return @{@"running": @NO};
    NoticeArrival();
    Reading reading = {CFAbsoluteTimeGetCurrent() + kLongestRead, NO, NO};
    NSMutableArray *windows = [NSMutableArray array], *elements = [NSMutableArray array], *icons = [NSMutableArray array];
    Element current = CurrentWindow(chosenWindow);
    NSArray *all = Windows();
    CGPoint origin = FrameOf(current).origin;
    if (current && ![all containsObject:current] && !chosenWindow) all = [all arrayByAddingObject:current];
    for (Element window in all) {
        if (IsPopup(window)) continue;
        [windows addObject:@{@"id": NumberFor(window), @"title": WindowTitle(window), @"current": @([window isEqual:current]), @"minimized": @(IsTrue(Attribute(window, @"AXMinimized")))}];
    }
    if (current && [all containsObject:current]) Walk(current, 0, origin, elements, &reading);
    for (Element window in all) if (IsPopup(window)) Walk(window, 0, origin, elements, &reading);
    for (Element child in Elements(Attribute(app, @"AXChildren"))) if ([RoleOf(child) isEqual:@"AXMenu"]) Walk(child, 0, origin, elements, &reading);
    for (Element icon in Elements(Attribute(Attribute(app, @"AXExtrasMenuBar"), @"AXChildren"))) {
        NSMutableArray *below = [NSMutableArray array];
        Walk(icon, -1, origin, below, &reading); // so that what is open below it starts at depth 0, like the other roots
        if (!below.count) continue;
        [icons addObject:below[0]];
        // An icon's menu is listed under it even while it is closed; only an open one marks the icon as selected.
        BOOL open = [below[0][@"states"] containsObject:@"selected"];
        [below removeObjectAtIndex:0];
        if (open) [elements addObjectsFromArray:below];
    }
    return @{@"running": @YES, @"front": @(FrontmostPid() == TargetPid), @"windows": windows, @"elements": elements, @"icons": icons, @"cut": @(reading.cut), @"silent": @(reading.silent),
             @"elsewhere": @(windows.count == 0 && HasWindowElsewhere()), @"permission": PermissionWindows()};
}

Reply *ReadMenuBar(void) {
    Reading reading = {CFAbsoluteTimeGetCurrent() + kLongestRead, NO, NO};
    NSMutableArray *elements = [NSMutableArray array];
    NSArray *menus = Elements(Attribute(Attribute(app, @"AXMenuBar"), @"AXChildren"));
    // The first one is the system's own Apple menu, not the app's.
    for (NSUInteger i = 1; i < menus.count; i++) Walk(menus[i], 0, CGPointZero, elements, &reading);
    return @{@"elements": elements, @"cut": @(reading.cut)};
}

static Element FirstFocusedIn(Element root, int depth, double deadline) {
    if (depth > 60 || CFAbsoluteTimeGetCurrent() > deadline) return nil;
    for (Element child in Elements(Attribute(root, @"AXChildren"))) {
        Element inner = FirstFocusedIn(child, depth + 1, deadline);
        if (inner) return inner;
        // Every cell of a table says it has the focus.
        if (IsTrue(Attribute(child, @"AXFocused")) && ![RoleOf(child) isEqual:@"AXCell"]) return child;
    }
    return nil;
}

Reply *ReadFocused(NSNumber *chosenWindow) {
    Element focused = Attribute(app, @"AXFocusedUIElement");
    NSString *role = focused ? RoleOf(focused) : @"";
    // A web view behind other apps names no focused element, or names the page, while the field inside still says it has the focus.
    if (!focused || [role isEqual:@"AXWindow"] || [role isEqual:@"AXWebArea"]) focused = FirstFocusedIn(CurrentWindow(chosenWindow), 0, CFAbsoluteTimeGetCurrent() + 1) ?: focused;
    AXError error;
    NSArray *fields = focused ? ReadFields(focused, &error) : nil;
    return fields ? @{@"element": Describe(focused, fields, 0, CGPointZero)} : @{};
}

#pragma mark - Acting

static NSString *PressActionOf(Element element) {
    CFArrayRef names = NULL;
    AXUIElementCopyActionNames(REF(element), &names);
    NSArray *actions = CFBridgingRelease(names);
    for (NSString *name in @[@"AXPress", @"AXPick"]) if ([actions containsObject:name]) return name;
    return nil;
}

static BOOL CanWrite(Element element, NSString *attribute) {
    Boolean settable = NO;
    return AXUIElementIsAttributeSettable(REF(element), (__bridge CFStringRef)attribute, &settable) == kAXErrorSuccess && settable;
}

static AXError Write(Element element, NSString *attribute, id value) { return AXUIElementSetAttributeValue(REF(element), (__bridge CFStringRef)attribute, (__bridge CFTypeRef)value); }

static Reply *Outcome(AXError error) {
    if (error == kAXErrorSuccess) return @{@"answered": @YES};
    // No answer is not a refusal: the app may have taken the action and be showing something that blocks it.
    if (error == kAXErrorCannotComplete) return @{@"answered": @NO};
    return Failure([NSString stringWithFormat:@"the app refused (accessibility error %d)", error]);
}

static Reply *ScrollBars(Element area) {
    NSMutableDictionary *bars = [NSMutableDictionary dictionary];
    CGSize view = FrameOf(area).size;
    CGSize content = CGSizeZero;
    for (Element child in Elements(Attribute(area, @"AXChildren"))) {
        if ([RoleOf(child) isEqual:@"AXScrollBar"]) continue;
        CGSize size = FrameOf(child).size;
        content = CGSizeMake(MAX(content.width, size.width), MAX(content.height, size.height));
    }
    for (NSString *axis in @[@"vertical", @"horizontal"]) {
        BOOL vertical = [axis isEqual:@"vertical"];
        Element bar = Attribute(area, vertical ? @"AXVerticalScrollBar" : @"AXHorizontalScrollBar");
        id at = Attribute(bar, @"AXValue");
        if (![at isKindOfClass:NSNumber.class] || !isfinite([at doubleValue]) || !CanWrite(bar, @"AXValue")) continue;
        double shown = vertical ? view.height : view.width, whole = vertical ? content.height : content.width;
        bars[axis] = @{@"at": at, @"page": @(whole > shown && shown > 0 ? shown / (whole - shown) : 0)};
    }
    return bars;
}

Reply *ActOnElement(NSString *action, NSDictionary *request) {
    Element element = ElementNumbered(request[@"id"]);
    if (!element) return Failure(@"that element is gone");
    if ([action isEqual:@"abilities"]) {
        NSMutableArray *can = [NSMutableArray array];
        if (PressActionOf(element)) [can addObject:@"press"];
        if (CanWrite(element, @"AXSelected")) [can addObject:@"select"];
        return @{@"can": can};
    }
    if ([action isEqual:@"describe"]) {
        AXError error;
        NSArray *fields = ReadFields(element, &error);
        return fields ? @{@"element": Describe(element, fields, 0, CGPointZero)} : Failure(@"that element is gone");
    }
    if ([action isEqual:@"scroll_bars"]) return ScrollBars(element);

    NoteAction();
    AXUIElementSetMessagingTimeout(REF(element), kActTimeout);
    Reply *reply = Failure(@"unknown action");
    if ([action isEqual:@"press"]) {
        NSString *name = PressActionOf(element);
        reply = name ? Outcome(AXUIElementPerformAction(REF(element), (__bridge CFStringRef)name)) : Failure(@"it takes no press");
    } else if ([action isEqual:@"cancel"]) {
        reply = Outcome(AXUIElementPerformAction(REF(element), kAXCancelAction));
    } else if ([action isEqual:@"select"]) {
        reply = Outcome(Write(element, @"AXSelected", @YES));
    } else if ([action isEqual:@"focus"]) {
        reply = Outcome(Write(element, @"AXFocused", @YES));
    } else if ([action isEqual:@"write"]) {
        reply = Outcome(Write(element, @"AXValue", request[@"value"]));
    } else if ([action isEqual:@"scroll_to"]) {
        Element bar = Attribute(element, [request[@"axis"] isEqual:@"vertical"] ? @"AXVerticalScrollBar" : @"AXHorizontalScrollBar");
        reply = bar ? Outcome(Write(bar, @"AXValue", request[@"at"])) : Failure(@"it has no scroll bar");
    } else if ([action isEqual:@"resize"]) {
        CGSize size = {[request[@"width"] doubleValue], [request[@"height"] doubleValue]};
        id boxed = CFBridgingRelease(AXValueCreate(kAXValueCGSizeType, &size));
        reply = CanWrite(element, @"AXSize") ? Outcome(Write(element, @"AXSize", boxed)) : Failure(@"this window cannot be resized");
        CGSize now = FrameOf(element).size;
        if (!reply[@"error"]) reply = @{@"width": @(round(now.width)), @"height": @(round(now.height))};
    }
    AXUIElementSetMessagingTimeout(REF(element), 0);
    return reply;
}
