// One request per line on stdin, one reply per line on stdout. When stdin closes, whatever was in front before is put back and the process ends, so a parent killed outright still leaves the desk as it was.
#import "driver.h"

static void Say(Reply *reply) {
    static NSLock *lock;
    static dispatch_once_t once;
    dispatch_once(&once, ^{ lock = [NSLock new]; });
    NSData *line = nil;
    @try { line = [NSJSONSerialization dataWithJSONObject:reply options:0 error:nil]; } @catch (NSException *problem) {}
    if (!line) line = [@"{\"error\":\"the app returned text that cannot be passed on\"}" dataUsingEncoding:NSUTF8StringEncoding];
    [lock lock];
    fwrite(line.bytes, 1, line.length, stdout);
    fputc('\n', stdout);
    fflush(stdout);
    [lock unlock];
}

static void Finish(NSString *reason) {
    SetGivingUp();
    NSMutableDictionary *last = [GoBack() mutableCopy];
    last[@"stopped"] = reason;
    Say(last);
    _exit(0);
}

static Reply *Dispatch(NSDictionary *request) {
    NSString *op = request[@"op"];
    if ([op isEqual:@"hello"]) return @{@"trusted": @(AXIsProcessTrusted())};
    if ([op isEqual:@"apps"]) return RunningApps();
    if ([op isEqual:@"locate"]) return LocateApp(request[@"name"]);
    if ([op isEqual:@"launch"]) return LaunchApp(request[@"path"]);
    if ([op isEqual:@"attach"]) {
        AttachTo([request[@"pid"] intValue]);
        AXError web = AXUIElementSetAttributeValue(REF(TargetApp()), CFSTR("AXManualAccessibility"), kCFBooleanTrue);
        return @{@"chromium": @(web == kAXErrorSuccess)};
    }
    if (!TargetPid) return Failure(@"no app attached");
    if ([op isEqual:@"screen"]) return ReadScreen(request[@"window"]);
    if ([op isEqual:@"menu_bar"]) return ReadMenuBar();
    if ([op isEqual:@"focused"]) return ReadFocused(request[@"window"]);
    if ([op isEqual:@"act"]) return ActOnElement(request[@"action"], request);
    if ([op isEqual:@"type"]) return TypeText(request[@"text"]);
    if ([op isEqual:@"key"]) return PressKey(request[@"code"], request[@"text"], request[@"modifiers"], [request[@"hold"] doubleValue]);
    if ([op isEqual:@"pointer"]) return PointerAction(request);
    if ([op isEqual:@"wheel"]) return TurnWheel(request);
    if ([op isEqual:@"drop"]) return DropFile(request);
    if ([op isEqual:@"capture"]) return CaptureWindow(request[@"path"], request[@"window"]);
    if ([op isEqual:@"front"]) {
        NSString *why = BringForward(CurrentWindow(request[@"window"]));
        return why ? Failure(why) : @{};
    }
    if ([op isEqual:@"back"]) return GoBack();
    return Failure(@"unknown request");
}

/// An exception that escaped would end the process with the app still in front and a button still down.
static Reply *Answer(NSDictionary *request) {
    @try { return Dispatch(request); }
    @catch (NSException *problem) { return Failure([NSString stringWithFormat:@"the helper failed: %@", problem.reason]); }
}

int main(void) {
    @autoreleasepool {
        signal(SIGPIPE, SIG_IGN);
        signal(SIGINT, SIG_IGN);
        signal(SIGTERM, SIG_IGN);
        dispatch_queue_t watch = dispatch_queue_create("watch", DISPATCH_QUEUE_SERIAL), work = dispatch_queue_create("work", DISPATCH_QUEUE_SERIAL);
        dispatch_source_t ended = dispatch_source_create(DISPATCH_SOURCE_TYPE_SIGNAL, SIGTERM, 0, watch);
        dispatch_source_set_event_handler(ended, ^{ Finish(@"signal"); });
        dispatch_resume(ended);
        OnLimit(^(Reply *after) {
            NSMutableDictionary *last = [after mutableCopy];
            last[@"stopped"] = @"limit";
            Say(last);
            _exit(0);
        });
        [NSThread detachNewThreadWithBlock:^{
            char *line = NULL;
            size_t room = 0;
            ssize_t length;
            while ((length = getline(&line, &room, stdin)) > 0) {
                NSDictionary *request = [NSJSONSerialization JSONObjectWithData:[NSData dataWithBytes:line length:length] options:0 error:nil];
                dispatch_async(work, ^{
                    @autoreleasepool {
                        Reply *reply = [request isKindOfClass:NSDictionary.class] ? Answer(request) : Failure(@"not a request");
                        // Once the call is being ended, the line that says so is the only one left to say.
                        if (!GivingUp()) Say(reply);
                    }
                });
            }
            dispatch_async(watch, ^{ Finish(@"closed"); });
        }];
        [NSApplication sharedApplication];
        [NSApp setActivationPolicy:NSApplicationActivationPolicyAccessory];
        [NSApp run];
    }
    return 0;
}
