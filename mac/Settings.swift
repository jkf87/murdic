import AppKit
import AVFoundation
import OSLog

final class Settings: NSObject, NSWindowDelegate {
    private let window = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 460, height: 470),
                                  styleMask: [.titled, .closable, .miniaturizable],
                                  backing: .buffered, defer: false)
    private let status = NSTextField(wrappingLabelWithString: "")
    private let mic = NSButton()
    private let access = NSButton()
    private let listen = NSButton()
    private let micState = NSTextField(labelWithString: "")
    private let accessState = NSTextField(labelWithString: "")
    private let listenState = NSTextField(labelWithString: "")

    private let signatureState = NSTextField(wrappingLabelWithString: "")
    private let accessHint = NSTextField(wrappingLabelWithString: "")
    private let accessPath = NSTextField(wrappingLabelWithString: "")
    private let accessReset = NSButton()
    private var resettingAccess = false
    private var accessResetMessage: String?

    private let picker = NSPopUpButton()
    private let test = NSButton()
    private let level = NSProgressIndicator()
    private let currentInput = NSTextField(labelWithString: "")
    private let modelState = NSTextField(wrappingLabelWithString: "음성 모델 · 확인 중…")
    private let modelBar = NSProgressIndicator()
    private let modelRetry = NSButton()
    var selectInput: ((String?) -> Void)?
    var testInput: (() -> Void)?
    var closed: (() -> Void)?
    var retryModel: (() -> Void)?

    override init() {
        super.init()
        window.title = "murdic"
        window.isReleasedWhenClosed = false
        window.delegate = self
        let stack = NSStackView()
        stack.orientation = .vertical
        stack.alignment = .leading
        stack.spacing = 12
        status.font = .systemFont(ofSize: 15, weight: .semibold)
        stack.addArrangedSubview(status)
        signatureState.textColor = .systemRed
        signatureState.isHidden = true
        stack.addArrangedSubview(signatureState)
        currentInput.lineBreakMode = .byTruncatingTail
        stack.addArrangedSubview(currentInput)
        picker.target = self
        picker.action = #selector(picked)
        picker.widthAnchor.constraint(equalToConstant: 310).isActive = true
        test.title = "3초 테스트"
        test.target = self
        test.action = #selector(startTest)
        test.bezelStyle = .rounded
        stack.addArrangedSubview(NSStackView(views: [picker, test]))
        level.style = .bar
        level.isIndeterminate = false
        level.minValue = 0
        level.maxValue = 1
        level.widthAnchor.constraint(equalToConstant: 310).isActive = true
        stack.addArrangedSubview(level)
        modelState.font = .systemFont(ofSize: 13)
        modelState.widthAnchor.constraint(lessThanOrEqualToConstant: 300).isActive = true
        modelBar.style = .bar
        modelBar.isIndeterminate = false
        modelBar.minValue = 0
        modelBar.maxValue = 1
        modelBar.isHidden = true
        modelBar.widthAnchor.constraint(equalToConstant: 310).isActive = true
        modelRetry.title = "다시 받기"
        modelRetry.target = self
        modelRetry.action = #selector(startModelRetry)
        modelRetry.bezelStyle = .rounded
        modelRetry.isHidden = true
        let modelRow = NSStackView(views: [modelState, modelRetry])
        modelRow.spacing = 12
        stack.addArrangedSubview(modelRow)
        stack.addArrangedSubview(modelBar)
        currentInput.widthAnchor.constraint(lessThanOrEqualTo: stack.widthAnchor).isActive = true
        for (label, button, title, action) in [(micState, mic, "마이크 허용", #selector(requestMic)),
                                              (accessState, access, "손쉬운 사용 설정 열기", #selector(requestAccess)),
                                              (listenState, listen, "입력 모니터링 설정 열기", #selector(requestListen))] {
            button.title = title
            button.target = self
            button.action = action
            button.bezelStyle = .rounded
            let row = NSStackView(views: [label, button])
            row.spacing = 12
            stack.addArrangedSubview(row)
            if button === access {
                accessHint.font = .systemFont(ofSize: 12)
                accessHint.textColor = .secondaryLabelColor
                accessPath.font = .systemFont(ofSize: 11)
                accessPath.textColor = .secondaryLabelColor
                accessReset.title = "권한 다시 설정"
                accessReset.target = self
                accessReset.action = #selector(resetAccess)
                accessReset.bezelStyle = .rounded
                for view in [accessHint, accessPath, accessReset] {
                    view.isHidden = true
                    stack.addArrangedSubview(view)
                }
            }
        }
        let hint = NSTextField(wrappingLabelWithString: "권한을 켠 뒤 입력할 앱으로 이동하세요. 이 창을 닫아도 메뉴바에서 받아쓰기가 실행됩니다.")
        hint.textColor = .secondaryLabelColor
        stack.addArrangedSubview(hint)
        let content = window.contentView!
        stack.translatesAutoresizingMaskIntoConstraints = false
        content.addSubview(stack)
        NSLayoutConstraint.activate([
            stack.leadingAnchor.constraint(equalTo: content.leadingAnchor, constant: 24),
            stack.trailingAnchor.constraint(equalTo: content.trailingAnchor, constant: -24),
            stack.centerYAnchor.constraint(equalTo: content.centerYAnchor),
            hint.widthAnchor.constraint(lessThanOrEqualTo: stack.widthAnchor),
            status.widthAnchor.constraint(lessThanOrEqualTo: stack.widthAnchor),
            signatureState.widthAnchor.constraint(lessThanOrEqualTo: stack.widthAnchor),
            accessHint.widthAnchor.constraint(lessThanOrEqualTo: stack.widthAnchor),
            accessPath.widthAnchor.constraint(lessThanOrEqualTo: stack.widthAnchor)
        ])
        window.center()
    }

    func show() {
        NSApp.setActivationPolicy(.regular)
        NSApp.activate(ignoringOtherApps: true)
        window.makeKeyAndOrderFront(nil)
    }

    func windowWillClose(_ note: Notification) {
        closed?()
        NSApp.setActivationPolicy(.accessory)
    }

    @objc private func picked() { selectInput?(picker.selectedItem?.representedObject as? String) }
    @objc private func startTest() { testInput?() }
    @objc private func startModelRetry() { retryModel?() }

    func modelDownloading(_ fraction: Double) {
        modelState.stringValue = "음성 모델 받는 중 · \(Int(fraction * 100))%"
        modelState.textColor = .labelColor
        modelBar.doubleValue = fraction
        modelBar.isHidden = false
        modelRetry.isHidden = true
    }

    func modelReady() {
        modelState.stringValue = "✓  음성 모델 · 준비됨"
        modelState.textColor = .systemGreen
        modelBar.isHidden = true
        modelRetry.isHidden = true
    }

    // The reason is in the status line at the top; this row only says what state the model is in.
    func modelFailed() {
        modelState.stringValue = "음성 모델 · 준비 실패"
        modelState.textColor = .systemRed
        modelBar.isHidden = true
        modelRetry.isHidden = false
    }

    func updateInputs(_ selection: MicrophoneSelection) {
        currentInput.stringValue = "현재 마이크: " + (selection.active?.name ?? "없음")
        currentInput.toolTip = currentInput.stringValue
        picker.removeAllItems()
        picker.addItem(withTitle: selection.defaultTitle)
        for mic in selection.inputs.devices {
            // NSMenu supports identical display names; select by UID.
            let item = NSMenuItem(title: mic.name, action: nil, keyEquivalent: "")
            item.representedObject = mic.uid
            picker.menu?.addItem(item)
            if mic.uid == selection.pinnedUID { picker.select(item) }
        }
    }

    func testEnabled(_ enabled: Bool) { test.isEnabled = enabled }
    func updateLevel(_ db: Float) { level.doubleValue = min(1, max(0, (Double(db) + 60) / 60)) }

    func refresh(_ text: String, micAllowed: Bool, trusted: Bool, canListen: Bool) {
        status.stringValue = text
        updateAccessHelp(trusted)
        for (label, button, granted, name) in [(micState, mic, micAllowed, "마이크"),
                                                (accessState, access, trusted, "손쉬운 사용"),
                                                (listenState, listen, canListen, "입력 모니터링")] {
            label.stringValue = granted ? "✓  \(name) · 허용됨" : "\(name) · 승인 필요"
            label.textColor = granted ? .systemGreen : .labelColor
            button.isHidden = granted
        }
    }

    func signatureInvalid() {
        signatureState.stringValue = "앱 파일이 바뀌어 서명이 깨졌습니다. DMG에서 murdic을 다시 설치하세요."
        signatureState.isHidden = false
    }

    private func updateAccessHelp(_ trusted: Bool) {
        let attempted = UserDefaults.standard.bool(forKey: "openedAccessibilitySettings")
            || UserDefaults.standard.bool(forKey: "requestedSignedAccessibility")
        accessHint.isHidden = trusted || !attempted
        accessReset.isHidden = trusted || !attempted
        accessReset.isEnabled = !resettingAccess
        accessPath.isHidden = trusted
        accessPath.stringValue = "실행 중인 앱: " + Bundle.main.bundlePath
        accessHint.stringValue = accessResetMessage
            ?? "목록에 murdic이 켜져 있어도 안 되면 ‘권한 다시 설정’을 누르세요"
    }

    @objc private func resetAccess() {
        guard !resettingAccess, let identifier = Bundle.main.bundleIdentifier else { return }
        resettingAccess = true
        accessResetMessage = "권한 다시 설정 중…"
        updateAccessHelp(false)
        let process = Process()
        process.executableURL = URL(fileURLWithPath: "/usr/bin/tccutil")
        process.arguments = ["reset", "Accessibility", identifier]
        process.terminationHandler = { [weak self] process in
            DispatchQueue.main.async {
                guard let self else { return }
                self.resettingAccess = false
                if process.terminationStatus == 0 {
                    self.accessResetMessage = "목록에서 murdic을 다시 켜세요"
                    let options = [kAXTrustedCheckOptionPrompt.takeUnretainedValue() as String: true] as CFDictionary
                    _ = AXIsProcessTrustedWithOptions(options)
                    self.openPrivacy("Accessibility")
                } else {
                    self.accessResetMessage = "권한을 다시 설정하지 못했습니다. 다시 시도하세요."
                    Logger(subsystem: identifier, category: "permissions")
                        .error("Accessibility reset failed: \(process.terminationStatus)")
                }
                self.updateAccessHelp(AXIsProcessTrusted())
            }
        }
        do { try process.run() }
        catch {
            resettingAccess = false
            accessResetMessage = "권한을 다시 설정하지 못했습니다. 다시 시도하세요."
            Logger(subsystem: identifier, category: "permissions")
                .error("Accessibility reset failed: \(error.localizedDescription, privacy: .public)")
            updateAccessHelp(AXIsProcessTrusted())
        }
    }

    private func openPrivacy(_ pane: String) {
        if let url = URL(string: "x-apple.systempreferences:com.apple.preference.security?Privacy_" + pane) {
            NSWorkspace.shared.open(url)
        }
    }

    @objc private func requestMic() {
        if AVCaptureDevice.authorizationStatus(for: .audio) == .notDetermined {
            AVCaptureDevice.requestAccess(for: .audio) { _ in }
        } else { openPrivacy("Microphone") }
    }

    @objc func requestAccess() {
        let options = [kAXTrustedCheckOptionPrompt.takeUnretainedValue() as String: true] as CFDictionary
        if !AXIsProcessTrustedWithOptions(options) {
            UserDefaults.standard.set(true, forKey: "openedAccessibilitySettings")
            updateAccessHelp(false)
            openPrivacy("Accessibility")
        }
    }

    @objc private func requestListen() {
        if !CGRequestListenEventAccess() { openPrivacy("ListenEvent") }
    }
}
