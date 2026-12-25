// The helper process behind computer.macos: it does what it is told, one JSON line per request, and never decides which control or route to use.
#import <Cocoa/Cocoa.h>

typedef NSDictionary<NSString *, id> Reply;
typedef id Element; // an AXUIElementRef
#define REF(element) ((__bridge AXUIElementRef)(element))

Reply *Failure(NSString *why);

// elements.m: reading and acting on accessibility elements.
extern pid_t TargetPid;
void AttachTo(pid_t pid);
Element TargetApp(void);
Element ElementNumbered(NSNumber *number);
id Attribute(Element element, NSString *name);
NSString *PlainText(id value);
CGRect FrameOf(Element element);
CGRect VisibleFrameOf(Element element);
Element CurrentWindow(NSNumber *chosen);
CGWindowID WindowNumberOf(Element window);
BOOL IsSameOrKin(Element one, Element other);
Reply *ReadScreen(NSNumber *chosenWindow);
Reply *ReadMenuBar(void);
Reply *ReadFocused(NSNumber *chosenWindow);
Reply *ActOnElement(NSString *action, NSDictionary *request);

// apps.m: which apps run, starting one, and the windows only the person may answer.
Reply *RunningApps(void);
Reply *LaunchApp(NSString *path);
Reply *LocateApp(NSString *name);
NSArray *PermissionWindows(void);

// front.m: bringing the app forward, and putting back what the person had. Everything that posts input goes through PostInput.
void SetGivingUp(void);
BOOL GivingUp(void);
pid_t FrontmostPid(void);
NSString *NameOfPid(pid_t pid);
NSString *BringForward(Element window);      // nil when the app is in front, otherwise why not
NSString *WaitIfInFront(void);               // before keys, which need no app in front: gives way to the person only when it is
NSString *TakePointer(void);                 // nil when the pointer may be used without bringing the app forward
BOOL IsForward(void);
NSString *PostInput(CGEventRef event, BOOL toProcess); // releases the event; nil when it was sent, otherwise why not
NSString *Pause(double seconds);             // sleeps, but returns why as soon as input must stop
void NoteAction(void);                       // before anything is done to the app from behind
void NoteLaunch(pid_t inFront);              // the target is being started while this app is in front
void NoticeArrival(void);                    // on every reading: takes charge when the app came to the front by itself
Reply *GoBack(void);
void OnLimit(void (^handler)(Reply *));

// input.m: keys and the pointer.
BOOL PointerIsOverTargetOrDock(void);
Reply *TypeText(NSString *text);
Reply *PressKey(NSNumber *code, NSString *text, NSArray *modifiers, double hold);
Reply *PointerAction(NSDictionary *request);
Reply *TurnWheel(NSDictionary *request);
Reply *DropFile(NSDictionary *request);

// capture.m
Reply *CaptureWindow(NSString *path, NSNumber *chosenWindow);
