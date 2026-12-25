// What the desk of the person at this Mac looks like, asked from outside the tool: desk front | pointer | clipboard | source [ID] | activate PID | type SECONDS
import AppKit
import Carbon

let words = CommandLine.arguments.dropFirst()
switch words.first {
case "front":
    print(NSWorkspace.shared.frontmostApplication?.processIdentifier ?? 0)
case "pointer":
    let at = CGEvent(source: nil)!.location
    print(Int(at.x.rounded()), Int(at.y.rounded()), CGEventSource.buttonState(.combinedSessionState, button: .left) || CGEventSource.buttonState(.combinedSessionState, button: .right) ? "down" : "up")
case "clipboard":
    print(NSPasteboard.general.changeCount)
case "source":
    let current = TISCopyCurrentKeyboardInputSource().takeRetainedValue()
    print(Unmanaged<CFString>.fromOpaque(TISGetInputSourceProperty(current, kTISPropertyInputSourceID)).takeUnretainedValue())
    if let wanted = words.dropFirst().first, let found = (TISCreateInputSourceList([kTISPropertyInputSourceID: wanted] as CFDictionary, false).takeRetainedValue() as! [TISInputSource]).first { TISSelectInputSource(found) }
case "activate":
    let app = AXUIElementCreateApplication(pid_t(words.dropFirst().first!)!)
    AXUIElementSetAttributeValue(app, kAXFrontmostAttribute as CFString, kCFBooleanTrue)
case "type":
    // What a person typing in another app looks like to macOS: key events from the hardware side, addressed to no one in particular.
    let end = Date().addingTimeInterval(Double(words.dropFirst().first!)!)
    while Date() < end {
        for down in [true, false] { CGEvent(keyboardEventSource: CGEventSource(stateID: .hidSystemState), virtualKey: 80, keyDown: down)?.post(tap: .cghidEventTap) } // F19 does nothing
        usleep(60000)
    }
default:
    exit(2)
}
