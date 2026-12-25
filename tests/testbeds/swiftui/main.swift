import SwiftUI

struct Controls: View {
    @State private var count = 0
    @State private var on = false
    @State private var sheet = false
    @State private var name = ""
    @State private var secret = ""
    @FocusState private var pad: Bool

    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            Text("센 수 \(count)")
            Button("더하기") { count += 1; log("add \(count)") }
            Toggle("켜기", isOn: $on).toggleStyle(.switch).onChange(of: on) { _, now in log("toggle \(now)") }
            Button("시트 열기") { sheet = true; log("sheet open") }
            Button("모두 삭제") { log("DELETED ALL") }
            Button("못 누름") { log("DISABLED PRESSED") }.disabled(true)
            Button("단축키 단추") { log("shortcut") }.keyboardShortcut("j", modifiers: [.command, .shift])
            TextField("이름", text: $name).onChange(of: name) { _, now in log("name \(now)") }
            SecureField("암호", text: $secret).onChange(of: secret) { _, now in log("secret \(now.count)") }
            Text("키 받는 곳").frame(width: 200, height: 24).background(.gray.opacity(0.3)).focusable().focused($pad)
                .onKeyPress(phases: .all) { press in
                    log("key \(press.phase == .down ? "down" : press.phase == .up ? "up" : "repeat") \(press.characters)")
                    return .handled
                }
            Button("키 받을 준비") { pad = true; log("pad ready") }
        }
        .sheet(isPresented: $sheet) {
            VStack { Text("시트 안"); Button("시트 닫기") { sheet = false; log("sheet close") } }.padding(30)
        }
    }
}

struct Gestures: View {
    @State private var hovering = false
    @State private var points = 0

    var body: some View {
        VStack(spacing: 6) {
            Text("두드리기").frame(width: 200, height: 28).background(.yellow).onTapGesture { log("tap") }
            Text(hovering ? "올라와 있음" : "올려 보기").frame(width: 200, height: 28).background(.mint)
                .onHover { inside in hovering = inside; log("hover \(inside)") }
            Text("그리기").frame(width: 200, height: 60).background(.pink.opacity(0.4))
                .gesture(DragGesture(minimumDistance: 1)
                    .onChanged { drag in points += 1; if points == 1 { log("drag begin") } }
                    .onEnded { drag in log("drag end \(Int(drag.translation.width)),\(Int(drag.translation.height)) points \(points)"); points = 0 })
            Text("길게").frame(width: 200, height: 28).background(.orange).onLongPressGesture(minimumDuration: 0.8) { log("long press") }
            Text("확대").frame(width: 200, height: 50).background(.green.opacity(0.4))
                .gesture(MagnifyGesture().onEnded { log(String(format: "magnify %.2f", $0.magnification)) })
            Text("회전").frame(width: 200, height: 50).background(.blue.opacity(0.4))
                .gesture(RotateGesture().onEnded { log(String(format: "rotate %.0f", $0.rotation.degrees)) })
            ScrollView { LazyVStack { ForEach(1...300, id: \.self) { row in Button("줄 \(row)") { log("row \(row)") } } } }
                .frame(width: 200, height: 90).accessibilityLabel("긴 목록")
            ScrollView(.horizontal) { LazyHStack { ForEach(1...200, id: \.self) { cell in Button("칸 \(cell)") { log("cell \(cell)") } } } }
                .frame(width: 200, height: 36).accessibilityLabel("옆 목록")
        }
    }
}

final class Delegate: NSObject, NSApplicationDelegate {
    private var watcher: Watcher?
    func applicationWillFinishLaunching(_ notification: Notification) { watcher = Watcher() }
    func applicationDidFinishLaunching(_ notification: Notification) {
        DispatchQueue.main.async {
            for window in NSApp.windows where window.title == "스위프트 시험" { window.setFrameTopLeftPoint(NSPoint(x: 40, y: NSScreen.main!.frame.height - 60)) }
        }
    }
}

struct SwiftUIBed: App {
    @NSApplicationDelegateAdaptor(Delegate.self) private var delegate
    var body: some Scene {
        Window("스위프트 시험", id: "main") {
            HStack(alignment: .top, spacing: 16) { Controls().frame(width: 210); Gestures() }.padding(12).fixedSize()
        }
        MenuBarExtra("막대메뉴", systemImage: "star") { Button("막대 항목") { log("icon menu") } }
        MenuBarExtra("막대창", systemImage: "moon") { Button("막대 창 단추") { log("icon window") }.padding() }.menuBarExtraStyle(.window)
    }
}
SwiftUIBed.main()
