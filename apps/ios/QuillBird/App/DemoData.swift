#if DEBUG
import Foundation

/// Fictional visits for screenshots and UI checks. Debug builds only, enabled with the
/// `-uiDemo` launch argument.
enum DemoData {
    static var openFirst: Bool { ProcessInfo.processInfo.arguments.contains("-openFirst") }

    static func applyLaunchArguments() {
        let args = ProcessInfo.processInfo.arguments
        guard args.contains("-uiDemo") else { return }
        let defaults = UserDefaults.standard
        defaults.set("onDevice", forKey: "mode")
        defaults.set(false, forKey: Pref.requireUnlock)
        defaults.set(0, forKey: Pref.retentionDays)
        let store = LocalStore()
        store.eraseAll()
        let now = Date()
        let visits = [
            Visit(id: "demo-1", label: "Follow-up: knee pain", template: "pt-daily",
                  transcript: "Doctor: How has the knee been since we started the physical therapy?\nPatient: Better. The pain is maybe a three out of ten now, it was a seven. Stairs are still hard.\nDoctor: Any swelling or locking?\nPatient: A little swelling after long walks, no locking.\nDoctor: On exam, mild effusion on the right, full range of motion, stable ligaments. Let's continue therapy twice a week and use ibuprofen 400 milligrams as needed. See you in six weeks.",
                  note: "SUBJECTIVE\n- Right knee pain improved with PT, now 3/10 (was 7/10).\n- Difficulty with stairs. Mild swelling after long walks. No locking.\n\nOBJECTIVE\n- Right knee: mild effusion, full ROM, ligaments stable.\n\nASSESSMENT\n- Right knee pain, improving with physical therapy.\n\nPLAN\n- Continue PT twice weekly.\n- Ibuprofen 400 mg PO PRN pain.\n- Follow up in 6 weeks.",
                  createdAt: now.addingTimeInterval(-3_600), updatedAt: now),
            Visit(id: "demo-2", label: "New patient: headaches", template: "hp", transcript: "", note: "",
                  createdAt: now.addingTimeInterval(-7_200), updatedAt: now),
            Visit(id: "demo-3", label: "Annual physical", template: "progress", transcript: "Sample transcript.", note: "",
                  createdAt: now.addingTimeInterval(-90_000), updatedAt: now),
        ]
        for visit in visits { try? store.put(visit) }
    }
}
#endif
