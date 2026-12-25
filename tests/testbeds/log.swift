// Every testbed writes what it received to <bundle>.log beside its bundle. The tests judge by that log, not by what the tool says about itself.
import AppKit

private let logURL = Bundle.main.bundleURL.deletingPathExtension().appendingPathExtension("log")

func log(_ line: String) {
    guard let handle = try? FileHandle(forWritingTo: logURL) else { return }
    handle.seekToEndOfFile()
    handle.write((line + "\n").data(using: .utf8)!)
    try? handle.close()
}

/// Logs activation and every key and click the process is handed, whatever view it lands in.
final class Watcher {
    private var monitor: Any?
    init() {
        for (name, line) in [(NSApplication.didBecomeActiveNotification, "active"), (NSApplication.didResignActiveNotification, "inactive")] {
            NotificationCenter.default.addObserver(forName: name, object: nil, queue: .main) { _ in log(line) }
        }
        monitor = NSEvent.addLocalMonitorForEvents(matching: [.keyDown, .leftMouseDown, .leftMouseUp, .rightMouseDown]) { event in
            switch event.type {
            case .keyDown: log("event key")
            case .leftMouseUp: log("event up")
            default: log("event click")
            }
            return event
        }
    }
}
