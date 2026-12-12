"""Note templates. Add your own by appending to TEMPLATES (PRs welcome!)."""

from __future__ import annotations

from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class NoteTemplate:
    id: str
    name: str
    description: str
    instructions: str

    def public(self) -> dict[str, str]:
        d = asdict(self)
        d.pop("instructions")
        return d


TEMPLATES: dict[str, NoteTemplate] = {
    t.id: t
    for t in [
        NoteTemplate(
            id="soap",
            name="SOAP note",
            description="Subjective, Objective, Assessment, Plan.",
            instructions=(
                "Write a SOAP note with these headings exactly:\n"
                "SUBJECTIVE\n- Chief complaint, HPI (onset, location, duration, character, "
                "aggravating/relieving factors, timing, severity), pertinent ROS, relevant PMH, "
                "medications, allergies, social and family history mentioned.\n"
                "OBJECTIVE\n- Vitals, exam findings, and results that were stated aloud.\n"
                "ASSESSMENT\n- Each problem with the clinician's stated impression.\n"
                "PLAN\n- Per problem: diagnostics, treatment, medications (dose/frequency if "
                "stated), referrals, patient education, follow-up."
            ),
        ),
        NoteTemplate(
            id="hp",
            name="History & Physical",
            description="Full H&P for new patients or admissions.",
            instructions=(
                "Write a History & Physical with these headings: CHIEF COMPLAINT, HISTORY OF "
                "PRESENT ILLNESS, PAST MEDICAL HISTORY, PAST SURGICAL HISTORY, MEDICATIONS, "
                "ALLERGIES, FAMILY HISTORY, SOCIAL HISTORY, REVIEW OF SYSTEMS, PHYSICAL EXAM, "
                "ASSESSMENT AND PLAN."
            ),
        ),
        NoteTemplate(
            id="progress",
            name="Progress note",
            description="Brief follow-up / interval visit note.",
            instructions=(
                "Write a concise progress note with headings: INTERVAL HISTORY, CURRENT "
                "MEDICATIONS (changes only), EXAM, ASSESSMENT AND PLAN. Keep it brief."
            ),
        ),
        NoteTemplate(
            id="therapy",
            name="Therapy (DAP) note",
            description="Data, Assessment, Plan for behavioral health sessions.",
            instructions=(
                "Write a DAP note with headings: DATA (what the client reported and what was "
                "observed, interventions used), ASSESSMENT (clinician's interpretation, progress "
                "toward goals, risk factors discussed), PLAN (homework, next session focus, "
                "follow-up)."
            ),
        ),
        NoteTemplate(
            id="patient-summary",
            name="Patient visit summary",
            description="Plain-language after-visit summary for the patient.",
            instructions=(
                "Write a friendly after-visit summary addressed to the patient at a 6th-grade "
                "reading level, with headings: WHY YOU CAME IN, WHAT WE FOUND, YOUR PLAN, "
                "MEDICINES, WHEN TO GET HELP RIGHT AWAY, NEXT VISIT. Use only what was discussed."
            ),
        ),
    ]
}

SYSTEM_PROMPT = """You are a clinical documentation assistant. You turn the transcript of a \
clinician-patient encounter into a draft note that a licensed clinician will review, edit, and sign.

Rules:
- Use only information present in the transcript. Never invent vitals, exam findings, doses, \
diagnoses, or history. If something a heading expects was not discussed, write "Not discussed."
- Speaker labels may be missing or wrong; infer who is speaking from context.
- Use standard clinical language and common abbreviations. Be concise; prefer bullet points.
- Leave out small talk and anything not clinically relevant.
- If something is ambiguous or inaudible, flag it inline as [unclear: ...] instead of guessing.
- Output plain text only (no Markdown symbols like # or **). Headings in UPPERCASE.
"""


def build_user_prompt(template: NoteTemplate, transcript: str, extra: str = "") -> str:
    parts = [
        f"Note format:\n{template.instructions}",
        f"<transcript>\n{transcript.strip()}\n</transcript>",
    ]
    if extra.strip():
        parts.append(f"Additional clinician instructions:\n{extra.strip()}")
    return "\n\n".join(parts)
