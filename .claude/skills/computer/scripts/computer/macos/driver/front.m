#import "driver.h"
#import <pthread.h>
#import <stdatomic.h>

static const double kQuiet = 1, kLongestWait = 5, kLongestInFront = 15, kReactsWithin = 3;

/// How far the desk is ours at the moment.
typedef enum {
    Behind,      // not at all: the app is left where it is, and gets keys at most
    PointerOnly, // the pointer, while the person's app stays in front
    InFront,     // the app is in front and gets real input
} Hold;

// Everything below is shared between the thread that carries out requests and the ones that end the call, and is only touched with the lock held, but for the two flags.
static pthread_mutex_t lock = PTHREAD_MUTEX_INITIALIZER;
static atomic_bool givingUp;
static atomic_bool arriving; // the app is being brought forward right now
static Hold hold;
static BOOL landed;          // the app was seen in front since it is to be held there; before that it can still be on its way
static BOOL waited;          // the person was given their pause; one call waits once
static NSString *movedOn;    // the app the person went to; from then on nothing is put back
static pid_t personsApp;     // what to put back; 0 when the target was in front by the person's own choice
static double since;
static pid_t lastOther;      // the app last seen in front while the target was behind
static double lastAction;    // when the target was last made to do something from behind
static BOOL pointerTaken;
static CGPoint pointerBefore;
static int heldButton = -1;
static NSMutableDictionary<NSNumber *, NSNumber *> *heldKeys; // key code -> sent to the process only
static dispatch_source_t limit;
static void (^limitHandler)(Reply *);
static Element raised;

static double Now(void) { return CFAbsoluteTimeGetCurrent(); }

void SetGivingUp(void) { atomic_store(&givingUp, true); }
BOOL GivingUp(void) { return atomic_load(&givingUp); }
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

static void EndLimit(void) {
    if (limit) dispatch_source_cancel(limit);
    limit = nil;
}

static void HoldInFront(pid_t putBack) {
    hold = InFront;
    landed = NO;
    personsApp = putBack;
    since = Now();
    EndLimit();
    if (!putBack || GivingUp()) return;
    limit = dispatch_source_create(DISPATCH_SOURCE_TYPE_TIMER, 0, 0, dispatch_get_global_queue(QOS_CLASS_USER_INTERACTIVE, 0));
    dispatch_source_set_timer(limit, dispatch_time(DISPATCH_TIME_NOW, (int64_t)(kLongestInFront * NSEC_PER_SEC)), DISPATCH_TIME_FOREVER, 50 * NSEC_PER_MSEC);
    dispatch_source_set_event_handler(limit, ^{
        SetGivingUp();
        Reply *after = GoBack();
        if (limitHandler) limitHandler(after);
    });
    dispatch_resume(limit);
}

/// Some apps come to the front by themselves when something in them is pressed. Typing is no sign that the person went there: they may well be typing in the app they were in.
static BOOL CameByItself(void) {
    double ago = Now() - lastAction;
    if (!lastAction || ago > kReactsWithin) return NO;
    BOOL clicked = CGEventSourceSecondsSinceLastEventType(kCGEventSourceStateHIDSystemState, kCGEventLeftMouseDown) < ago;
    return !(clicked && PointerIsOverTargetOrDock());
}

/// The one place that judges who is in front. It brings the state in line with that, and says why no more input may go out, or nil. Called with the lock held.
static NSString *Check(void) {
    pid_t now = FrontmostPid();
    // Dragging a file in starts from a window of this process, which macOS can count as the app in front for that moment.
    if (!movedOn && now != getpid()) {
        if (hold == Behind && now != TargetPid) {
            lastOther = now;
        } else if (hold == Behind && lastOther) {
            if (CameByItself()) HoldInFront(lastOther);
            lastOther = 0;
        } else if (hold == PointerOnly && now == TargetPid) {
            HoldInFront(personsApp); // it came forward for what was dropped on it
        } else if (hold == InFront && now == TargetPid) {
            landed = YES;
        } else if (hold == InFront && kill(TargetPid, 0) != 0) {
            return @"the app quit";
        } else if (hold != Behind && now != personsApp) {
            movedOn = NameOfPid(now);
        } else if (hold == InFront && landed) {
            movedOn = NameOfPid(now);
        }
    }
    return GivingUp() ? @"stopped" : movedOn ? [@"the user switched to " stringByAppendingString:movedOn] : nil;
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

void NoteAction(void) {
    pthread_mutex_lock(&lock);
    lastAction = Now();
    pthread_mutex_unlock(&lock);
}

void NoteLaunch(pid_t inFront) {
    pthread_mutex_lock(&lock);
    lastOther = inFront;
    lastAction = Now();
    pthread_mutex_unlock(&lock);
}

void NoticeArrival(void) {
    pthread_mutex_lock(&lock);
    Check();
    pthread_mutex_unlock(&lock);
}

/// Waits for a pause in the person's input when none was waited for yet; then calls take, with the lock held, unless input may not go out.
static NSString *AfterAPause(BOOL (^needed)(void), void (^take)(void)) {
    pthread_mutex_lock(&lock);
    NSString *why = Check();
    // Also when the app came forward by itself: the person may still be typing.
    BOOL wait = !why && !waited && (hold != Behind || needed());
    pthread_mutex_unlock(&lock);
    if (wait) WaitForAPause();
    pthread_mutex_lock(&lock);
    if (wait) waited = YES;
    why = Check(); // the person may have used the pause to go elsewhere
    if (!why && needed()) take();
    pthread_mutex_unlock(&lock);
    return why;
}

NSString *WaitIfInFront(void) {
    return AfterAPause(^{ return (BOOL)(hold == Behind && FrontmostPid() == TargetPid); }, ^{ HoldInFront(0); });
}

NSString *TakePointer(void) {
    return AfterAPause(^{ return (BOOL)(hold == Behind); }, ^{
        pid_t now = FrontmostPid();
        if (now == TargetPid) {
            HoldInFront(0);
        } else {
            hold = PointerOnly;
            personsApp = now;
        }
    });
}

NSString *BringForward(Element window) {
    __block BOOL bring = NO;
    NSString *why = AfterAPause(^{ return (BOOL)(hold != InFront); }, ^{
        pid_t now = FrontmostPid();
        bring = now != TargetPid;
        if (bring) atomic_store(&arriving, true);
        HoldInFront(!bring ? 0 : hold == PointerOnly ? personsApp : now);
    });
    if (why) return why;

    // Without the lock, because an app that does not answer can hold these up, and ending the call must not wait for them.
    if (bring) {
        PutInFront(TargetPid, YES);
        // macOS counts the app as in front before the app itself has taken notice, and until then it can swallow a click.
        for (double end = Now() + 0.5; Now() < end && !GivingUp() && ![Attribute(TargetApp(), @"AXFrontmost") isEqual:@YES];) usleep(20000);
    }
    BOOL raise = window && ![window isEqual:raised] && !GivingUp();
    if (raise) {
        AXUIElementSetMessagingTimeout(REF(window), 0.5);
        AXUIElementPerformAction(REF(window), kAXRaiseAction);
        AXUIElementSetAttributeValue(REF(window), kAXMainAttribute, kCFBooleanTrue);
        AXUIElementSetMessagingTimeout(REF(window), 0);
        raised = window;
    }
    if ((bring || raise) && !GivingUp()) usleep(120000);
    pthread_mutex_lock(&lock);
    why = Check();
    if (!why && !landed) {
        why = @"could not bring the app forward";
        hold = Behind;
        personsApp = 0;
        lastOther = 0;
        EndLimit();
    }
    pthread_mutex_unlock(&lock);
    atomic_store(&arriving, false);
    return why;
}

static BOOL IsPointerEvent(CGEventType type) { return type != kCGEventKeyDown && type != kCGEventKeyUp && type != kCGEventFlagsChanged; }

NSString *PostInput(CGEventRef event, BOOL toProcess) {
    pthread_mutex_lock(&lock);
    NSString *why = Check();
    CGEventType type = CGEventGetType(event);
    if (why) {
        LetGo();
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
        NSString *why = Check();
        if (why) LetGo();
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
    Check(); // the target may have come forward, or the person gone elsewhere, only now
    EndLimit();
    NSMutableDictionary *reply = [NSMutableDictionary dictionary];
    if (pointerTaken && !movedOn) CGWarpMouseCursorPosition(pointerBefore);
    if (personsApp && hold == InFront) {
        if (!movedOn) PutInFront(personsApp, NO);
        reply[@"in_front_for"] = @(Now() - since);
        reply[@"front_now"] = NameOfPid(FrontmostPid());
        reply[@"moved_on"] = @(movedOn != nil);
    } else if (personsApp && FrontmostPid() == getpid()) {
        PutInFront(personsApp, NO);
    }
    hold = Behind;
    pointerTaken = landed = waited = NO;
    movedOn = nil;
    personsApp = 0;
    lastOther = 0;
    pthread_mutex_unlock(&lock);
    return reply;
}
