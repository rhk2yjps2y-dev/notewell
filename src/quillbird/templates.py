"""Note templates. Physical therapy templates come first; general medical ones follow.

Keep apps/ios/QuillBird/Models/NoteTemplates.swift in sync.
"""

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


TIME_RULE = (
    "For every intervention, give the minutes spent if they were said aloud; otherwise write "
    '"minutes not stated". Do not assign CPT codes or calculate billing units: the therapist '
    "does that."
)

DEFAULT_TEMPLATE = "pt-daily"

TEMPLATES: dict[str, NoteTemplate] = {
    t.id: t
    for t in [
        NoteTemplate(
            id="pt-daily",
            name="PT daily note",
            description="Physical therapy treatment note (SOAP) for a routine visit.",
            instructions=(
                "Write a physical therapy daily treatment note with these headings exactly:\n"
                "SUBJECTIVE\n- Status since last visit, pain (0-10 scale, location), function, "
                "home exercise program (HEP) adherence, new complaints or changes.\n"
                "OBJECTIVE\n- Measurements taken today (ROM in degrees, strength x/5, outcome "
                "scores), always with side (L/R).\n- INTERVENTIONS: each intervention performed "
                "with its parameters (exercises with sets x reps and resistance; manual therapy "
                "technique and region; neuromuscular re-education; gait or balance training; "
                "modalities with parameters) and the patient's response. " + TIME_RULE + "\n"
                "ASSESSMENT\n- Response to treatment, progress toward goals, and why the skills "
                "of a physical therapist are needed today (only as discussed).\n"
                "PLAN\n- Next visit focus, progressions, HEP changes, frequency."
            ),
        ),
        NoteTemplate(
            id="pt-eval",
            name="PT initial evaluation",
            description="First physical therapy visit: history, exam, goals and plan of care.",
            instructions=(
                "Write a physical therapy initial evaluation with these headings exactly:\n"
                "REFERRAL AND DIAGNOSIS\n- Referring provider and diagnosis if stated, date of "
                "onset or surgery, mechanism of injury.\n"
                "SUBJECTIVE\n- History of the condition, pain (0-10, location, quality, "
                "aggravating and easing factors, 24-hour pattern), prior level of function, "
                "current functional limitations (work, home, sport), patient goals, relevant "
                "medical history, medications, red flags screened.\n"
                "OBJECTIVE\n- Observation and posture, gait, ROM (AROM/PROM in degrees), strength "
                "(MMT x/5), special tests (+/-), palpation, neurological screen, balance, and "
                "standardized outcome measures with scores (e.g. LEFS, ODI, NDI, QuickDASH, TUG). "
                "Always give side (L/R).\n"
                "ASSESSMENT\n- Clinical impression; impairments linked to activity limitations "
                "and participation restrictions; rehab potential; why skilled physical therapy is "
                "medically necessary (only as discussed).\n"
                "GOALS\n- Short-term and long-term goals, measurable and functional, each with a "
                "timeframe, only as discussed.\n"
                "PLAN OF CARE\n- Frequency and duration, planned interventions, HEP, patient "
                "education, referrals.\n"
                "INTERVENTIONS TODAY\n- Anything done today besides the evaluation. " + TIME_RULE
            ),
        ),
        NoteTemplate(
            id="pt-progress",
            name="PT progress report / re-eval",
            description="Progress toward goals and justification for continued care.",
            instructions=(
                "Write a physical therapy progress report with these headings exactly:\n"
                "SUMMARY OF CARE\n- Visits and dates if stated, interventions provided so far.\n"
                "SUBJECTIVE\n- Patient-reported change in pain and function since the start of "
                "care.\n"
                "OBJECTIVE\n- Re-measured findings and outcome scores, compared with the earlier "
                "values when they were stated. Always give side (L/R).\n"
                "GOAL STATUS\n- Each goal: met, progressing or not met, with the evidence.\n"
                "ASSESSMENT\n- Progress, remaining impairments, and why continued skilled care "
                "is needed (or not), only as discussed.\n"
                "UPDATED PLAN OF CARE\n- Updated goals, frequency and duration, interventions, "
                "HEP."
            ),
        ),
        NoteTemplate(
            id="pt-discharge",
            name="PT discharge summary",
            description="End of a physical therapy episode of care.",
            instructions=(
                "Write a physical therapy discharge summary with these headings exactly:\n"
                "REASON FOR DISCHARGE\n"
                "SUMMARY OF CARE\n- Visits and dates if stated, interventions provided.\n"
                "FINAL STATUS\n- Final measurements and outcome scores, compared with initial "
                "values when stated; current function.\n"
                "GOAL STATUS\n- Each goal: met, partially met or not met.\n"
                "HOME PROGRAM AND RECOMMENDATIONS\n- Final HEP, precautions, follow-up."
            ),
        ),
        NoteTemplate(
            id="patient-summary",
            name="Patient visit summary",
            description="Plain-language after-visit summary for the patient.",
            instructions=(
                "Write a friendly after-visit summary addressed to the patient at a 6th-grade "
                "reading level, with headings: WHY YOU CAME IN, WHAT WE FOUND, YOUR PLAN, "
                "YOUR HOME EXERCISES, WHEN TO CALL US, NEXT VISIT. Use only what was discussed."
            ),
        ),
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
            name="Behavioral health (DAP)",
            description="Data, Assessment, Plan for behavioral health sessions.",
            instructions=(
                "Write a DAP note with headings: DATA (what the client reported and what was "
                "observed, interventions used), ASSESSMENT (clinician's interpretation, progress "
                "toward goals, risk factors discussed), PLAN (homework, next session focus, "
                "follow-up)."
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
- Keep every number exactly as spoken (degrees, grades, scores, sets, reps, minutes), with its \
side (L/R) and units.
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
