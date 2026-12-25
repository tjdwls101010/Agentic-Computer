#import "driver.h"
#import <pthread.h>
#import <stdatomic.h>

static const double kQuiet = 1, kLongestWait = 5, kLongestInFront = 15;

static pthread_mutex_t lock = PTHREAD_MUTEX_INITIALIZER;
static atomic_bool givingUp;
static atomic_bool arriving; // the app is being brought forward right now
static BOOL active;        // input is being sent to whatever is in front, so the person must not have moved on
static BOOL forward;       // the target app was brought forward, or was in front already
static BOOL movedOn;       // the person went to another app; from then on nothing is put back
static pid_t previous;     // the app to put back; 0 when the target was in front already
static pid_t expected;     // the app that must still be in front for input to go out
static double since;
static pid_t lastOther;    // the app last seen in front that is not the target
static double lastAction;  // when the target was last made to do something from behind
static BOOL pointerTaken;
static CGPoint pointerBefore;
static int heldButton = -1;
static NSMutableDictionary<NSNumber *, NSNumber *> *heldKeys; // key code -> sent to the process only
static dispatch_source_t limit;
static void (^limitHandler)(Reply *);

static double Now(void) { return CFAbsoluteTimeGetCurrent(); }

void SetGivingUp(void) { atomic_store(&givingUp, true); }
BOOL GivingUp(void) { return atomic_load(&givingUp); }
BOOL IsForward(void) { return active && forward; }
void OnLimit(void (^handler)(Reply *)) { limitHandler = handler; }

pid_t FrontmostPid(void) {
    static AXUIElementRef system;
    static dispatch_once_t once;
    dispatch_once(&once, ^{ system = AXUIElementCreateSystemWide(); });
    CFTypeRef focused = NULL;
    pid_t pid = 0;
    AXUIElementCopyAttributeValue(system, kAXFocusedApplicationAttribute, &focused);
    if (focused) {
        AXUIElementGetPid(focused, &pid);
        CFRelease(focused);
    }
    return pid ?: NSWorkspace.sharedWorkspace.frontmostApplication.processIdentifier;
}

NSString *NameOfPid(pid_t pid) {
    NSString *name = PlainText([NSRunningApplication runningApplicationWithProcessIdentifier:pid].localizedName);
    return name.length ? name : @"another app";
}

/// Asks once and waits until it is so. unlessStopped: gives up when the call is being ended, which is then putting something else in front.
static void PutInFront(pid_t pid, BOOL unlessStopped) {
    if (unlessStopped && GivingUp()) return;
    Element app = CFBridgingRelease(AXUIElementCreateApplication(pid));
    AXUIElementSetMessagingTimeout(REF(app), 0.5);
    AXUIElementSetAttributeValue(REF(app), kAXFrontmostAttribute, kCFBooleanTrue);
    for (int i = 0; i < 40 && !(unlessStopped && GivingUp()); i++) {
        if (FrontmostPid() == pid) return;
        if (i == 15) [[NSRunningApplication runningApplicationWithProcessIdentifier:pid] activateWithOptions:0];
        usleep(30000);
    }
}

static void WaitForAPause(void) {
    double start = Now();
    while (!GivingUp() && Now() - start < kLongestWait && CGEventSourceSecondsSinceLastEventType(kCGEventSourceStateHIDSystemState, kCGAnyInputEventType) < kQuiet) usleep(50000);
}

static NSString *Moved(pid_t to) { return [NSString stringWithFormat:@"the user switched to %@", NameOfPid(to)]; }

static void StartLimit(void);

/// With the lock held. The target came to the front while something else was expected there, by itself and not through the person: from now on it is as if it had been brought forward.
static void TakeOver(pid_t from) {
    active = forward = YES;
    expected = TargetPid;
    previous = from;
    since = Now();
    StartLimit();
}

/// With the lock held: why no more input may go out, or nil.
static NSString *WhyNot(void) {
    if (GivingUp()) return @"stopped";
    if (movedOn) return @"the user switched to another app";
    if (!active) return nil;
    pid_t now = FrontmostPid();
    // Dragging a file in starts from a window of this process, which macOS can count as the app in front for that moment.
    if (now == expected || now == getpid()) return nil;
    if (now == TargetPid && !forward) { // it came forward for what was dropped on it
        TakeOver(expected);
        return nil;
    }
    return Moved(now);
}

/// Lets go of whatever is still pressed. A button or key left down would act on the next thing the person touches.
static void LetGo(void) {
    if (heldButton >= 0) {
        CGEventRef here = CGEventCreate(NULL);
        CGEventRef up = CGEventCreateMouseEvent(NULL, heldButton == kCGMouseButtonRight ? kCGEventRightMouseUp : kCGEventLeftMouseUp, CGEventGetLocation(here), heldButton);
        CGEventSetFlags(up, 0);
        CGEventPost(kCGHIDEventTap, up);
        CFRelease(up);
        CFRelease(here);
        heldButton = -1;
    }
    for (NSNumber *code in heldKeys.allKeys) {
        CGEventRef up = CGEventCreateKeyboardEvent(NULL, code.unsignedShortValue, false);
        CGEventSetFlags(up, 0);
        if (heldKeys[code].boolValue) CGEventPostToPid(TargetPid, up); else CGEventPost(kCGHIDEventTap, up);
        CFRelease(up);
    }
    [heldKeys removeAllObjects];
}

/// Whether input is already allowed, and if so why it no longer is.
static BOOL AlreadyActive(BOOL needsForward, NSString **why) {
    pthread_mutex_lock(&lock);
    BOOL is = active && (forward || !needsForward);
    *why = WhyNot();
    pthread_mutex_unlock(&lock);
    return is || *why;
}

NSString *TakePointer(void) {
    NSString *why;
    if (AlreadyActive(NO, &why)) return why;
    WaitForAPause();
    pthread_mutex_lock(&lock);
    if (!GivingUp()) {
        active = YES;
        expected = FrontmostPid();
        forward = expected == TargetPid;
    }
    why = WhyNot();
    pthread_mutex_unlock(&lock);
    return why;
}

static void StartLimit(void) {
    limit = dispatch_source_create(DISPATCH_SOURCE_TYPE_TIMER, 0, 0, dispatch_get_global_queue(QOS_CLASS_USER_INTERACTIVE, 0));
    dispatch_source_set_timer(limit, dispatch_time(DISPATCH_TIME_NOW, (int64_t)(kLongestInFront * NSEC_PER_SEC)), DISPATCH_TIME_FOREVER, 50 * NSEC_PER_MSEC);
    dispatch_source_set_event_handler(limit, ^{
        SetGivingUp();
        Reply *after = GoBack();
        if (limitHandler) limitHandler(after);
    });
    dispatch_resume(limit);
}

void NoteAction(void) { lastAction = Now(); }

void NoteLaunch(pid_t inFront) {
    lastOther = inFront;
    lastAction = Now();
}

/// Some apps come to the front by themselves when something in them is pressed. That is undone like coming forward on purpose, unless the person clicked their way there. Typing says nothing: they may well be typing in the app they were in.
void NoticeArrival(void) {
    pthread_mutex_lock(&lock);
    pid_t now = FrontmostPid();
    if (now != TargetPid) {
        if (now != getpid()) lastOther = now;
    } else if (!active && lastOther && !GivingUp()) {
        BOOL clicked = CGEventSourceSecondsSinceLastEventType(kCGEventSourceStateHIDSystemState, kCGEventLeftMouseDown) < Now() - lastAction;
        if (lastAction && !(clicked && PointerIsOverTargetOrDock())) TakeOver(lastOther);
        lastOther = 0;
    }
    pthread_mutex_unlock(&lock);
}

NSString *WaitIfInFront(void) {
    if (FrontmostPid() != TargetPid || IsForward()) return nil;
    WaitForAPause();
    // The person may have used the pause to go elsewhere; then the app is behind again, and stays there.
    return FrontmostPid() == TargetPid ? BringForward(nil) : nil;
}

NSString *BringForward(Element window) {
    NSString *why;
    if (AlreadyActive(YES, &why)) return why;
    if (!active) WaitForAPause();
    pthread_mutex_lock(&lock);
    if (GivingUp()) {
        pthread_mutex_unlock(&lock);
        return @"stopped";
    }
    pid_t now = FrontmostPid();
    BOOL there = now == TargetPid;
    active = forward = YES;
    expected = TargetPid;
    since = Now();
    if (!there) {
        previous = now;
        atomic_store(&arriving, true);
        StartLimit();
    }
    pthread_mutex_unlock(&lock);
    if (there) return nil;

    // Without the lock, because an app that does not answer can hold these up, and ending the call must not wait for them.
    PutInFront(TargetPid, YES);
    // macOS counts the app as in front before the app itself has taken notice, and until then it can swallow a click.
    for (double end = Now() + 0.5; Now() < end && !GivingUp() && ![Attribute(TargetApp(), @"AXFrontmost") isEqual:@YES];) usleep(20000);
    if (window && !GivingUp()) {
        AXUIElementSetMessagingTimeout(REF(window), 0.5);
        AXUIElementPerformAction(REF(window), kAXRaiseAction);
        AXUIElementSetAttributeValue(REF(window), kAXMainAttribute, kCFBooleanTrue);
        AXUIElementSetMessagingTimeout(REF(window), 0);
    }
    if (!GivingUp()) usleep(120000);
    pthread_mutex_lock(&lock);
    if (GivingUp()) {
        why = @"stopped";
    } else if (FrontmostPid() != TargetPid) {
        why = @"could not bring the app forward";
        active = forward = NO;
        previous = 0;
        dispatch_source_cancel(limit);
        limit = nil;
    }
    pthread_mutex_unlock(&lock);
    atomic_store(&arriving, false);
    return why;
}

static BOOL IsPointerEvent(CGEventType type) { return type != kCGEventKeyDown && type != kCGEventKeyUp && type != kCGEventFlagsChanged; }

NSString *PostInput(CGEventRef event, BOOL toProcess) {
    pthread_mutex_lock(&lock);
    NSString *why = WhyNot();
    CGEventType type = CGEventGetType(event);
    if (why) {
        LetGo();
        if (!GivingUp()) movedOn = YES;
    } else {
        if (IsPointerEvent(type) && !pointerTaken) {
            CGEventRef here = CGEventCreate(NULL);
            pointerBefore = CGEventGetLocation(here);
            CFRelease(here);
            pointerTaken = YES;
        }
        if (type == kCGEventLeftMouseDown) heldButton = kCGMouseButtonLeft;
        if (type == kCGEventRightMouseDown) heldButton = kCGMouseButtonRight;
        if (type == kCGEventLeftMouseUp || type == kCGEventRightMouseUp) heldButton = -1;
        if (!heldKeys) heldKeys = [NSMutableDictionary dictionary];
        NSNumber *code = @(CGEventGetIntegerValueField(event, kCGKeyboardEventKeycode));
        if (type == kCGEventKeyDown) heldKeys[code] = @(toProcess);
        if (type == kCGEventKeyUp) [heldKeys removeObjectForKey:code];
        if (toProcess) CGEventPostToPid(TargetPid, event); else CGEventPost(kCGHIDEventTap, event);
    }
    pthread_mutex_unlock(&lock);
    CFRelease(event);
    return why;
}

NSString *Pause(double seconds) {
    double end = Now() + seconds;
    while (Now() < end) {
        pthread_mutex_lock(&lock);
        NSString *why = WhyNot();
        if (why) {
            LetGo();
            if (!GivingUp()) movedOn = YES;
        }
        pthread_mutex_unlock(&lock);
        if (why) return why;
        usleep((useconds_t)(MIN(0.05, MAX(0, end - Now())) * 1e6));
    }
    return nil;
}

/// Puts back the app and the pointer the person had, unless they have gone somewhere else themselves.
Reply *GoBack(void) {
    // Putting the person's app back while the other is still on its way would lose the race.
    for (int i = 0; i < 150 && atomic_load(&arriving); i++) usleep(10000);
    pthread_mutex_lock(&lock);
    LetGo();
    if (limit) dispatch_source_cancel(limit);
    limit = nil;
    NSMutableDictionary *reply = [NSMutableDictionary dictionary];
    if (active) {
        (void)WhyNot(); // the target may have come forward only now
        pid_t now = FrontmostPid();
        BOOL targetGone = kill(TargetPid, 0) != 0;
        BOOL theirs = movedOn || (now != expected && now != getpid() && !targetGone);
        if (pointerTaken && !theirs) CGWarpMouseCursorPosition(pointerBefore);
        if (previous) {
            if (!theirs) PutInFront(previous, NO);
            reply[@"in_front_for"] = @(Now() - since);
            reply[@"front_now"] = NameOfPid(FrontmostPid());
            reply[@"moved_on"] = @(theirs);
        } else if (!theirs && now == getpid()) {
            PutInFront(expected, NO);
        }
        active = forward = pointerTaken = movedOn = NO;
        previous = 0;
    }
    pthread_mutex_unlock(&lock);
    return reply;
}
