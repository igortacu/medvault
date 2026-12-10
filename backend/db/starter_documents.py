"""Synthetic documents for a brand-new demo account (app/auth/demo_vault.py).

When DEMO_STARTER_DOCUMENTS=true (never in production), an account created through
"Sign up with OK" gets this vault right away, so a live demo has something to show:
one coherent, made-up story (raised blood pressure and cholesterol found at a
check-up, a cardiology work-up, treatment, plus a past bronchitis, a pollen allergy
and a flu shot), covering every tab. Dates count back from the sign-up day, so the
documents always look recent. The printed name and birth date are the new
account's; every institution address, doctor and value is invented. The wording
avoids gendered forms, since the reader can be anyone.
"""
from __future__ import annotations

import datetime
from uuid import UUID, uuid4

from db.seed_documents import (
    BOTANICA,
    CARDIO,
    FARMACIA,
    TERRAMED,
    VITALAB,
    SeedDocument,
)


def _ro(day: datetime.date) -> str:
    return day.strftime("%d.%m.%Y")


def starter_catalogue(patient: UUID, today: datetime.date) -> list[SeedDocument]:
    def ago(days: int) -> datetime.date:
        return today - datetime.timedelta(days=days)

    def doc(category, dtype, title, form, days, place, doctor, specialty, **kw):
        return SeedDocument(uuid4(), patient, category, dtype, title, form, ago(days),
                            specialty, place[0], doctor, letterhead=place, **kw)

    return [
        # --- The check-up that started it ------------------------------------------
        doc("diagnoses", "diagnosis_record", "Fișă de consultație — medic de familie", "scan",
            84, BOTANICA, "Dr. Victor Moraru", "Medicina de familie",
            data={"body": ["Motivul adresării: control profilactic anual.",
                           "TA 152/94 mmHg (măsurată de 2 ori), puls 78/min.",
                           "Fără acuze cardiace. Nefumător.",
                           "", "Concluzie: valori tensionale crescute, de investigat.",
                           "Recomandări: hemoleucogramă, profil lipidic, ECG,",
                           "consultația cardiologului."]}),
        doc("other_med_info", "referral", "Bilet de trimitere la cardiolog", "pdf",
            84, BOTANICA, "Dr. Victor Moraru", "Medicina de familie",
            data={"body": ["Se trimite la: consultația medicului cardiolog.",
                           "Motivul: TA crescută la două vizite consecutive (152/94 mmHg).",
                           "Investigații de anexat: profil lipidic, ECG."]}),
        doc("analyses", "blood_test", "Hemoleucogramă completă", "pdf",
            80, VITALAB, "Dr. Irina Cojocaru", "Medicina de laborator"),
        doc("analyses", "biochemistry_report", "Profil lipidic și glicemie", "pdf",
            80, VITALAB, "Dr. Irina Cojocaru", "Medicina de laborator",
            data={"abnormal": {"Colesterol total": 6.2, "LDL-colesterol": 4.0}}),
        # --- Cardiology work-up and treatment ---------------------------------------
        doc("analyses", "ecg_report", "Electrocardiogramă", "pdf",
            66, CARDIO, "Dr. Mihai Popa", "Cardiologie",
            data={"body": ["Ritm sinusal, FCC 74/min.", "Axa electrică a cordului normală.",
                           "Fără modificări ischemice acute.",
                           "Semne discrete de suprasolicitare a ventriculului stâng."]}),
        doc("diagnoses", "consultation_report", "Consultație cardiolog", "pdf",
            66, CARDIO, "Dr. Mihai Popa", "Cardiologie",
            data={"body": ["Acuze: cefalee occipitală ocazională, fără dureri toracice.",
                           "TA 148/92 mmHg. Colesterol total 6,2 mmol/L, LDL 4,0 mmol/L.",
                           "Diagnostic: Hipertensiune arterială gr. I. Dislipidemie.",
                           "", "Recomandări: Perindopril 5 mg dimineața, Atorvastatină 20 mg seara,",
                           "dietă hiposodată, activitate fizică, control peste 3 luni."]}),
        doc("prescriptions", "prescription", "Rețetă — tratament cardiologic", "photo",
            66, CARDIO, "Dr. Mihai Popa", "Cardiologie",
            data={"diagnosis": "Hipertensiune arterială gr. I. Dislipidemie",
                  "medications": [("Perindopril 5 mg, comprimate N30", "câte 1 comprimat dimineața, 30 de zile"),
                                  ("Atorvastatină 20 mg, comprimate N30", "câte 1 comprimat seara, 30 de zile")]}),
        doc("prescriptions", "medication_record", "Bon farmacie — Perindopril, Atorvastatină", "photo",
            65, FARMACIA, "Dr. Mihai Popa", None, template="receipt",
            data={"items": [("Perindopril 5 mg N30", 1, 72.40), ("Atorvastatină 20 mg N30", 1, 58.90)],
                  "compensation": 0.5}),
        # --- Earlier history ---------------------------------------------------------
        doc("certificates", "illness_certificate", "Certificat de concediu medical", "pdf",
            170, BOTANICA, "Dr. Victor Moraru", "Medicina de familie",
            data={"diagnosis": "Bronșită acută", "from": _ro(ago(176)), "to": _ro(ago(170))}),
        doc("other_med_info", "allergy_record", "Fișă de alergii — polen", "pdf",
            240, TERRAMED, "Dr. Ana Rotaru", "Alergologie",
            data={"body": ["Alergen: polen de ambrozie (sezonier, august–septembrie).",
                           "Reacție: rinită și conjunctivită alergică.",
                           "Severitate: ușoară. Fără alergii medicamentoase cunoscute.",
                           "", "Tratament la nevoie: Cetirizină 10 mg seara."]}),
        doc("certificates", "vaccination_certificate", "Certificat de vaccinare antigripală", "pdf",
            45, TERRAMED, "Dr. Victor Moraru", "Medicina de familie",
            data={"vaccines": [("Gripal (tetravalent)", _ro(ago(45)), "FL" + ago(45).strftime("%y%m")),
                               ("Td (difterie-tetanos)", "14.03.2024", "TD0324")]}),
    ]
