import Foundation
import Speech

/// Transcribes a recording with Apple's speech recognizer, forced to run on the device so the
/// audio never leaves it.
enum OnDeviceTranscriber {
    static func authorize() async -> Bool {
        let status = await withCheckedContinuation { (c: CheckedContinuation<SFSpeechRecognizerAuthorizationStatus, Never>) in
            SFSpeechRecognizer.requestAuthorization { c.resume(returning: $0) }
        }
        return status == .authorized
    }

    static var isAvailable: Bool {
        guard let recognizer = SFSpeechRecognizer(locale: Locale(identifier: "en-US")) else { return false }
        return recognizer.supportsOnDeviceRecognition
    }

    static func transcribe(fileURL: URL) async throws -> String {
        guard await authorize() else {
            throw BackendError.message("Speech recognition is off for QuillBird. Turn it on in Settings › Privacy & Security › Speech Recognition.")
        }
        let recognizer = SFSpeechRecognizer(locale: Locale.current) ?? SFSpeechRecognizer(locale: Locale(identifier: "en-US"))
        guard let recognizer, recognizer.supportsOnDeviceRecognition else {
            throw BackendError.message("On-device speech recognition isn't available for this language on this device.")
        }
        let request = SFSpeechURLRecognitionRequest(url: fileURL)
        request.requiresOnDeviceRecognition = true
        request.shouldReportPartialResults = false
        request.addsPunctuation = true
        request.taskHint = .dictation
        request.contextualStrings = [
            "hypertension", "hyperlipidemia", "metformin", "lisinopril", "atorvastatin", "albuterol",
            "ibuprofen", "acetaminophen", "amoxicillin", "levothyroxine", "shortness of breath",
            "chest pain", "blood pressure", "milligrams", "twice daily", "follow-up",
        ]

        let state = RecognitionState()
        return try await withTaskCancellationHandler {
            try await withCheckedThrowingContinuation { (continuation: CheckedContinuation<String, Error>) in
                let task = recognizer.recognitionTask(with: request) { result, error in
                    if let result, result.isFinal {
                        guard state.finish() else { return }
                        continuation.resume(returning: result.bestTranscription.formattedString)
                    } else if let error {
                        guard state.finish() else { return }
                        let nsError = error as NSError
                        // "No speech detected" is reported as an error; treat it as an empty transcript.
                        if nsError.domain == "kAFAssistantErrorDomain" && [1110, 203].contains(nsError.code) {
                            continuation.resume(returning: "")
                        } else {
                            continuation.resume(throwing: BackendError.message("Transcription failed: \(error.localizedDescription)"))
                        }
                    }
                }
                state.setTask(task)
            }
        } onCancel: {
            state.cancel()
        }
    }
}

/// Makes sure the continuation is resumed exactly once and lets cancellation reach the task.
private final class RecognitionState: @unchecked Sendable {
    private let lock = NSLock()
    private var finished = false
    private var task: SFSpeechRecognitionTask?

    func finish() -> Bool {
        lock.lock(); defer { lock.unlock() }
        if finished { return false }
        finished = true
        return true
    }

    func setTask(_ task: SFSpeechRecognitionTask) {
        lock.lock(); defer { lock.unlock() }
        self.task = task
    }

    func cancel() {
        lock.lock(); let task = self.task; lock.unlock()
        task?.cancel()
    }
}
