"""Document scanning: OCR a photo or PDF and suggest how to file it.

`engine` runs Tesseract (the engine chosen in experiments/ocr_benchmark) on the
uploaded pages; `extract` turns the recognised text into structured suggestions
(category, type, date, doctor, lab values); `router` exposes POST /ocr/scan.
Nothing is stored: the patient reviews the result and saves it through the normal
/documents/upload flow.
"""
