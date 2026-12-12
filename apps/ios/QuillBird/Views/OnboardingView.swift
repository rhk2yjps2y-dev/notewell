import SwiftUI

struct OnboardingView: View {
    @Environment(AppModel.self) private var app

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 28) {
                VStack(alignment: .leading, spacing: 14) {
                    LogoMark(size: 64)
                    Text("QuillBird")
                        .font(.largeTitle.weight(.bold))
                    Text("Record a visit, get a draft clinical note. Choose where the work happens.")
                        .font(.title3)
                        .foregroundStyle(.secondary)
                }
                .padding(.top, 40)

                VStack(spacing: 14) {
                    ModeCard(
                        icon: "server.rack",
                        title: "Connect to a QuillBird server",
                        detail: "Your clinic's QuillBird server transcribes and writes notes. Nothing is stored on this device. Best quality, works on any iPhone or iPad.",
                        action: app.chooseServer
                    )
                    ModeCard(
                        icon: "iphone",
                        title: "Use on this device only",
                        detail: "Apple's on-device speech recognition and Apple Intelligence. No server and no internet needed. Notes stay encrypted on this device. Note writing needs iOS 26 and an Apple Intelligence capable device.",
                        action: app.chooseOnDevice
                    )
                }

                Text("QuillBird drafts notes for a licensed clinician to review and edit. It is not a medical device and does not give medical advice. Get the patient's consent before recording.")
                    .font(.footnote)
                    .foregroundStyle(.secondary)

                HStack(spacing: 18) {
                    Link("Website", destination: Brand.website)
                    Link("Source code", destination: Brand.source)
                }
                .font(.footnote)
            }
            .padding(24)
            .frame(maxWidth: 560, alignment: .leading)
            .frame(maxWidth: .infinity)
        }
    }
}

private struct ModeCard: View {
    let icon: String
    let title: String
    let detail: String
    let action: () -> Void

    var body: some View {
        Button(action: action) {
            HStack(alignment: .top, spacing: 14) {
                Image(systemName: icon)
                    .font(.title2)
                    .foregroundStyle(.tint)
                    .frame(width: 32)
                VStack(alignment: .leading, spacing: 6) {
                    Text(title).font(.headline).foregroundStyle(.primary)
                    Text(detail).font(.subheadline).foregroundStyle(.secondary)
                        .fixedSize(horizontal: false, vertical: true)
                }
                Spacer(minLength: 0)
                Image(systemName: "chevron.right").foregroundStyle(.tertiary).padding(.top, 4)
            }
            .multilineTextAlignment(.leading)
            .card()
        }
        .buttonStyle(.plain)
    }
}
