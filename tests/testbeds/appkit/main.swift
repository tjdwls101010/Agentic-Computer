import AppKit

final class DropView: NSView {
    override init(frame: NSRect) { super.init(frame: frame); registerForDraggedTypes([.fileURL]) }
    required init?(coder: NSCoder) { nil }
    override func draw(_ dirty: NSRect) { NSColor.systemTeal.withAlphaComponent(0.4).setFill(); bounds.fill() }
    override func draggingEntered(_ sender: NSDraggingInfo) -> NSDragOperation { .copy }
    override func performDragOperation(_ sender: NSDraggingInfo) -> Bool {
        let files = sender.draggingPasteboard.readObjects(forClasses: [NSURL.self]) as? [URL] ?? []
        log("drop \(files.map(\.lastPathComponent).joined(separator: ","))")
        if files.first?.pathExtension == "front" { NSApp.activate(ignoringOtherApps: true) }
        return true
    }
    override func isAccessibilityElement() -> Bool { true }
    override func accessibilityRole() -> NSAccessibility.Role? { .group }
    override func accessibilityLabel() -> String? { "놓는 곳" }
}

/// Counts clicks and drags itself, the way a canvas does, and tells accessibility nothing about them.
final class ClickView: NSView {
    override func draw(_ dirty: NSRect) { NSColor.systemOrange.withAlphaComponent(0.4).setFill(); bounds.fill() }
    override func mouseDown(with event: NSEvent) { log("canvas click \(event.clickCount) \(event.modifierFlags.contains(.command) ? "cmd" : "plain")") }
    override func isAccessibilityElement() -> Bool { true }
    override func accessibilityRole() -> NSAccessibility.Role? { .group }
    override func accessibilityLabel() -> String? { "그림판" }
    override func menu(for event: NSEvent) -> NSMenu? {
        let menu = NSMenu()
        for title in ["복제하기", "지우기"] { menu.addItem(withTitle: title, action: #selector(Delegate.context(_:)), keyEquivalent: "").target = NSApp.delegate }
        return menu
    }
}

final class Delegate: NSObject, NSApplicationDelegate, NSTableViewDataSource, NSTableViewDelegate, NSTextFieldDelegate {
    private var watcher: Watcher?
    private var window: NSWindow!
    private var second: NSWindow!
    private let table = NSTableView()
    private let undo = UndoManager()
    private var changes = 0
    private let status = NSTextField(labelWithString: "바꾼 수 0")

    func applicationWillFinishLaunching(_ notification: Notification) { watcher = Watcher(); buildMenu() }

    func applicationDidFinishLaunching(_ notification: Notification) {
        let top = NSScreen.main!.frame.height - 60
        window = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 460, height: 420), styleMask: [.titled, .closable, .resizable, .miniaturizable], backing: .buffered, defer: false)
        window.title = "앱킷 시험"
        window.contentMinSize = NSSize(width: 460, height: 420)
        window.setFrameTopLeftPoint(NSPoint(x: 560, y: top))
        second = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 220, height: 90), styleMask: [.titled], backing: .buffered, defer: false)
        second.title = "둘째 창".decomposedStringWithCanonicalMapping
        second.setFrameTopLeftPoint(NSPoint(x: 1060, y: top))
        second.contentView!.addSubview(place(button("둘째 단추", #selector(secondPressed)), 20, 30, 120, 28))

        let view = window.contentView!
        let column = NSTableColumn(identifier: .init("name"))
        column.width = 170
        table.addTableColumn(column)
        table.headerView = nil
        table.allowsMultipleSelection = true
        table.dataSource = self
        table.delegate = self
        let scroll = NSScrollView()
        scroll.documentView = table
        scroll.hasVerticalScroller = true
        view.addSubview(place(scroll, 12, 270, 200, 130))

        let popup = NSPopUpButton()
        popup.addItems(withTitles: ["하나", "둘", "셋"])
        popup.target = self
        popup.action = #selector(picked(_:))
        popup.setAccessibilityLabel("고르기")
        view.addSubview(place(popup, 230, 372, 120, 26))
        let box = NSButton(checkboxWithTitle: "이미 켜짐", target: self, action: #selector(checked(_:)))
        box.state = .on
        view.addSubview(place(box, 230, 344, 120, 22))
        let slider = NSSlider(value: 10, minValue: 0, maxValue: 100, target: self, action: #selector(slid(_:)))
        slider.setAccessibilityLabel("크기")
        view.addSubview(place(slider, 230, 316, 120, 22))
        view.addSubview(place(button("바꾸기", #selector(change)), 230, 284, 100, 26))
        view.addSubview(place(status, 340, 288, 110, 20))
        view.addSubview(place(button("다른 이름으로", #selector(save)), 230, 252, 120, 26))
        view.addSubview(place(button("경고 띄우기", #selector(alert)), 230, 220, 120, 26))
        view.addSubview(place(button("나서기", #selector(stepForward)), 360, 220, 80, 26))
        for (index, title) in ["보통 칸", "보내는 칸"].enumerated() {
            let field = NSTextField()
            field.setAccessibilityLabel(title)
            field.identifier = .init(title)
            field.delegate = self
            field.target = self
            field.action = #selector(entered(_:))
            field.cell!.sendsActionOnEndEditing = false
            view.addSubview(place(field, 12, 232 - CGFloat(index) * 32, 200, 24))
        }
        let late = LateField(frame: NSRect(x: 230, y: 172, width: 200, height: 24))
        view.addSubview(late)
        view.addSubview(place(DropView(frame: .zero), 12, 20, 200, 120))
        view.addSubview(place(ClickView(), 230, 20, 200, 120))
        second.orderBack(nil)
        window.orderBack(nil)
        window.makeFirstResponder(nil)
    }

    private func place<V: NSView>(_ view: V, _ x: CGFloat, _ y: CGFloat, _ width: CGFloat, _ height: CGFloat) -> V {
        view.frame = NSRect(x: x, y: y, width: width, height: height)
        view.autoresizingMask = [.maxXMargin, .minYMargin]
        return view
    }
    private func button(_ title: String, _ action: Selector) -> NSButton { NSButton(title: title, target: self, action: action) }

    private func buildMenu() {
        let bar = NSMenu()
        func add(_ title: String, _ items: [(String, Selector, String)]) {
            let menu = NSMenu(title: title)
            for (name, action, key) in items { menu.addItem(withTitle: name, action: action, keyEquivalent: key).target = name == "종료" ? NSApp : self }
            let item = NSMenuItem()
            item.submenu = menu
            bar.addItem(item)
        }
        add("앱킷", [("종료", #selector(NSApplication.terminate(_:)), "q")])
        add("편집", [("실행 취소", #selector(undoChange), "z"), ("찾기…", #selector(find), "f")])
        NSApp.mainMenu = bar
    }

    @objc private func secondPressed() { log("second") }
    @objc private func picked(_ sender: NSPopUpButton) { log("pick \(sender.titleOfSelectedItem ?? "-")") }
    @objc private func checked(_ sender: NSButton) { log("check \(sender.state.rawValue)") }
    @objc private func slid(_ sender: NSSlider) { log("slide \(Int(sender.doubleValue))") }
    @objc private func find() { log("find") }
    @objc private func entered(_ sender: NSTextField) { log("sent \(sender.stringValue)"); sender.stringValue = "" }
    @objc func context(_ sender: NSMenuItem) { log("context \(sender.title)") }
    @objc private func alert() {
        log("alert")
        let alert = NSAlert()
        alert.messageText = "멈춘 창"
        alert.addButton(withTitle: "알겠음")
        alert.runModal()
        log("alert closed")
    }
    @objc private func stepForward() { log("step forward"); NSApp.activate(ignoringOtherApps: true) }
    @objc private func change() {
        changes += 1
        status.stringValue = "바꾼 수 \(changes)"
        log("change \(changes)")
        undo.registerUndo(withTarget: self) { target in
            target.changes -= 1
            target.status.stringValue = "바꾼 수 \(target.changes)"
            log("undone to \(target.changes)")
        }
    }
    @objc private func undoChange() { undo.undo() }
    @objc private func save() {
        let panel = NSSavePanel()
        panel.nameFieldStringValue = "처음 이름.txt"
        panel.directoryURL = Bundle.main.bundleURL.deletingLastPathComponent().appendingPathComponent("saved")
        panel.beginSheetModal(for: window) { answer in
            guard answer == .OK, let url = panel.url else { log("save cancelled"); return }
            try? "저장됨".write(to: url, atomically: true, encoding: .utf8)
            log("save \(url.lastPathComponent)")
        }
    }

    // Only an active app can undo here, as in apps whose menus act on the key window.
    @objc func validateMenuItem(_ item: NSMenuItem) -> Bool { item.action == #selector(undoChange) ? NSApp.isActive && undo.canUndo : true }

    func numberOfRows(in tableView: NSTableView) -> Int { 12 }
    func tableView(_ tableView: NSTableView, viewFor column: NSTableColumn?, row: Int) -> NSView? { NSTextField(labelWithString: "항목 \(row + 1)") }
    func tableViewSelectionDidChange(_ notification: Notification) { log("select \(table.selectedRowIndexes.map { String($0 + 1) }.joined(separator: ","))") }
    func controlTextDidChange(_ notification: Notification) {
        guard let field = notification.object as? NSTextField, let name = field.identifier?.rawValue else { return }
        log("text \(name) \(field.stringValue)")
    }
}

/// Takes each character at once and shows it, and tells accessibility, only 0.7 s later.
final class LateField: NSView {
    private var shown = ""
    private var taken = ""
    override var acceptsFirstResponder: Bool { true }
    override func draw(_ dirty: NSRect) { NSColor.textBackgroundColor.setFill(); bounds.fill(); (shown as NSString).draw(at: NSPoint(x: 4, y: 4)) }
    override func keyDown(with event: NSEvent) {
        taken += event.characters ?? ""
        log("late \(taken)")
        let now = taken
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.7) { self.shown = now; self.needsDisplay = true }
    }
    override func isAccessibilityElement() -> Bool { true }
    override func accessibilityRole() -> NSAccessibility.Role? { .textField }
    override func accessibilityLabel() -> String? { "늦게 보이는 칸" }
    override func accessibilityValue() -> Any? { shown }
    override func isAccessibilityFocused() -> Bool { window?.firstResponder === self }
    override func setAccessibilityFocused(_ focused: Bool) { if focused { window?.makeFirstResponder(self) } }
}

let app = NSApplication.shared
let delegate = Delegate()
app.delegate = delegate
app.setActivationPolicy(.regular)
app.run()
