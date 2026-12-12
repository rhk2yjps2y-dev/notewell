import AVFoundation
import Foundation
import Observation

/// Records the visit to a temporary, encrypted .m4a file (AAC, 16 kHz mono: small and good for speech).
@Observable
@MainActor
final class Recorder: NSObject {
    enum State { case idle, recording, paused }

    private(set) var state: State = .idle
    private(set) var elapsed: TimeInterval = 0
    /// Recent input levels, 0…1, newest last, for the waveform.
    private(set) var levels: [Float] = Array(repeating: 0, count: 48)

    private var recorder: AVAudioRecorder?
    private var timer: Timer?
    private var fileURL: URL?
    private var interruptionObserver: NSObjectProtocol?

    static var recordingsDir: URL {
        FileManager.default.temporaryDirectory.appendingPathComponent("Recordings", isDirectory: true)
    }

    /// Removes leftover recordings (e.g. after a crash). Audio is never kept after transcription.
    static func cleanUp() {
        try? FileManager.default.removeItem(at: recordingsDir)
    }

    func start() async throws {
        guard await AVAudioApplication.requestRecordPermission() else {
            throw BackendError.message("Microphone access is off for QuillBird. Turn it on in Settings › QuillBird.")
        }
        let session = AVAudioSession.sharedInstance()
        try session.setCategory(.playAndRecord, mode: .spokenAudio, options: [.defaultToSpeaker, .allowBluetooth])
        try session.setActive(true)

        try FileManager.default.createDirectory(at: Self.recordingsDir, withIntermediateDirectories: true,
                                                attributes: [.protectionKey: FileProtectionType.completeUnlessOpen])
        let url = Self.recordingsDir.appendingPathComponent("visit-\(UUID().uuidString).m4a")
        let settings: [String: Any] = [
            AVFormatIDKey: Int(kAudioFormatMPEG4AAC),
            AVSampleRateKey: 16_000,
            AVNumberOfChannelsKey: 1,
            AVEncoderAudioQualityKey: AVAudioQuality.high.rawValue,
        ]
        let recorder = try AVAudioRecorder(url: url, settings: settings)
        recorder.isMeteringEnabled = true
        guard recorder.record() else { throw BackendError.message("Couldn't start recording.") }
        try? FileManager.default.setAttributes([.protectionKey: FileProtectionType.completeUnlessOpen], ofItemAtPath: url.path)

        self.recorder = recorder
        fileURL = url
        elapsed = 0
        levels = Array(repeating: 0, count: levels.count)
        state = .recording
        startTimer()
        observeInterruptions()
    }

    func pause() {
        guard state == .recording else { return }
        recorder?.pause()
        state = .paused
    }

    func resume() {
        guard state == .paused else { return }
        recorder?.record()
        state = .recording
    }

    /// Stops and returns the recording file. The caller deletes it after use.
    func stop() -> URL? {
        recorder?.stop()
        recorder = nil
        timer?.invalidate()
        timer = nil
        if let interruptionObserver { NotificationCenter.default.removeObserver(interruptionObserver) }
        interruptionObserver = nil
        try? AVAudioSession.sharedInstance().setActive(false, options: .notifyOthersOnDeactivation)
        state = .idle
        defer { fileURL = nil }
        return fileURL
    }

    func discard() {
        if let url = stop() { try? FileManager.default.removeItem(at: url) }
        elapsed = 0
    }

    private func startTimer() {
        timer?.invalidate()
        let timer = Timer(timeInterval: 0.1, repeats: true) { [weak self] _ in
            MainActor.assumeIsolated { self?.tick() }
        }
        RunLoop.main.add(timer, forMode: .common)
        self.timer = timer
    }

    private func tick() {
        guard let recorder else { return }
        elapsed = recorder.currentTime
        var level: Float = 0
        if state == .recording {
            recorder.updateMeters()
            let db = recorder.averagePower(forChannel: 0) // -160…0
            level = max(0, min(1, (db + 55) / 55))
        }
        levels.removeFirst()
        levels.append(level)
    }

    private func observeInterruptions() {
        interruptionObserver = NotificationCenter.default.addObserver(
            forName: AVAudioSession.interruptionNotification, object: nil, queue: .main
        ) { [weak self] note in
            let raw = note.userInfo?[AVAudioSessionInterruptionTypeKey] as? UInt
            MainActor.assumeIsolated {
                // A phone call pauses the recording; the clinician resumes it by hand.
                if raw == AVAudioSession.InterruptionType.began.rawValue { self?.pause() }
            }
        }
    }
}
