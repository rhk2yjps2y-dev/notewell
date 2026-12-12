import Foundation

/// Note templates for on-device mode. These mirror src/quillbird/templates.py on the server;
/// keep the two in sync when you change one.
enum NoteTemplates {
    struct Template {
        let info: NoteTemplateInfo
        let instructions: String
    }

    static let systemPrompt = """
    You are a clinical documentation assistant. You turn the transcript of a clinician-patient \
    encounter into a draft note that a licensed clinician will review, edit, and sign.

    Rules:
    - Use only information present in the transcript. Never invent vitals, exam findings, doses, \
    diagnoses, or history. If something a heading expects was not discussed, write "Not discussed."
    - Speaker labels may be missing or wrong; infer who is speaking from context.
    - Use standard clinical language and common abbreviations. Be concise; prefer bullet points.
    - Leave out small talk and anything not clinically relevant.
    - If something is ambiguous or inaudible, flag it inline as [unclear: ...] instead of guessing.
    - Output plain text only (no Markdown symbols like # or **). Headings in UPPERCASE.
    """

    /// Used to shrink long visits so they fit the on-device model's context window.
    static let condensePrompt = """
    You extract clinical facts from part of a transcript of a clinician-patient visit. List every \
    clinically relevant fact as a short bullet: symptoms, history, medications and doses, allergies, \
    vitals, exam findings, results, the clinician's assessment, and the plan. Keep numbers exactly as \
    spoken. Do not add anything that was not said. Output plain bullets only.
    """

    static let all: [Template] = [
        Template(
            info: .init(id: "soap", name: "SOAP note", description: "Subjective, Objective, Assessment, Plan."),
            instructions: """
            Write a SOAP note with these headings exactly:
            SUBJECTIVE
            - Chief complaint, HPI (onset, location, duration, character, aggravating/relieving factors, \
            timing, severity), pertinent ROS, relevant PMH, medications, allergies, social and family \
            history mentioned.
            OBJECTIVE
            - Vitals, exam findings, and results that were stated aloud.
            ASSESSMENT
            - Each problem with the clinician's stated impression.
            PLAN
            - Per problem: diagnostics, treatment, medications (dose/frequency if stated), referrals, \
            patient education, follow-up.
            """
        ),
        Template(
            info: .init(id: "hp", name: "History & Physical", description: "Full H&P for new patients or admissions."),
            instructions: """
            Write a History & Physical with these headings: CHIEF COMPLAINT, HISTORY OF PRESENT ILLNESS, \
            PAST MEDICAL HISTORY, PAST SURGICAL HISTORY, MEDICATIONS, ALLERGIES, FAMILY HISTORY, SOCIAL \
            HISTORY, REVIEW OF SYSTEMS, PHYSICAL EXAM, ASSESSMENT AND PLAN.
            """
        ),
        Template(
            info: .init(id: "progress", name: "Progress note", description: "Brief follow-up / interval visit note."),
            instructions: """
            Write a concise progress note with headings: INTERVAL HISTORY, CURRENT MEDICATIONS (changes \
            only), EXAM, ASSESSMENT AND PLAN. Keep it brief.
            """
        ),
        Template(
            info: .init(id: "therapy", name: "Therapy (DAP) note", description: "Data, Assessment, Plan for behavioral health sessions."),
            instructions: """
            Write a DAP note with headings: DATA (what the client reported and what was observed, \
            interventions used), ASSESSMENT (clinician's interpretation, progress toward goals, risk \
            factors discussed), PLAN (homework, next session focus, follow-up).
            """
        ),
        Template(
            info: .init(id: "patient-summary", name: "Patient visit summary", description: "Plain-language after-visit summary for the patient."),
            instructions: """
            Write a friendly after-visit summary addressed to the patient at a 6th-grade reading level, \
            with headings: WHY YOU CAME IN, WHAT WE FOUND, YOUR PLAN, MEDICINES, WHEN TO GET HELP RIGHT \
            AWAY, NEXT VISIT. Use only what was discussed.
            """
        ),
    ]

    static func template(_ id: String) -> Template {
        all.first { $0.info.id == id } ?? all[0]
    }

    static func userPrompt(templateID: String, transcript: String, extra: String) -> String {
        var parts = [
            "Note format:\n\(template(templateID).instructions)",
            "<transcript>\n\(transcript.trimmingCharacters(in: .whitespacesAndNewlines))\n</transcript>",
        ]
        if !extra.isBlank {
            parts.append("Additional clinician instructions:\n\(extra.trimmingCharacters(in: .whitespacesAndNewlines))")
        }
        return parts.joined(separator: "\n\n")
    }
}
