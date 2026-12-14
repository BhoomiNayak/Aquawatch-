"""
build_pptx.py  —  Generate AquaWatch.pptx from the PPT summary markdown.
Usage:  python scripts/build_pptx.py
Output: docs/AquaWatch_Presentation.pptx
"""
from pptx import Presentation
from pptx.util import Inches, Pt, Emu
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN
import os

BASE = os.path.dirname(os.path.dirname(__file__))
OUT  = os.path.join(BASE, "docs", "AquaWatch_Presentation.pptx")

# ── colour palette ──────────────────────────────────────────────
BG_DARK   = RGBColor(0x0D, 0x1B, 0x2A)   # deep navy
ACCENT    = RGBColor(0x00, 0xB4, 0xD8)   # cyan
WHITE     = RGBColor(0xFF, 0xFF, 0xFF)
LIGHT     = RGBColor(0xCA, 0xE9, 0xFF)   # pale blue
GREEN     = RGBColor(0x2D, 0xC6, 0x53)
YELLOW    = RGBColor(0xFF, 0xC3, 0x00)
RED       = RGBColor(0xFF, 0x4B, 0x4B)
GREY_TEXT = RGBColor(0xAA, 0xBB, 0xCC)

SLIDE_W = Inches(13.33)
SLIDE_H = Inches(7.5)

prs = Presentation()
prs.slide_width  = SLIDE_W
prs.slide_height = SLIDE_H

BLANK = prs.slide_layouts[6]  # completely blank


def bg(slide, color=BG_DARK):
    fill = slide.background.fill
    fill.solid()
    fill.fore_color.rgb = color


def box(slide, left, top, width, height,
        text="", bold=False, size=18, color=WHITE, align=PP_ALIGN.LEFT,
        bg_color=None, wrap=True):
    txBox = slide.shapes.add_textbox(
        Inches(left), Inches(top), Inches(width), Inches(height))
    if bg_color:
        txBox.fill.solid()
        txBox.fill.fore_color.rgb = bg_color
    tf = txBox.text_frame
    tf.word_wrap = wrap
    p = tf.paragraphs[0]
    p.alignment = align
    run = p.add_run()
    run.text = text
    run.font.bold  = bold
    run.font.size  = Pt(size)
    run.font.color.rgb = color
    return txBox


def accent_bar(slide, top=0.92, height=0.06):
    bar = slide.shapes.add_shape(
        1,  # MSO_SHAPE_TYPE.RECTANGLE
        Inches(0), Inches(top), SLIDE_W, Inches(height))
    bar.fill.solid(); bar.fill.fore_color.rgb = ACCENT
    bar.line.fill.background()


def title_area(slide, title, subtitle=""):
    accent_bar(slide, top=0, height=0.08)
    box(slide, 0.2, 0.12, 12.93, 0.6,
        text=title, bold=True, size=28, color=ACCENT)
    if subtitle:
        box(slide, 0.2, 0.72, 12.93, 0.4,
            text=subtitle, size=16, color=LIGHT)
    accent_bar(slide, top=1.1, height=0.03)


def bullet_slide(slide, title, bullets, subtitle="", col2=None):
    title_area(slide, title, subtitle)
    items = bullets
    left_items = items[:len(items)//2 + 1] if col2 else items
    right_items = items[len(items)//2 + 1:] if col2 else []

    top = 1.35
    for b in left_items:
        indent = b.startswith("  ")
        t = b.strip().lstrip("•-– ")
        box(slide, 0.5 if not indent else 0.9, top,
            5.9 if col2 else 12.4, 0.38,
            text=("• " if not indent else "  – ") + t,
            size=15 if not indent else 13,
            color=WHITE if not indent else LIGHT)
        top += 0.38 if not indent else 0.34
        if top > 7.0: break

    if col2:
        top2 = 1.35
        for b in right_items:
            indent = b.startswith("  ")
            t = b.strip().lstrip("•-– ")
            box(slide, 7.0 if not indent else 7.4, top2,
                5.9, 0.38,
                text=("• " if not indent else "  – ") + t,
                size=15 if not indent else 13,
                color=WHITE if not indent else LIGHT)
            top2 += 0.38 if not indent else 0.34


def table_slide(slide, title, headers, rows, subtitle=""):
    title_area(slide, title, subtitle)
    from pptx.util import Inches, Pt
    n_cols = len(headers)
    col_w  = 12.4 / n_cols
    cell_h = Inches(0.42)

    top = Inches(1.4)
    # header row
    for ci, h in enumerate(headers):
        box(slide, 0.45 + ci*col_w, 1.4, col_w, 0.42,
            text=h, bold=True, size=14, color=BG_DARK,
            align=PP_ALIGN.CENTER, bg_color=ACCENT)
    row_top = 1.4 + 0.42
    for ri, row in enumerate(rows):
        rc = RGBColor(0x16, 0x2A, 0x3E) if ri % 2 == 0 else RGBColor(0x0D, 0x1B, 0x2A)
        for ci, cell in enumerate(row):
            box(slide, 0.45 + ci*col_w, row_top, col_w, 0.40,
                text=str(cell), size=13, color=WHITE,
                align=PP_ALIGN.CENTER, bg_color=rc)
        row_top += 0.40


# ════════════════════════════════════════════════════════════════
# SLIDE 1 — TITLE
# ════════════════════════════════════════════════════════════════
s = prs.slides.add_slide(BLANK); bg(s)
accent_bar(s, top=0, height=0.12)
accent_bar(s, top=7.38, height=0.12)
box(s, 0.5, 1.8, 12.3, 1.2,
    text="AquaWatch", bold=True, size=60, color=ACCENT, align=PP_ALIGN.CENTER)
box(s, 0.5, 2.9, 12.3, 0.6,
    text="AI-Powered Urban Water Body Health Monitoring",
    size=22, color=WHITE, align=PP_ALIGN.CENTER)
box(s, 0.5, 3.65, 12.3, 0.5,
    text="Computer Vision  ·  Machine Learning  ·  Sentinel-2 Satellite Corroboration",
    size=16, color=LIGHT, align=PP_ALIGN.CENTER)
box(s, 0.5, 4.3, 12.3, 0.5,
    text="Cross-Modal Citizen-Science Water-Quality Triage",
    size=14, color=GREY_TEXT, align=PP_ALIGN.CENTER)
box(s, 0.5, 5.3, 12.3, 0.5,
    text="Pallavi K R  ·  Bhoomi Prashanth Nayak  ·  Hrithika Vishwanath Shetty  ·  Sonika G K  ·  Varsha H L",
    size=13, color=GREY_TEXT, align=PP_ALIGN.CENTER)
box(s, 0.5, 5.7, 12.3, 0.4,
    text="Dept. of Computer Science and Engineering, Sir M Visvesvaraya Institute of Technology, Bengaluru",
    size=12, color=GREY_TEXT, align=PP_ALIGN.CENTER)

# ════════════════════════════════════════════════════════════════
# SLIDE 2 — PROBLEM STATEMENT
# ════════════════════════════════════════════════════════════════
s = prs.slides.add_slide(BLANK); bg(s)
bullet_slide(s, "Problem Statement",
    ["Urban water bodies face pollution from industrial discharge, sewage, algal blooms & solid waste",
     "Monitoring is expensive, infrequent, and inaccessible to communities",
     "No scalable, low-cost, real-time triage tool exists for citizen scientists",
     "Target context: Bengaluru, Karnataka",
     "  Bellandur Lake, Hussain Sagar, Ulsoor — rapidly degrading urban lakes",
     "Citizens report pollution visually but have no structured platform to submit & track",
     "Municipal authorities lack real-time aggregated crowd-sourced evidence"])

# ════════════════════════════════════════════════════════════════
# SLIDE 3 — SOLUTION OVERVIEW
# ════════════════════════════════════════════════════════════════
s = prs.slides.add_slide(BLANK); bg(s)
title_area(s, "Solution: AquaWatch Two-Layer Pipeline",
           "Two independent signals — not fused")
# Ground layer box
def colored_box(slide, l, t, w, h, header, body, hcolor=ACCENT):
    b = slide.shapes.add_shape(1, Inches(l), Inches(t), Inches(w), Inches(h))
    b.fill.solid(); b.fill.fore_color.rgb = RGBColor(0x16, 0x2A, 0x3E)
    b.line.color.rgb = hcolor
    box(slide, l+0.1, t+0.1, w-0.2, 0.4, text=header, bold=True, size=16, color=hcolor)
    box(slide, l+0.1, t+0.55, w-0.2, h-0.65, text=body, size=13, color=WHITE)
colored_box(s, 0.5, 1.4, 5.8, 3.0,
    "Ground Layer (Computer Vision + ML)",
    "Citizen photo → 7-factor OpenCV pipeline\n+ EfficientNet-B0 (primary classifier)\n+ YOLOv8n-seg (secondary)\n→ 0–100 risk score: Low / Moderate / High", hcolor=ACCENT)
colored_box(s, 6.8, 1.4, 5.9, 3.0,
    "Satellite Layer (Google Earth Engine)",
    "Sentinel-2 L2A imagery\nNDWI water mask + NDCI (chlorophyll proxy)\nCached (6 lakes) + On-demand (any GPS)\n→ elevated / watch / nominal / unavailable", hcolor=GREEN)
box(s, 5.5, 2.7, 1.3, 0.6, text="≠ Fused", bold=True, size=20, color=YELLOW,
    align=PP_ALIGN.CENTER)
box(s, 0.5, 4.7, 12.3, 0.4,
    text="Result: Human-reviewed alert candidates dispatched to nearest pollution-control board if HIGH risk",
    size=14, color=LIGHT, align=PP_ALIGN.CENTER)

# ════════════════════════════════════════════════════════════════
# SLIDE 4 — 7-FACTOR CV PIPELINE
# ════════════════════════════════════════════════════════════════
s = prs.slides.add_slide(BLANK); bg(s)
table_slide(s, "7-Factor Computer Vision Pipeline",
    ["#", "Factor", "What it measures"],
    [["1", "Forel-Ule Colorimetry", "Water colour on 1–21 scale (1=blue/clean, 21=brown/polluted)"],
     ["2", "Algae Detection", "% frame showing green/blue-green algal coverage"],
     ["3", "Foam Detection", "White foam presence and % surface coverage"],
     ["4", "Turbidity Estimation", "Water clarity/cloudiness (Laplacian variance)"],
     ["5", "Oil Sheen Detection", "Rainbow iridescence on the surface"],
     ["6", "Colour Abnormality", "Statistical deviation from natural water hues"],
     ["7", "Surface Debris", "Floating solid waste via contour density"]])

# ════════════════════════════════════════════════════════════════
# SLIDE 5 — RISK SCORING FORMULA
# ════════════════════════════════════════════════════════════════
s = prs.slides.add_slide(BLANK); bg(s)
title_area(s, "Composite Risk Scoring Formula")
box(s, 0.5, 1.35, 12.3, 0.5,
    text="S = 0.15·A + 0.18·F + 0.18·(100−T) + 0.10·(100−U) + 0.07·O + 0.15·C + 0.17·D",
    bold=True, size=16, color=ACCENT, align=PP_ALIGN.CENTER)
box(s, 0.5, 1.85, 12.3, 0.4,
    text="A=Algae  F=Foam  T=Turbidity (inverted)  U=Forel-Ule (inverted)  O=Oil  C=Colour-abnormality  D=Debris",
    size=13, color=LIGHT, align=PP_ALIGN.CENTER)
# thresholds
for label, score, color, lx in [
    ("🟢 Low\n0–15", 2.5, GREEN, 1.2),
    ("🟡 Moderate\n16–35", 2.5, YELLOW, 5.0),
    ("🔴 High\n36–100", 2.5, RED, 8.8)]:
    b = s.shapes.add_shape(1, Inches(lx), Inches(2.5), Inches(3.3), Inches(1.5))
    b.fill.solid(); b.fill.fore_color.rgb = RGBColor(0x16, 0x2A, 0x3E)
    b.line.color.rgb = color
    box(s, lx+0.1, 2.6, 3.1, 1.2, text=label, bold=True, size=18, color=color,
        align=PP_ALIGN.CENTER)
box(s, 0.5, 4.3, 12.3, 0.5,
    text="EfficientNet boost: +25 if P(polluted)>0.70  |  YOLO boost: +15–30 if both agree  |  CV safety net: floor at 36 if foam/debris>30%",
    size=13, color=LIGHT, align=PP_ALIGN.CENTER)

# ════════════════════════════════════════════════════════════════
# SLIDE 6 — SATELLITE RESULTS
# ════════════════════════════════════════════════════════════════
s = prs.slides.add_slide(BLANK); bg(s)
table_slide(s, "Sentinel-2 NDCI Results  (6-Lake Comparison)",
    ["Water Body", "Category", "Median NDCI", "Interpretation"],
    [["Hussain Sagar", "Polluted", "0.263", "Highly eutrophic"],
     ["Ulsoor Lake", "Moderate", "0.346", "Intensely eutrophic (small lake)"],
     ["Bellandur Lake", "Polluted", "0.189", "Heavily polluted"],
     ["Varthur Lake", "Polluted", "0.099", "Elevated"],
     ["Hesaraghatta Reservoir", "Clean reference", "0.020", "Near baseline"],
     ["Pangong Lake", "Clean reference", "−0.084", "Clear oligotrophic water"]],
    subtitle="NDCI = (B5−B4)/(B5+B4)  ·  Clean-reference baseline ≈ 0.0155")
box(s, 0.5, 6.5, 12.3, 0.6,
    text="Clean references anchor low; all urban lakes exceed the clean baseline → NDCI discriminates where the image classifier cannot",
    size=14, color=ACCENT, align=PP_ALIGN.CENTER)

# ════════════════════════════════════════════════════════════════
# SLIDE 7 — HONEST VALIDATION
# ════════════════════════════════════════════════════════════════
s = prs.slides.add_slide(BLANK); bg(s)
title_area(s, "Honest Validation on Indian Benchmark",
           "N=200 images · 3 annotators · Fleiss κ=0.76 severity / 0.80 binary · Base rate 64.5% polluted")
table_slide(s, "Honest Validation on Indian Benchmark",
    ["Model", "Accuracy", "Precision", "Recall", "F1"],
    [["CV-only",          "56.5%", "61.7%", "86.1%", "71.8%"],
     ["EfficientNet-only","61.0%", "63.5%", "93.0%", "75.5%"],
     ["YOLO-only",        "43.8%", "68.0%", "30.1%", "41.7%"],
     ["Ensemble",         "64.5%", "64.6%", "99.2%", "78.3%"]],
    subtitle="N=200 images · 3 annotators · Fleiss κ=0.76/0.80 · Base rate 64.5% polluted")
box(s, 0.5, 5.8, 12.3, 0.5,
    text="⚠  Internal val accuracy 99.9% → Indian benchmark ROC-AUC 0.49 (chance)  ·  Ensemble = base rate (always predicts polluted)",
    bold=True, size=14, color=YELLOW, align=PP_ALIGN.CENTER)
box(s, 0.5, 6.35, 12.3, 0.5,
    text="Satellite NDCI is the reliable discriminator where the image classifier fails",
    size=14, color=ACCENT, align=PP_ALIGN.CENTER)

# ════════════════════════════════════════════════════════════════
# SLIDE 8 — MOBILE APP
# ════════════════════════════════════════════════════════════════
s = prs.slides.add_slide(BLANK); bg(s)
bullet_slide(s, "Flutter Mobile App",
    ["Platform: Flutter 3.x (Android/iOS)",
     "Citizen submits geotagged photo in < 60 seconds",
     "Auto-GPS coordinates captured at submission",
     "Contamination type selection (9 categories)",
     "Optional reporter name + notes",
     "Result screen shows composite score + 7-factor breakdown",
     "Polls satellite verdict every 3 seconds until resolved",
     "Satellite badge: Elevated / Watch / Nominal / Unavailable",
     "Retry logic for unreliable network conditions"])

# ════════════════════════════════════════════════════════════════
# SLIDE 9 — AUTHORITY ALERTING
# ════════════════════════════════════════════════════════════════
s = prs.slides.add_slide(BLANK); bg(s)
title_area(s, "Authority Alerting (Human-in-the-Loop)",
           "HIGH-risk reports create a notification candidate — never auto-sends")
box(s, 0.5, 1.45, 12.3, 0.5,
    text="Flow: HIGH-risk report → alert candidate (pending_review) → operator reviews → confirms send",
    size=15, color=WHITE, align=PP_ALIGN.CENTER)
table_slide(s, "Authority Alerting (Human-in-the-Loop)",
    ["Board", "Jurisdiction", "Official Portal"],
    [["CPCB (default fallback)", "National", "cpcb.nic.in"],
     ["KSPCB", "Karnataka / Bengaluru", "kspcb.karnataka.gov.in"],
     ["TSPCB", "Telangana / Hyderabad", "tspcb.cgg.gov.in"],
     ["DPCC", "Delhi", "dpcc.delhi.gov.in"],
     ["TNPCB", "Tamil Nadu / Chennai", "tnpcb.gov.in"],
     ["MPCB / WBPCB / UPPCB / GPCB", "Maharashtra / WB / UP / Gujarat", "state portals"]],
    subtitle="All configured; email verified=False until operator confirms against official site")
box(s, 0.5, 6.5, 12.3, 0.5,
    text="API: POST /alerts/{id}/send (dry-run default) | POST /alerts/{id}/dismiss (false alarm)",
    size=13, color=GREY_TEXT, align=PP_ALIGN.CENTER)

# ════════════════════════════════════════════════════════════════
# SLIDE 10 — TECH STACK
# ════════════════════════════════════════════════════════════════
s = prs.slides.add_slide(BLANK); bg(s)
table_slide(s, "Technology Stack",
    ["Component", "Technology"],
    [["Backend API",    "FastAPI + Uvicorn (Python 3.10+)"],
     ["CV Analysis",    "OpenCV 4.8 + NumPy"],
     ["ML Models",      "EfficientNet-B0 (PyTorch) + YOLOv8n-seg (Ultralytics)"],
     ["Satellite",      "Google Earth Engine + Sentinel-2 L2A"],
     ["Database",       "PostgreSQL 15 + PostGIS 3.3 (spatial queries)"],
     ["Dashboard",      "Vanilla HTML/CSS/JS + Leaflet.js 1.9.4"],
     ["Mobile App",     "Flutter 3.x (Dart)"],
     ["Infrastructure", "Docker Compose (DB) · FastAPI BackgroundTasks (async)"]])

# ════════════════════════════════════════════════════════════════
# SLIDE 11 — KEY FINDINGS
# ════════════════════════════════════════════════════════════════
s = prs.slides.add_slide(BLANK); bg(s)
title_area(s, "Key Scientific Findings")
findings = [
    ("OOD Collapse", "99.9% in-distribution validation → ROC-AUC 0.49 on Indian water", RED),
    ("Ensemble = Base Rate", "Predicts 'polluted' for 99.2% of images — not true skill", YELLOW),
    ("Threshold Tuning Fails", "Youden's J recalibration: spec 2.8%→32.4% but acc drops to 55%", YELLOW),
    ("Satellite Discriminates", "NDCI separates eutrophic urban lakes from clear water (6-lake study)", GREEN),
    ("Honest Contribution", "Negative result + cross-modal corroboration = publishable finding", ACCENT),
]
top = 1.5
for title_f, desc, col in findings:
    b = s.shapes.add_shape(1, Inches(0.5), Inches(top), Inches(12.3), Inches(0.9))
    b.fill.solid(); b.fill.fore_color.rgb = RGBColor(0x16, 0x2A, 0x3E)
    b.line.color.rgb = col
    box(s, 0.65, top+0.05, 3.5, 0.45, text=title_f, bold=True, size=15, color=col)
    box(s, 4.0, top+0.05, 8.8, 0.45, text=desc, size=14, color=WHITE)
    top += 0.98

# ════════════════════════════════════════════════════════════════
# SLIDE 12 — FUTURE WORK
# ════════════════════════════════════════════════════════════════
s = prs.slides.add_slide(BLANK); bg(s)
bullet_slide(s, "Future Work & Roadmap",
    ["Collect labeled Indian training data to retrain classifier (fix OOD gap)",
     "Drop YOLO from production scoring (domain-mismatched on Indian water)",
     "Logistic regression fusion to replace hand-tuned if/elif ensemble",
     "In-situ chlorophyll validation for NDCI threshold calibration",
     "Expand tracked lake list beyond Bengaluru (nation-wide)",
     "Add source URLs/licenses to the benchmark for open redistribution",
     "Production task queue (Celery/RQ) to replace in-process BackgroundTasks",
     "Enable live authority email notifications (confirm SMTP + board contacts first)"])

# ════════════════════════════════════════════════════════════════
# SLIDE 13 — THANK YOU
# ════════════════════════════════════════════════════════════════
s = prs.slides.add_slide(BLANK); bg(s)
accent_bar(s, top=0, height=0.12)
accent_bar(s, top=7.38, height=0.12)
box(s, 0.5, 1.8, 12.3, 1.0, text="Thank You", bold=True, size=52,
    color=ACCENT, align=PP_ALIGN.CENTER)
box(s, 0.5, 2.9, 12.3, 0.5,
    text="AquaWatch — Citizen Science · Honest Science · Real Impact",
    size=20, color=WHITE, align=PP_ALIGN.CENTER)
box(s, 0.5, 3.6, 12.3, 0.5,
    text="github.com/BhoomiNayak/Aquawatch-",
    size=16, color=ACCENT, align=PP_ALIGN.CENTER)
box(s, 0.5, 4.4, 12.3, 0.5,
    text="Pallavi K R · Bhoomi Prashanth Nayak · Hrithika Vishwanath Shetty · Sonika G K · Varsha H L",
    size=14, color=GREY_TEXT, align=PP_ALIGN.CENTER)
box(s, 0.5, 4.9, 12.3, 0.4,
    text="Dept. of Computer Science and Engineering, Sir M Visvesvaraya Institute of Technology, Bengaluru",
    size=12, color=GREY_TEXT, align=PP_ALIGN.CENTER)

os.makedirs(os.path.dirname(OUT), exist_ok=True)
prs.save(OUT)
print(f"Saved: {OUT}  ({os.path.getsize(OUT):,} bytes)  ·  {len(prs.slides)} slides")
