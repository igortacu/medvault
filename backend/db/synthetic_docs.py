"""Synthetic medical documents for the dev seed and the OCR demo.

Every document is laid out once on an A4 page (points, 595 x 842) as a list of
draw operations, then rendered either as a PDF with a real text layer (reportlab),
as a "scanned" PDF (an image only, so it needs OCR), or as a JPEG/PNG; `photo=True`
adds paper tint, a slight tilt and a shadow, like a phone photo of a printout.

All people, institutions' staff and values are invented. Fonts: DejaVu in the
container (fonts-dejavu-core), Arial on Windows for local runs.
"""
from __future__ import annotations

import io
import os
import random
from dataclasses import dataclass, field
from datetime import date

PAGE_W, PAGE_H = 595, 842
MARGIN = 50

_FONT_PAIRS = (
    ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
    ("C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/arialbd.ttf"),
    ("/Library/Fonts/Arial Unicode.ttf", "/Library/Fonts/Arial Unicode.ttf"),
)


def _font_paths() -> tuple[str, str]:
    for regular, bold in _FONT_PAIRS:
        if os.path.exists(regular) and os.path.exists(bold):
            return regular, bold
    raise RuntimeError("No Unicode TrueType font found for synthetic documents")


# --- layout ------------------------------------------------------------------

@dataclass
class Text:
    x: float
    y: float  # baseline from the top of the page
    value: str
    size: float = 10
    bold: bool = False
    align: str = "left"  # left | right | center
    color: tuple[int, int, int] = (20, 20, 20)


@dataclass
class Line:
    x1: float
    y1: float
    x2: float
    y2: float
    width: float = 0.8
    color: tuple[int, int, int] = (60, 60, 60)


@dataclass
class Rect:
    x: float
    y: float
    w: float
    h: float
    fill: tuple[int, int, int]


@dataclass
class Page:
    ops: list = field(default_factory=list)
    y: float = MARGIN

    def text(self, value: str, *, x: float = MARGIN, size: float = 10, bold=False,
             align="left", color=(20, 20, 20), advance: float | None = None) -> None:
        self.ops.append(Text(x, self.y + size, value, size, bold, align, color))
        self.y += advance if advance is not None else size * 1.55

    def rule(self, gap: float = 8, width: float = 0.8) -> None:
        self.y += gap / 2
        self.ops.append(Line(MARGIN, self.y, PAGE_W - MARGIN, self.y, width))
        self.y += gap / 2

    def space(self, amount: float) -> None:
        self.y += amount


# --- content -------------------------------------------------------------------

@dataclass
class Patient:
    name: str
    birth: date
    idnp: str | None = None  # synthetic; printed like on real forms


@dataclass
class DocSpec:
    """What a document says. `kind` picks the template (see TEMPLATES): a document
    type, or "receipt" for a pharmacy receipt (filed as a medication record)."""
    kind: str
    patient: Patient
    issued: date
    issuer: str
    issuer_address: str
    doctor: str
    specialty: str | None = None
    lang: str = "ro"  # ro | ru
    seed: int = 0
    # Template-specific content, e.g. lab rows or medications.
    data: dict = field(default_factory=dict)


L = {
    "ro": {
        "patient": "Pacient", "birth": "Data nașterii", "idnp": "IDNP", "date": "Data",
        "doctor": "Medic", "signature": "Semnătura / ștampila", "test": "Investigație",
        "result": "Rezultat", "unit": "Unități", "ref": "Interval de referință",
        "collected": "Data recoltării", "page": "Pagina 1 din 1", "diagnosis": "Diagnostic",
    },
    "ru": {
        "patient": "Пациент", "birth": "Дата рождения", "idnp": "IDNP", "date": "Дата",
        "doctor": "Врач", "signature": "Подпись / печать", "test": "Показатель",
        "result": "Результат", "unit": "Ед. изм.", "ref": "Референсные значения",
        "collected": "Дата забора", "page": "Страница 1 из 1", "diagnosis": "Диагноз",
    },
}


def _d(value: date) -> str:
    return value.strftime("%d.%m.%Y")


def _header(page: Page, spec: DocSpec, title: str, subtitle: str | None = None) -> None:
    page.ops.append(Rect(0, 0, PAGE_W, 6, (37, 99, 160)))
    page.space(4)
    page.text(spec.issuer, size=13, bold=True)
    page.text(spec.issuer_address, size=8.5, color=(90, 90, 90))
    page.rule(14, 1.2)
    page.space(6)
    page.text(title, x=PAGE_W / 2, size=16, bold=True, align="center", advance=22)
    if subtitle:
        page.text(subtitle, x=PAGE_W / 2, size=9.5, align="center", color=(80, 80, 80))
    page.space(10)


def _patient_block(page: Page, spec: DocSpec, date_label: str | None = None) -> None:
    t = L[spec.lang]
    p = spec.patient
    rows = [(t["patient"], p.name), (t["birth"], _d(p.birth))]
    if p.idnp:
        rows.append((t["idnp"], p.idnp))
    rows.append((date_label or t["date"], _d(spec.issued)))
    for label, value in rows:
        page.ops.append(Text(MARGIN, page.y + 10, f"{label}:", 10, True))
        page.text(value, x=MARGIN + 120, size=10)
    page.space(6)


def _footer(page: Page, spec: DocSpec) -> None:
    t = L[spec.lang]
    page.y = max(page.y + 30, PAGE_H - 150)
    page.text(f"{t['doctor']}: {spec.doctor}", size=10.5, bold=True)
    if spec.specialty:
        page.text(spec.specialty, size=9, color=(90, 90, 90))
    page.space(16)
    page.ops.append(Line(PAGE_W - 230, page.y, PAGE_W - MARGIN, page.y, 0.6))
    page.space(4)
    page.text(t["signature"], x=PAGE_W - 230, size=8, color=(110, 110, 110))
    # A round "stamp" made of text, slightly faded, like a real one.
    page.ops.append(Text(PAGE_W - 140, PAGE_H - 175, "L.Ș." if spec.lang == "ro" else "М.П.",
                         14, True, "center", (70, 110, 170)))
    page.ops.append(Text(PAGE_W - MARGIN, PAGE_H - 30, t["page"], 7.5, False, "right", (130, 130, 130)))


def _lab_table(page: Page, spec: DocSpec, rows: list[tuple]) -> None:
    """rows: (name, value, unit, low, high). Out-of-range values get H/L."""
    t = L[spec.lang]
    cols = (MARGIN, MARGIN + 205, MARGIN + 290, MARGIN + 370)
    page.ops.append(Rect(MARGIN - 4, page.y - 2, PAGE_W - 2 * MARGIN + 8, 18, (228, 236, 246)))
    for x, label in zip(cols, (t["test"], t["result"], t["unit"], t["ref"])):
        page.ops.append(Text(x, page.y + 11, label, 9, True))
    page.space(22)
    for name, value, unit, low, high in rows:
        flag = ""
        if low is not None and high is not None:
            v = float(str(value).replace(",", "."))
            flag = " H" if v > high else " L" if v < low else ""
        page.ops.append(Text(cols[0], page.y + 10, name, 10))
        page.ops.append(Text(cols[1], page.y + 10, f"{value}{flag}", 10, bool(flag)))
        page.ops.append(Text(cols[2], page.y + 10, unit, 10))
        if low is not None:
            page.ops.append(Text(cols[3], page.y + 10, f"{low} - {high}", 10))
        page.space(17)
        page.ops.append(Line(MARGIN, page.y - 3, PAGE_W - MARGIN, page.y - 3, 0.3, (190, 190, 190)))
    page.space(8)


def _paragraphs(page: Page, lines: list[str], size: float = 10.5) -> None:
    for line in lines:
        if not line:
            page.space(6)
            continue
        page.text(line, size=size)


# Lab panels: name -> (unit, low, high, typical) for RO and RU.
CBC = {
    "ro": [("Hemoglobină", "g/L", 120, 160, 138), ("Eritrocite", "T/L", 3.9, 5.2, 4.6),
           ("Hematocrit", "%", 36, 46, 41), ("Leucocite", "G/L", 4.0, 9.0, 6.4),
           ("Trombocite", "G/L", 150, 400, 250), ("VSH", "mm/h", 2, 20, 9),
           ("Glucoză", "mmol/L", 3.9, 6.1, 5.2)],
    "ru": [("Гемоглобин", "g/L", 120, 160, 138), ("Эритроциты", "T/L", 3.9, 5.2, 4.6),
           ("Гематокрит", "%", 36, 46, 41), ("Лейкоциты", "G/L", 4.0, 9.0, 6.4),
           ("Тромбоциты", "G/L", 150, 400, 250), ("СОЭ", "mm/h", 2, 20, 9),
           ("Глюкоза", "mmol/L", 3.9, 6.1, 5.2)],
}
BIOCHEM = [("Colesterol total", "mmol/L", 3.0, 5.2, 4.8), ("LDL-colesterol", "mmol/L", 1.5, 3.4, 3.0),
           ("HDL-colesterol", "mmol/L", 1.0, 2.2, 1.4), ("Trigliceride", "mmol/L", 0.4, 1.7, 1.3),
           ("Creatinină", "µmol/L", 53, 97, 80), ("ALT", "U/L", 5, 40, 24), ("AST", "U/L", 5, 40, 22)]
URINE = [("Densitate", "g/mL", 1.010, 1.025, 1.018), ("pH", "unit", 5.0, 7.0, 6.0),
         ("Proteine", "g/L", 0.0, 0.14, 0.05), ("Leucocite", "/câmp", 0, 5, 2)]


def _panel(spec: DocSpec, panel: list[tuple], abnormal: dict[str, float]) -> list[tuple]:
    rng = random.Random(spec.seed)
    rows = []
    for name, unit, low, high, typical in panel:
        if name in abnormal:
            value = abnormal[name]
        else:
            spread = (high - low) * 0.12
            value = min(max(typical + rng.uniform(-spread, spread), low), high)
        decimals = 0 if typical >= 20 else 2 if high < 2 else 1
        rows.append((name, f"{value:.{decimals}f}", unit, low, high))
    return rows


def _lab(spec: DocSpec, page: Page) -> None:
    kind = spec.kind
    t = L[spec.lang]
    titles = {
        ("blood_test", "ro"): ("HEMOLEUCOGRAMĂ COMPLETĂ", "Analiza generală a sângelui"),
        ("blood_test", "ru"): ("ОБЩИЙ АНАЛИЗ КРОВИ", "Гематология"),
        ("biochemistry_report", "ro"): ("ANALIZE BIOCHIMICE", "Profil lipidic și funcția renală/hepatică"),
        ("urinalysis", "ro"): ("SUMARUL URINEI", "Analiza generală a urinei"),
    }
    title, subtitle = titles[(kind, spec.lang if kind == "blood_test" else "ro")]
    _header(page, spec, title, subtitle)
    _patient_block(page, spec, t["collected"])
    panel = {"blood_test": CBC[spec.lang], "biochemistry_report": BIOCHEM, "urinalysis": URINE}[kind]
    _lab_table(page, spec, _panel(spec, panel, spec.data.get("abnormal", {})))
    if spec.data.get("comment"):
        _paragraphs(page, [spec.data["comment"]], 9.5)


def _prescription(spec: DocSpec, page: Page) -> None:
    ro = spec.lang == "ro"
    _header(page, spec, "REȚETĂ MEDICALĂ" if ro else "РЕЦЕПТ",
            "Formular nr. 1 · medicamente compensate" if ro else "Форма № 1")
    _patient_block(page, spec)
    if spec.data.get("diagnosis"):
        page.text(f"{L[spec.lang]['diagnosis']}: {spec.data['diagnosis']}", size=10.5)
    page.space(8)
    page.text("Rp.", size=13, bold=True)
    for index, (drug, how) in enumerate(spec.data["medications"], start=1):
        page.text(f"{index}. {drug}", x=MARGIN + 15, size=11, bold=True, advance=15)
        page.text(how, x=MARGIN + 32, size=10, color=(60, 60, 60))
        page.space(2)
    page.space(6)
    page.text(("Valabilă 30 de zile." if ro else "Рецепт действителен 30 дней."), size=9, color=(90, 90, 90))


def _receipt(spec: DocSpec, page: Page) -> None:
    """A pharmacy receipt for the medicines of a prescription (narrow, till-roll style)."""
    page.ops.append(Rect(0, 0, PAGE_W, 6, (37, 99, 160)))
    page.space(10)
    page.text(spec.issuer, x=PAGE_W / 2, size=13, bold=True, align="center")
    page.text(spec.issuer_address, x=PAGE_W / 2, size=8.5, align="center", color=(90, 90, 90))
    page.text("BON FISCAL · FARMACIE", x=PAGE_W / 2, size=11, bold=True, align="center")
    page.rule(10)
    page.text(f"Data: {_d(spec.issued)}   Ora: 14:{spec.seed % 50 + 10:02d}", size=10)
    page.text(f"Rețeta eliberată de: {spec.doctor}", size=10)
    page.text(f"Pacient: {spec.patient.name}", size=10)
    page.rule(10)
    total = 0.0
    for name, qty, price in spec.data["items"]:
        page.ops.append(Text(MARGIN, page.y + 10, f"{name}", 10))
        page.ops.append(Text(PAGE_W - MARGIN, page.y + 10, f"{qty} x {price:.2f} = {qty * price:.2f} MDL", 10, False, "right"))
        page.space(16)
        total += qty * price
    comp = round(total * spec.data.get("compensation", 0.5), 2)
    page.rule(10)
    for label, value, bold in (("Total", total, False), ("Compensat CNAM", -comp, False), ("De achitat", total - comp, True)):
        page.ops.append(Text(MARGIN, page.y + 11, label, 11, bold))
        page.ops.append(Text(PAGE_W - MARGIN, page.y + 11, f"{value:.2f} MDL", 11, bold, "right"))
        page.space(18)
    page.rule(10)
    page.text("Vă dorim sănătate!", x=PAGE_W / 2, size=10, align="center")


def _certificate(spec: DocSpec, page: Page) -> None:
    ro = spec.lang == "ro"
    kind = spec.kind
    if kind == "vaccination_certificate":
        _header(page, spec, "CERTIFICAT DE VACCINARE", "Imunizări efectuate")
        _patient_block(page, spec)
        _paragraphs(page, [f"{v} — {d}, lot {lot}" for v, d, lot in spec.data["vaccines"]])
    elif kind == "illness_certificate":
        _header(page, spec, "CERTIFICAT DE CONCEDIU MEDICAL", "Incapacitate temporară de muncă")
        _patient_block(page, spec)
        _paragraphs(page, [
            f"{L['ro']['diagnosis']}: {spec.data['diagnosis']}",
            f"Perioada: {spec.data['from']} – {spec.data['to']}",
            "Regim: ambulatoriu.",
        ])
    elif kind == "health_certificate":
        _header(page, spec, "CERTIFICAT DE SĂNĂTATE", spec.data.get("purpose", "Pentru uz personal"))
        _patient_block(page, spec)
        _paragraphs(page, spec.data["body"])
    else:  # medical_examination_certificate
        if ro:
            _header(page, spec, "CERTIFICAT MEDICAL", spec.data.get("purpose", "Pentru prezentare la locul de muncă"))
        else:
            _header(page, spec, "МЕДИЦИНСКАЯ СПРАВКА", spec.data.get("purpose", "для предъявления по месту требования"))
        _patient_block(page, spec)
        _paragraphs(page, spec.data["body"])


def _narrative(spec: DocSpec, page: Page) -> None:
    titles = {
        "diagnosis_record": "FIȘĂ DE DIAGNOSTIC",
        "consultation_report": "RAPORT DE CONSULTAȚIE",
        "discharge_summary": "EXTRAS DIN FIȘA MEDICALĂ A BOLNAVULUI DE STAȚIONAR",
        "referral": "BILET DE TRIMITERE",
        "ecg_report": "ELECTROCARDIOGRAMĂ — CONCLUZIE",
        "ultrasound_report": "ECOGRAFIE — RAPORT",
        "allergy_record": "FIȘĂ DE ALERGII",
        "immunization_record": "FIȘĂ DE IMUNIZĂRI",
        "medication_record": "FIȘĂ DE TRATAMENT MEDICAMENTOS",
    }
    _header(page, spec, titles[spec.kind], spec.specialty)
    _patient_block(page, spec)
    _paragraphs(page, spec.data["body"])


TEMPLATES = {
    "blood_test": _lab, "biochemistry_report": _lab, "urinalysis": _lab,
    "prescription": _prescription, "receipt": _receipt, "medication_record": _narrative,
    "vaccination_certificate": _certificate, "illness_certificate": _certificate,
    "medical_examination_certificate": _certificate, "health_certificate": _certificate,
    "diagnosis_record": _narrative, "consultation_report": _narrative,
    "discharge_summary": _narrative, "referral": _narrative,
    "ecg_report": _narrative, "ultrasound_report": _narrative, "allergy_record": _narrative,
    "immunization_record": _narrative,
}


def layout(spec: DocSpec) -> Page:
    page = Page()
    TEMPLATES[spec.kind](spec, page)
    if spec.kind != "receipt":
        _footer(page, spec)
    return page


# --- rendering ------------------------------------------------------------------

def to_pdf(spec: DocSpec) -> bytes:
    """A born-digital PDF: real text layer, as an institution's system would print."""
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.pdfgen import canvas

    regular, bold = _font_paths()
    if "SynthSans" not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont("SynthSans", regular))
        pdfmetrics.registerFont(TTFont("SynthSans-Bold", bold))
    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=(PAGE_W, PAGE_H), invariant=1)
    pdf.setTitle(spec.kind)
    for op in layout(spec).ops:
        if isinstance(op, Rect):
            pdf.setFillColorRGB(*(c / 255 for c in op.fill))
            pdf.rect(op.x, PAGE_H - op.y - op.h, op.w, op.h, stroke=0, fill=1)
        elif isinstance(op, Line):
            pdf.setStrokeColorRGB(*(c / 255 for c in op.color))
            pdf.setLineWidth(op.width)
            pdf.line(op.x1, PAGE_H - op.y1, op.x2, PAGE_H - op.y2)
        else:
            pdf.setFillColorRGB(*(c / 255 for c in op.color))
            pdf.setFont("SynthSans-Bold" if op.bold else "SynthSans", op.size)
            draw = {"left": pdf.drawString, "right": pdf.drawRightString,
                    "center": pdf.drawCentredString}[op.align]
            draw(op.x, PAGE_H - op.y, op.value)
    pdf.showPage()
    pdf.save()
    return buffer.getvalue()


def to_image(spec: DocSpec, *, dpi: int = 150, photo: bool = False):
    """A PIL image of the page; `photo` makes it look like a phone picture."""
    from PIL import Image, ImageDraw, ImageFilter, ImageFont

    scale = dpi / 72
    regular, bold = _font_paths()
    fonts: dict = {}

    def font(size: float, is_bold: bool):
        key = (round(size * scale), is_bold)
        if key not in fonts:
            fonts[key] = ImageFont.truetype(bold if is_bold else regular, key[0])
        return fonts[key]

    page = Image.new("RGB", (int(PAGE_W * scale), int(PAGE_H * scale)), "white")
    draw = ImageDraw.Draw(page)
    for op in layout(spec).ops:
        if isinstance(op, Rect):
            draw.rectangle([op.x * scale, op.y * scale, (op.x + op.w) * scale, (op.y + op.h) * scale], fill=op.fill)
        elif isinstance(op, Line):
            draw.line([op.x1 * scale, op.y1 * scale, op.x2 * scale, op.y2 * scale],
                      fill=op.color, width=max(1, round(op.width * scale)))
        else:
            f = font(op.size, op.bold)
            anchor = {"left": "ls", "right": "rs", "center": "ms"}[op.align]
            draw.text((op.x * scale, op.y * scale), op.value, font=f, fill=op.color, anchor=anchor)

    if not photo:
        return page

    rng = random.Random(spec.seed)
    # Warm paper tint and uneven lighting.
    tint = Image.new("RGB", page.size, (246, 240, 226))
    page = Image.blend(page, tint, 0.18)
    shade = Image.linear_gradient("L").resize(page.size).rotate(rng.choice((90, -90)))
    page = Image.composite(page, Image.new("RGB", page.size, (205, 198, 185)), shade.point(lambda v: 160 + v // 3))
    # Lay the sheet on a desk, tilted a little, with a soft shadow.
    angle = rng.uniform(-2.2, 2.2)
    sheet = page.rotate(angle, expand=True, fillcolor=(0, 0, 0, 0), resample=Image.BICUBIC)
    mask = Image.new("L", page.size, 255).rotate(angle, expand=True, fillcolor=0)
    pad = 70
    desk = Image.new("RGB", (sheet.width + 2 * pad, sheet.height + 2 * pad), (96, 78, 62))
    shadow = Image.new("L", desk.size, 0)
    shadow.paste(mask, (pad + 14, pad + 18))
    desk.paste((40, 30, 24), mask=shadow.filter(ImageFilter.GaussianBlur(18)))
    desk.paste(sheet, (pad, pad), mask)
    return desk.filter(ImageFilter.GaussianBlur(0.6))


def to_jpeg(spec: DocSpec, *, photo: bool = True, dpi: int = 150) -> bytes:
    buffer = io.BytesIO()
    to_image(spec, dpi=dpi, photo=photo).save(buffer, format="JPEG", quality=85)
    return buffer.getvalue()


def to_png(spec: DocSpec, *, dpi: int = 150) -> bytes:
    buffer = io.BytesIO()
    to_image(spec, dpi=dpi).save(buffer, format="PNG", optimize=True)
    return buffer.getvalue()


def to_scanned_pdf(spec: DocSpec, *, dpi: int = 150) -> bytes:
    """An image-only PDF (no text layer), like a document fed through a scanner."""
    buffer = io.BytesIO()
    to_image(spec, dpi=dpi).convert("L").save(buffer, format="PDF", resolution=dpi)
    return buffer.getvalue()
