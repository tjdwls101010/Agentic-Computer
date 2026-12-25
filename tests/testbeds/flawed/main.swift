// A small app with four planted flaws, each beside a sound twin, for checking whether a model using the skill finds them by using the app (the plan's verification 6). The model gets the built app only, never this file.
//   flaw                                             sound twin
//   "PDF로 내보내기…" is cut off by its frame           "목록 비우기" is not
//   "소리로 알리기" is forgotten when the app restarts    "시작할 때 창 열기" is kept
//   the info icon beside "하루 목표" shows nothing        the one beside "쉬는 시간" explains itself on hover
//   ⌘E (기록 > 내보내기) does nothing                   ⌘N (기록 > 새 기록) adds an entry
import SwiftUI

final class Store: ObservableObject {
    @Published var entries = ["아침 글쓰기 25분", "메일 정리 10분"]
    @Published var exported = false
}

struct InfoIcon: View {
    let text: String?
    @State private var shown = false
    var body: some View {
        Image(systemName: "info.circle").foregroundStyle(.secondary).accessibilityLabel("설명")
            .onHover { shown = $0 && text != nil }
            .popover(isPresented: $shown, arrowEdge: .trailing) { Text(text ?? "").padding(10) }
    }
}

struct Main: View {
    @ObservedObject var store: Store
    @AppStorage("opensAtLaunch") private var opensAtLaunch = false
    @State private var sound = false
    @State private var goal = 4
    @State private var rest = 5

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            Text("오늘의 기록").font(.title2.bold())
            List(store.entries, id: \.self) { Text($0) }.frame(height: 120)
            HStack {
                Button { store.exported = true } label: { Text("PDF로 내보내기…").lineLimit(1).frame(width: 62) }
                Button("목록 비우기") { store.entries = [] }
                if store.exported { Text("내보냈습니다").foregroundStyle(.secondary) }
            }
            Divider()
            HStack { Stepper("하루 목표 \(goal)번", value: $goal, in: 1...12); InfoIcon(text: nil) }
            HStack { Stepper("쉬는 시간 \(rest)분", value: $rest, in: 1...30); InfoIcon(text: "기록 하나를 마치면 이만큼 쉬도록 알려 줍니다") }
            Toggle("소리로 알리기", isOn: $sound)
            Toggle("시작할 때 창 열기", isOn: $opensAtLaunch)
        }
        .padding(20).frame(width: 340)
    }
}

struct Flawed: App {
    @StateObject private var store = Store()
    var body: some Scene {
        Window("집중 기록", id: "main") { Main(store: store) }.windowResizability(.contentSize)
            .commands {
                CommandMenu("기록") {
                    Button("새 기록") { store.entries.append("새 기록 \(store.entries.count + 1)") }.keyboardShortcut("n")
                    Button("내보내기") {}.keyboardShortcut("e")
                }
            }
    }
}
Flawed.main()
