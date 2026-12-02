"""Turn OCR text into filing suggestions and structured values.

Rule-based on purpose: every suggestion can be traced to the words that triggered
it, and the patient confirms it before anything is saved. Keywords cover the three
UI languages (Romanian, Russian, English), with and without diacritics, because
Tesseract sometimes drops them.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import asdict, dataclass, field
from datetime import date


def _fold(text: str) -> str:
    """Lower-case and strip diacritics: 'Rețetă' -> 'reteta'."""
    decomposed = unicodedata.normalize("NFKD", text.lower())
    return "".join(c for c in decomposed if not unicodedata.combining(c))


# (category, document_type, keywords). Order matters: the more specific types come
# before the generic ones they overlap with. Keywords are matched on folded text.
TYPE_RULES: list[tuple[str, str, tuple[str, ...]]] = [
    ("prescriptions", "prescription", (
        "reteta", "prescriptie", "prescription", "rp.", "рецепт", "назначени",
        "compensat", "farmacie", "pharmacy",
    )),
    ("analyses", "urinalysis", (
        "sumarul urinei", "analiza urinei", "urinalysis", "urine", "анализ мочи", "моча",
    )),
    ("analyses", "biochemistry_report", (
        "biochimi", "biochemistry", "биохими", "colesterol", "cholesterol", "холестерин",
        "creatinin", "креатинин", "bilirubin", "билирубин",
    )),
    ("analyses", "blood_test", (
        "hemoleucograma", "hemogram", "analiza sangelui", "blood test", "complete blood count",
        "общий анализ крови", "анализ крови", "hemoglobin", "гемоглобин", "leucocite",
        "лейкоцит", "eritrocite", "эритроцит", "trombocite", "platelets", "glucoza", "glucose",
    )),
    ("analyses", "ecg_report", ("electrocardiogram", "ecg", "экг", "электрокардиограм")),
    ("analyses", "ultrasound_report", ("ecografi", "ultrasound", "узи", "ультразвук")),
    ("analyses", "xray_report", ("radiografi", "x-ray", "рентген")),
    ("certificates", "vaccination_certificate", (
        "certificat de vaccinare", "vaccination certificate", "прививк", "вакцинац",
    )),
    ("certificates", "illness_certificate", (
        "certificat de concediu medical", "concediu medical", "sick leave", "больничный",
        "incapacitate temporara",
    )),
    ("certificates", "medical_examination_certificate", (
        "certificat medical", "medical certificate", "справка", "apt pentru", "fit for",
    )),
    ("other_med_info", "discharge_summary", (
        "extras din fisa", "externare", "discharge", "выписка", "выписной",
    )),
    ("other_med_info", "referral", ("trimitere", "referral", "направление")),
    ("diagnoses", "consultation_report", ("consultati", "consultation", "консультац")),
    ("diagnoses", "diagnosis_record", ("diagnostic", "diagnosis", "диагноз")),
]

SPECIALTIES: list[tuple[str, tuple[str, ...]]] = [
    ("Cardiology", ("cardiolog", "кардиолог")),
    ("Hematology", ("hematolog", "гематолог")),
    ("Endocrinology", ("endocrinolog", "эндокринолог")),
    ("Neurology", ("neurolog", "невролог")),
    ("Pediatrics", ("pediatr", "педиатр")),
    ("Family Medicine", ("medic de familie", "medicina de familie", "family medicine", "семейный врач")),
    ("Laboratory Medicine", ("laborator", "laboratory", "лаборатор")),
    ("General Medicine", ("medicina generala", "general medicine", "терапевт")),
]

ISSUER_MARKERS = (
    "imsp", "spitalul", "spital", "clinica", "clinic", "hospital", "centrul", "centre",
    "center", "laborator", "laboratory", "medpark", "synevo", "invitro", "sanmed",
    "больница", "клиника", "лаборатория", "поликлиника", "amt", "cs ",
)
# Capitalised words; a leading "l" is Tesseract's usual misread of "I" ("lrina").
_NAME = r"[A-ZĂÂÎȘȚА-ЯЁl][\w.ăâîșțа-яё\-]+(?:[ \t]+[A-ZĂÂÎȘȚА-ЯЁl][\w.ăâîșțа-яё\-]+){0,2}"
# "Medic: Dr. Ion Rusu", "Врач: Иванов С.", or a bare "Dr. Ion Rusu". A label needs its
# colon, so "MEDICALĂ" or "medicul de familie" in running text never match; only the
# label is case-insensitive, the name must be capitalised.
DOCTOR_LABEL = re.compile(
    r"(?i:\b(?:medic(?:ul)?(?: curant)?|doctor|physician|врач|лечащий врач))[ \t]*:[ \t]*"
    rf"((?:(?:Dr|Др)\.?[ \t]*)?{_NAME})"
)
DOCTOR_TITLE = re.compile(rf"\b((?:Dr|Др)\.[ \t]*{_NAME})")
DATE_PATTERNS = [
    (re.compile(r"\b(\d{1,2})[./-](\d{1,2})[./-](\d{4})\b"), ("d", "m", "y")),
    (re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b"), ("y", "m", "d")),
]
BIRTH_MARKERS = ("nastere", "nascut", "birth", "dob", "рожден")
DATE_MARKERS = ("data", "date", "дата", "eliberat", "issued", "recoltat", "collected")

NUMBER = r"[<>]?\d+(?:[.,]\d+)?"
# "Hemoglobină 109 L g/L 120 - 160", "Glucoză 6.9H mmol/L 3.9-6.1", "VSH 9 mm/h 2-20":
# name, value, an optional H/L flag printed by the lab, unit, reference range.
LAB_LINE = re.compile(
    rf"^\s*(?P<name>[^\d:|]{{2,40}}?)\s*[:|]?\s+(?P<value>{NUMBER})"
    rf"\s*(?P<flag>[HL↑↓])?(?=\s|$)"
    rf"(?:\s+(?P<unit>(?!{NUMBER}\s*[-–—])\S+))?"
    rf"(?:\s*[\[(]?\s*(?P<low>{NUMBER})\s*[-–—]\s*(?P<high>{NUMBER})\s*[\])]?)?"
)
DOSE = re.compile(r"(?i)\b\d+(?:[.,]\d+)?\s?(?:mg|mcg|µg|g|ml|ui|iu|мг|мл|ед)\b(?!/)")


@dataclass
class LabValue:
    name: str
    value: str
    unit: str | None = None
    reference: str | None = None
    flag: str | None = None  # "high" | "low" | None


@dataclass
class Suggestion:
    category: str | None = None
    document_type: str | None = None
    document_date: date | None = None
    specialty: str | None = None
    issuer: str | None = None
    doctor: str | None = None
    matched_keywords: list[str] = field(default_factory=list)


@dataclass
class Extraction:
    suggestion: Suggestion
    lab_values: list[LabValue]
    medications: list[str]

    def as_dict(self) -> dict:
        return asdict(self)


def classify(folded: str, head: str = "") -> tuple[str | None, str | None, list[str]]:
    """Pick the type with the most keyword hits. A hit in the heading (`head`, the
    first lines) outweighs several in the body: that is where a document names
    itself, so a certificate quoting a blood test is still a certificate."""
    best: tuple[int, int, str, str, list[str]] | None = None
    for order, (category, dtype, keywords) in enumerate(TYPE_RULES):
        hits = [k for k in map(_fold, keywords) if k in folded]
        if not hits:
            continue
        score = (len(hits) + 5 * sum(k in head for k in hits), -order)
        if best is None or score > (best[0], best[1]):
            best = (score[0], score[1], category, dtype, hits)
    if best is None:
        return None, None, []
    return best[2], best[3], best[4]


def find_date(lines: list[str]) -> date | None:
    candidates: list[tuple[int, date]] = []
    for line in lines:
        folded = _fold(line)
        if any(m in folded for m in BIRTH_MARKERS):
            continue
        for pattern, order in DATE_PATTERNS:
            for match in pattern.finditer(line):
                parts = dict(zip(order, (int(g) for g in match.groups())))
                try:
                    found = date(parts["y"], parts["m"], parts["d"])
                except ValueError:
                    continue
                if not (1990 <= found.year <= date.today().year + 1):
                    continue
                priority = 0 if any(m in folded for m in DATE_MARKERS) else 1
                candidates.append((priority, found))
    if not candidates:
        return None
    candidates.sort(key=lambda c: c[0])
    return candidates[0][1]


def find_doctor(text: str) -> str | None:
    match = DOCTOR_LABEL.search(text) or DOCTOR_TITLE.search(text)
    if not match:
        return None
    name = re.sub(r"\s+", " ", match.group(1)).strip(" .:-")
    name = re.sub(r"\bl(?=[^aeiouăâîl\W])", "I", name)  # "lrina" -> "Irina"
    if len(name) < 4:
        return None
    return name if name.lower().startswith(("dr", "др")) else f"Dr. {name}"


def find_issuer(lines: list[str]) -> str | None:
    for line in lines[:12]:
        folded = _fold(line)
        if any(marker in folded for marker in ISSUER_MARKERS) and len(line.strip()) <= 80:
            return line.strip(" .:-|")
    return None


def find_specialty(folded: str) -> str | None:
    for name, keywords in SPECIALTIES:
        if any(_fold(k) in folded for k in keywords):
            return name
    return None


def _to_float(value: str) -> float | None:
    try:
        return float(value.strip("<>").replace(",", "."))
    except ValueError:
        return None


def find_lab_values(lines: list[str]) -> list[LabValue]:
    values: list[LabValue] = []
    for line in lines:
        match = LAB_LINE.match(line)
        if not match:
            continue
        name = match.group("name").strip(" .:-|")
        folded = _fold(name)
        # Dates, ids, phone numbers and addresses also look like "words + number".
        if (
            len(name) < 2
            or not re.search(r"[A-Za-zА-Яа-яĂÂÎȘȚăâîșț]{2}", name)
            or any(m in folded for m in DATE_MARKERS + BIRTH_MARKERS)
            or any(m in folded for m in ("idnp", "tel", "str.", "nr.", "pagina", "page", "varsta", "age", "возраст"))
            or DOSE.search(line)
        ):
            continue
        value = match.group("value")
        unit = match.group("unit")
        if unit:
            # Tesseract reads the caret of "10^9/L" as "*" now and then.
            unit = re.sub(r"^10\*(\d+)", r"10^\1", unit).rstrip(".,;")
            if not re.search(r"[A-Za-zА-Яа-яµμ%]|^10\^", unit):
                unit = None
        low, high = match.group("low"), match.group("high")
        flag = {"H": "high", "↑": "high", "L": "low", "↓": "low"}.get(match.group("flag") or "")
        reference = None
        if low and high:
            reference = f"{low} – {high}"
            v, lo, hi = _to_float(value), _to_float(low), _to_float(high)
            if flag is None and None not in (v, lo, hi):
                flag = "low" if v < lo else "high" if v > hi else None
        # A bare "name number" line without unit or range is too weak a signal.
        if not unit and not reference:
            continue
        values.append(LabValue(name=name, value=value, unit=unit, reference=reference, flag=flag))
    return values[:40]


def find_medications(lines: list[str]) -> list[str]:
    meds = []
    for line in lines:
        if DOSE.search(line) and re.search(r"[A-Za-zА-Яа-я]{4}", line):
            cleaned = re.sub(r"^\s*(?:\d+[.)]|[-•*.,]|Rp\.?)\s*", "", line).strip()
            if 3 < len(cleaned) <= 120:
                meds.append(cleaned)
    return meds[:15]


def extract(text: str) -> Extraction:
    lines = [line for line in text.splitlines() if line.strip()]
    folded = _fold(text)
    # The heading: institution, address, title, subtitle.
    category, dtype, hits = classify(folded, _fold("\n".join(lines[:5])))
    suggestion = Suggestion(
        category=category,
        document_type=dtype,
        document_date=find_date(lines),
        specialty=find_specialty(folded),
        issuer=find_issuer(lines),
        doctor=find_doctor(text),
        matched_keywords=hits,
    )
    lab_values = find_lab_values(lines) if category in (None, "analyses") else []
    medications = find_medications(lines) if category in (None, "prescriptions") else []
    return Extraction(suggestion=suggestion, lab_values=lab_values, medications=medications)
