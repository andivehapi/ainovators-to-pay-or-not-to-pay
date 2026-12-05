"""Writes the 10-slide pitch deck as one HTML page, charts as inline SVG.

    python3 docs/pitch/build_deck.py docs/pitch/deck.html            # --no-panel leaves out the review panel
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" --headless=new --no-pdf-header-footer \
        --virtual-time-budget=5000 --print-to-pdf=AInovators_Pitch.pdf "file://$PWD/docs/pitch/deck.html"

Assets next to deck.html: fonts/ (Plus Jakarta Sans, SIL Open Font License, see fonts/OFL.txt),
LUCIDE-LICENSE.txt (the icons), qr-repo.svg (the repository URL), panel-invoice-00107.png (the review
panel, `make panel`: the Don't pay list with invoice 00107 open on its Rules tab) and invoice-example.png (its scan, used with --no-panel).
"""

import sys
from pathlib import Path

OUT = Path(sys.argv[1])

# Slides 4 and 10 show the invoice review panel; --no-panel shows the scan alone and leaves the panel unnamed.
PANEL = "--no-panel" not in sys.argv[2:]

BG = "#05102a"
INK = "#071a40"
WHITE = "#ffffff"
TEXT = "#dfe7f5"
MUTED = "#9aabc8"
ACCENT = "#1897ff"
KICKER = "#6aaeff"
RULE = "rgba(120,170,255,.28)"
GRID = "rgba(255,255,255,.12)"
OK = "#3dd68c"
BAD = "#ff5a5f"
S1 = ACCENT     # train series
S2 = "#ff8a3d"  # public series (direct labels + legend, never colour alone)
FONT = "'Plus Jakarta Sans', 'Helvetica Neue', sans-serif"
MONO = "Menlo, 'SF Mono', monospace"

# ---------------------------------------------------------------- evaluation chart
train = [0.691, 0.747, 0.781, 0.816, 0.826, 0.830, 0.834, 0.842, 0.862, 0.883, 0.889, 0.907,
         0.910, 0.921, 0.937, 0.944, 0.946, 0.952, 0.955, 0.958, 0.985, 0.9999, 0.9999, 1.000]
public = {2: 0.667, 8: 0.783, 11: 0.806, 13: 0.853, 15: 0.926, 17: 0.928, 20: 0.930,
          22: 0.9997, 23: 1.000}

W, H = 1640, 520
L, R, T, B = 80, 120, 24, 66
Y0, Y1 = 0.65, 1.0


def x(step):
    return L + (step - 1) / 23 * (W - L - R)


def y(v):
    return T + (Y1 - v) / (Y1 - Y0) * (H - T - B)


def evaluation_chart():
    parts = [(f'<svg width="{W}" height="{H}" viewBox="0 0 {W} {H}" xmlns="http://www.w3.org/2000/svg" '
              f'font-family="{FONT}">')]
    for v in (0.7, 0.8, 0.9, 1.0):
        parts.append(f'<line x1="{L}" x2="{W - R}" y1="{y(v):.1f}" y2="{y(v):.1f}" stroke="{GRID}" stroke-width="1"/>')
        parts.append(f'<text x="{L - 16}" y="{y(v) + 8:.1f}" text-anchor="end" font-size="22" fill="{MUTED}">{v:.1f}</text>')
    for s in (1, 5, 10, 15, 20, 24):
        parts.append(f'<text x="{x(s):.1f}" y="{H - 34}" text-anchor="middle" font-size="22" fill="{MUTED}">{s}</text>')
    parts.append(f'<text x="{(L + W - R) / 2:.1f}" y="{H - 2}" text-anchor="middle" font-size="20" fill="{MUTED}">step</text>')
    pts = " ".join(f"{x(i + 1):.1f},{y(v):.1f}" for i, v in enumerate(train))
    parts.append(f'<polyline points="{pts}" fill="none" stroke="{S1}" stroke-width="4" stroke-linejoin="round" stroke-linecap="round"/>')
    ppts = " ".join(f"{x(s):.1f},{y(v):.1f}" for s, v in public.items())
    parts.append(f'<polyline points="{ppts}" fill="none" stroke="{S2}" stroke-width="4" stroke-linejoin="round" stroke-linecap="round"/>')
    for s, v in public.items():
        parts.append(f'<circle cx="{x(s):.1f}" cy="{y(v):.1f}" r="7" fill="{S2}" stroke="{BG}" stroke-width="3"/>')
    parts.append(f'<circle cx="{x(24):.1f}" cy="{y(1.0):.1f}" r="8" fill="{S1}" stroke="{BG}" stroke-width="3"/>')
    parts.append(f'<text x="{x(24) + 20:.1f}" y="{y(1.0) + 9:.1f}" font-size="26" font-weight="800" fill="{WHITE}">1.000</text>')

    def note(step, v, to_v, lines):
        cx = x(step)
        parts.append(f'<line x1="{cx:.1f}" y1="{y(v) + 10:.1f}" x2="{cx:.1f}" y2="{y(to_v) - 28:.1f}" stroke="{MUTED}" stroke-width="1"/>')
        for k, line in enumerate(lines):
            weight = "700" if k == 0 else "400"
            fill = WHITE if k == 0 else MUTED
            parts.append(f'<text x="{cx:.1f}" y="{y(to_v) + k * 28:.1f}" text-anchor="middle" '
                         f'font-size="22" font-weight="{weight}" fill="{fill}">{line}</text>')
    note(21, 0.985, 0.82, ["PaddleOCR text: 0.958 → 0.985", "same prompt, same code"])
    note(15, 0.926, 0.735, ["Gresa's review of reading errors", "public 0.853 → 0.926"])
    parts.append("</svg>")
    return "\n".join(parts)


# ---------------------------------------------------------------- rules chart
rules = [
    ("vendor_unknown", "UID not in the vendor registry", 116),
    ("uid_invalid_or_missing", "no valid Swiss UID", 40),
    ("blacklisted", "vendor on Elsinore's blacklist", 37),
    ("already_paid", "invoice number already paid", 31),
    ("iban_invalid_or_missing", "no IBAN that passes mod-97", 30),
    ("vat_amount_mismatch", "VAT amounts don't explain total − net", 17),
    ("amount_missing", "no total", 14),
    ("vat_rate_impossible", "implied VAT above 8.1 %", 12),
    ("iban_not_vendors", "IBAN differs from the registry's", 10),
    ("number_missing", "no invoice number", 8),
    ("vat_not_added", "total = net, but a VAT rate is printed", 6),
    ("vat_total_mismatch", "net + printed VAT ≠ total", 5),
]


def rules_chart():
    rw, row, bar = 1060, 48, 22
    label_w, max_bar = 600, 380
    h = row * len(rules)
    parts = [(f'<svg width="{rw}" height="{h}" viewBox="0 0 {rw} {h}" xmlns="http://www.w3.org/2000/svg" '
              f'font-family="{FONT}">')]
    for i, (name, desc, n) in enumerate(rules):
        cy = i * row + row / 2
        parts.append(f'<text x="0" y="{cy - 3:.1f}" font-family="{MONO}" font-size="20" fill="{WHITE}">{name}</text>')
        parts.append(f'<text x="0" y="{cy + 18:.1f}" font-size="16" fill="{MUTED}">{desc}</text>')
        w = max(6, n / 116 * max_bar)
        x0 = label_w
        # 4px rounded data-end, square at the baseline
        parts.append(f'<path d="M{x0},{cy - bar / 2:.1f} h{w - 4:.1f} a4,4 0 0 1 4,4 v{bar - 8} a4,4 0 0 1 -4,4 h-{w - 4:.1f} z" fill="{ACCENT}"/>')
        parts.append(f'<text x="{x0 + w + 12:.1f}" y="{cy + 8:.1f}" font-size="22" font-weight="700" fill="{WHITE}">{n}</text>')
    parts.append(f'<line x1="{label_w}" x2="{label_w}" y1="0" y2="{h}" stroke="{RULE}" stroke-width="1"/>')
    parts.append("</svg>")
    return "\n".join(parts)


# Lucide icons (ISC licence, see LUCIDE-LICENSE.txt): the path data of lucide 0.577.0, drawn on a 24-unit grid.
ICONS = {
    "file-text": [("path", {"d": "M6 22a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h8a2.4 2.4 0 0 1 1.704.706l3.588 3.588A2.4 2.4 0 0 1 20 8v12a2 2 0 0 1-2 2z"}),
                  ("path", {"d": "M14 2v5a1 1 0 0 0 1 1h5"}), ("path", {"d": "M10 9H8"}), ("path", {"d": "M16 13H8"}),
                  ("path", {"d": "M16 17H8"})],
    "scan-text": [("path", {"d": "M3 7V5a2 2 0 0 1 2-2h2"}), ("path", {"d": "M17 3h2a2 2 0 0 1 2 2v2"}),
                  ("path", {"d": "M21 17v2a2 2 0 0 1-2 2h-2"}), ("path", {"d": "M7 21H5a2 2 0 0 1-2-2v-2"}),
                  ("path", {"d": "M7 8h8"}), ("path", {"d": "M7 12h10"}), ("path", {"d": "M7 16h6"})],
    "sparkles": [("path", {"d": "M11.017 2.814a1 1 0 0 1 1.966 0l1.051 5.558a2 2 0 0 0 1.594 1.594l5.558 1.051a1 1 0 0 1 0 1.966l-5.558 1.051a2 2 0 0 0-1.594 1.594l-1.051 5.558a1 1 0 0 1-1.966 0l-1.051-5.558a2 2 0 0 0-1.594-1.594l-5.558-1.051a1 1 0 0 1 0-1.966l5.558-1.051a2 2 0 0 0 1.594-1.594z"}),
                 ("path", {"d": "M20 2v4"}), ("path", {"d": "M22 4h-4"}), ("circle", {"cx": "4", "cy": "20", "r": "2"})],
    "shield-check": [("path", {"d": "M20 13c0 5-3.5 7.5-7.66 8.95a1 1 0 0 1-.67-.01C7.5 20.5 4 18 4 13V6a1 1 0 0 1 1-1c2 0 4.5-1.2 6.24-2.72a1.17 1.17 0 0 1 1.52 0C14.51 3.81 17 5 19 5a1 1 0 0 1 1 1z"}),
                     ("path", {"d": "m9 12 2 2 4-4"})],
    "database": [("ellipse", {"cx": "12", "cy": "5", "rx": "9", "ry": "3"}), ("path", {"d": "M3 5V19A9 3 0 0 0 21 19V5"}),
                 ("path", {"d": "M3 12A9 3 0 0 0 21 12"})],
    "scale": [("path", {"d": "M12 3v18"}), ("path", {"d": "m19 8 3 8a5 5 0 0 1-6 0zV7"}),
              ("path", {"d": "M3 7h1a17 17 0 0 0 8-2 17 17 0 0 0 8 2h1"}), ("path", {"d": "m5 8 3 8a5 5 0 0 1-6 0zV7"}),
              ("path", {"d": "M7 21h10"})],
    "arrow-right": [("path", {"d": "M5 12h14"}), ("path", {"d": "m12 5 7 7-7 7"})],
    "check": [("path", {"d": "M20 6 9 17l-5-5"})],
    "x": [("path", {"d": "M18 6 6 18"}), ("path", {"d": "m6 6 12 12"})],
}


def icon(name, size, color, stroke=2.0):
    shapes = "".join(f"<{tag} " + " ".join(f'{k}="{v}"' for k, v in attrs.items()) + "/>" for tag, attrs in ICONS[name])
    return (f'<svg class="icon" width="{size}" height="{size}" viewBox="0 0 24 24" fill="none" stroke="{color}" '
            f'stroke-width="{stroke}" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">{shapes}</svg>')


ARROW = icon("arrow-right", 30, ACCENT, 2.5)
CHECK = icon("check", 28, OK, 3)
CROSS = icon("x", 28, BAD, 3)


def font_faces():
    return "\n".join(
        f'@font-face {{ font-family: "Plus Jakarta Sans"; font-style: normal; font-weight: {w}; font-display: block; '
        f'src: url("fonts/plus-jakarta-sans-latin-{w}-normal.woff2") format("woff2"); }}'
        for w in (400, 500, 600, 700, 800))


CSS = f"""
{font_faces()}
@page {{ size: 1920px 1080px; margin: 0; }}
* {{ box-sizing: border-box; }}
html, body {{ margin: 0; padding: 0; background: {BG}; }}
body {{ font-family: {FONT}; color: {TEXT}; -webkit-print-color-adjust: exact; print-color-adjust: exact;
       -webkit-font-smoothing: antialiased; }}
.slide {{ width: 1920px; height: 1080px; position: relative; overflow: hidden; padding: 92px 140px 96px;
          break-after: page; page-break-after: always;
          background:
            radial-gradient(1200px 820px at -4% -8%, rgba(16,78,160,.62), transparent 68%),
            radial-gradient(1000px 760px at 104% 108%, rgba(12,70,160,.55), transparent 68%),
            radial-gradient(900px 520px at 52% 118%, rgba(70,92,140,.30), transparent 70%),
            {BG}; }}
.slide:last-child {{ break-after: auto; page-break-after: auto; }}
.kicker {{ font-size: 24px; font-weight: 700; letter-spacing: .22em; text-transform: uppercase; color: {KICKER}; margin: 0 0 26px; }}
h1 {{ font-size: 80px; font-weight: 800; line-height: 1.02; letter-spacing: -0.035em; color: {WHITE}; margin: 0 0 56px; }}
h1 em, .accent {{ font-style: normal; color: {ACCENT}; }}
h1.xl {{ font-size: 100px; }}
h1.md {{ font-size: 68px; margin-bottom: 44px; }}
p, li {{ font-size: 28px; line-height: 1.42; }}
b {{ color: {WHITE}; }}
.muted {{ color: {MUTED}; }}
code, .mono {{ font-family: {MONO}; font-size: .84em; }}
.footer {{ position: absolute; left: 140px; right: 140px; bottom: 40px; display: flex; justify-content: space-between;
           font-size: 18px; color: rgba(255,255,255,.42); letter-spacing: .02em; }}
/* numbered columns: a thin rule, a blue number, a bold line */
.cols {{ display: grid; gap: 56px; }}
.col {{ border-top: 1.5px solid {RULE}; padding-top: 30px; }}
.col .n {{ font-size: 28px; font-weight: 800; letter-spacing: .06em; color: {ACCENT}; margin-bottom: 14px; }}
.col h3 {{ font-size: 38px; font-weight: 700; line-height: 1.18; letter-spacing: -0.015em; color: {WHITE}; margin: 0 0 14px; }}
.col p {{ font-size: 25px; line-height: 1.45; color: {MUTED}; margin: 0; }}
.why {{ position: absolute; left: 140px; right: 140px; bottom: 110px; border-left: 5px solid {ACCENT};
        padding: 4px 0 4px 26px; font-size: 27px; color: {MUTED}; }}
/* cover */
.cover h1 {{ font-size: 156px; letter-spacing: -0.045em; line-height: .98; margin: 0 0 30px; }}
.cover .sub {{ font-size: 40px; font-weight: 500; color: {TEXT}; margin: 0 0 84px; }}
.stats {{ display: flex; gap: 96px; }}
.stat .v {{ font-size: 92px; font-weight: 800; letter-spacing: -0.03em; line-height: 1; color: {WHITE}; }}
.stat .l {{ font-size: 24px; color: {MUTED}; margin-top: 14px; max-width: 380px; line-height: 1.4; }}
.team {{ position: absolute; left: 140px; right: 140px; bottom: 92px; display: flex; gap: 72px; align-items: baseline; }}
.team .t {{ font-size: 20px; font-weight: 700; letter-spacing: .22em; text-transform: uppercase; color: {KICKER}; }}
.team .p {{ font-size: 30px; font-weight: 700; color: {WHITE}; }}
/* architecture */
.perimeter {{ border: 2px dashed rgba(150,190,255,.45); border-radius: 26px; padding: 30px 30px 34px; }}
.perimeter .tag {{ font-size: 20px; font-weight: 700; letter-spacing: .2em; text-transform: uppercase; color: {KICKER}; margin: 0 0 24px; }}
.flow {{ display: flex; align-items: stretch; }}
.box {{ flex: 1; border: 1.5px solid rgba(150,190,255,.28); border-radius: 18px; padding: 24px 20px; background: rgba(255,255,255,.04); }}
.box .icon {{ display: block; margin-bottom: 18px; }}
.box h4 {{ margin: 0 0 12px; font-size: 27px; font-weight: 700; color: {WHITE}; letter-spacing: -0.01em; }}
.box p {{ margin: 0; font-size: 21px; line-height: 1.42; color: {MUTED}; }}
.box.llm {{ background: linear-gradient(160deg, #1f9bff, #0a62d0); border-color: transparent;
            box-shadow: 0 18px 50px rgba(24,151,255,.35); }}
.box.llm p {{ color: #e8f2ff; }}
.arrow {{ width: 48px; display: flex; align-items: center; justify-content: center; font-size: 32px; color: {ACCENT}; }}
.chips {{ display: flex; gap: 20px; margin-top: 34px; align-items: center; }}
.chip {{ border-radius: 999px; padding: 12px 28px; font-size: 25px; font-weight: 700; color: {WHITE};
         border: 2px solid {ACCENT}; background: rgba(24,151,255,.10); }}
/* product */
.shot {{ position: absolute; right: 0; top: 332px; width: 1080px; border-radius: 18px 0 0 18px;
         border: 1px solid rgba(255,255,255,.10); border-right: 0; box-shadow: 0 40px 120px rgba(0,0,0,.55); }}
.shot-cap {{ position: absolute; right: 140px; top: 292px; font-size: 20px; font-weight: 700; letter-spacing: .2em;
             text-transform: uppercase; color: {KICKER}; }}
.scan {{ position: absolute; right: 160px; top: 96px; height: 888px; border-radius: 10px; transform: rotate(1.2deg);
         box-shadow: 0 40px 120px rgba(0,0,0,.55); }}
.checks {{ list-style: none; margin: 0; padding: 0; width: 620px; }}
.checks li {{ display: grid; grid-template-columns: 46px 1fr; font-size: 25px; line-height: 1.32; padding: 13px 0;
              border-bottom: 1px solid {RULE}; color: {WHITE}; }}
.checks .ok, .checks .bad {{ padding-top: 1px; }}
.checks .k {{ color: {MUTED}; font-size: 19px; display: block; margin-top: 3px; }}
.verdict {{ margin-top: 28px; width: 620px; border-left: 5px solid {BAD}; background: rgba(255,90,95,.10);
            border-radius: 0 14px 14px 0; padding: 20px 26px; }}
.verdict .d {{ font-size: 32px; font-weight: 800; color: #ff7a7f; }}
.verdict p {{ font-size: 21px; margin: 8px 0 0; color: {TEXT}; line-height: 1.42; }}
/* tables */
table.t {{ border-collapse: collapse; width: 100%; }}
.t th {{ text-align: left; font-size: 19px; font-weight: 700; letter-spacing: .16em; text-transform: uppercase; color: {KICKER};
         padding: 0 22px 16px 0; border-bottom: 1.5px solid {RULE}; }}
.t td {{ font-size: 26px; padding: 19px 22px 19px 0; border-bottom: 1px solid {RULE}; vertical-align: top; line-height: 1.36; color: {TEXT}; }}
.t td.n {{ font-family: {MONO}; font-size: 22px; white-space: nowrap; color: {WHITE}; }}
.t td.k {{ font-weight: 700; color: {WHITE}; }}
/* big numbers */
.big {{ border-top: 1.5px solid {RULE}; padding-top: 24px; }}
.big .v {{ font-size: 76px; font-weight: 800; letter-spacing: -0.03em; line-height: 1; color: {ACCENT}; }}
.big .l {{ font-size: 23px; color: {MUTED}; margin-top: 14px; line-height: 1.4; }}
.legend {{ display: flex; gap: 44px; font-size: 23px; margin: -20px 0 18px; color: {TEXT}; }}
.legend span::before {{ content: ""; display: inline-block; width: 32px; height: 5px; border-radius: 3px;
                        vertical-align: middle; margin-right: 12px; background: var(--c); }}
ul.plain {{ margin: 0; padding: 0; list-style: none; }}
ul.plain li {{ font-size: 26px; margin-bottom: 18px; line-height: 1.42; color: {TEXT}; padding-left: 34px; position: relative; }}
ul.plain li::before {{ content: ""; position: absolute; left: 0; top: 18px; width: 16px; height: 3px; border-radius: 2px; background: {ACCENT}; }}
h3.sec {{ font-size: 22px; font-weight: 700; letter-spacing: .2em; text-transform: uppercase; color: {KICKER}; margin: 0 0 26px; }}
.close {{ position: absolute; left: 140px; right: 140px; bottom: 96px; display: flex; align-items: center; gap: 40px;
          border-top: 1.5px solid {RULE}; padding-top: 36px; }}
.qr {{ background: #fff; border-radius: 16px; padding: 14px; width: 172px; height: 172px; flex: none; }}
.qr img {{ width: 144px; height: 144px; display: block; }}
"""


def footer(n):
    return (f'<div class="footer"><span>AInovators · To pay, or not to pay · Hack Apertus Basel 2026</span>'
            f'<span>{n} / 10</span></div>')


def example_visual():
    """Slide 4's picture: the review panel with the scan, or the scan alone."""
    if PANEL:
        return ('<div class="shot-cap">The review panel · <span style="color:#fff">make panel</span></div>'
                '<img class="shot" src="panel-invoice-00107.png" alt="Review panel: the Don\'t pay list with invoice '
                '00107 of Christen Management AG open, its 12 rules, one failed: the IBAN differs from the '
                'supplier\'s registered account">')
    return '<img class="scan" src="invoice-example.png" alt="Scanned invoice 00107 of Christen Management AG">'


review_next = ("The review panel already lists every refusal with its reason. Next, people confirm or overturn "
               "each one there, and new patterns become rules." if PANEL else
               "A review queue for held invoices, ordered by reason, so people confirm each refusal and new "
               "patterns become rules.")


slides = []

slides.append("""
<section class="slide cover">
  <p class="kicker">Hack Apertus Basel · Artificialy challenge</p>
  <h1>To pay,<br><em>or not to pay.</em></h1>
  <p class="sub">Apertus reads. Code verifies. Rules decide.</p>
  <div class="stats">
    <div class="stat"><div class="v">1.000</div><div class="l">on the 400 training invoices: every field, every decision</div></div>
    <div class="stat"><div class="v">1.000</div><div class="l">public leaderboard (v14)</div></div>
    <div class="stat"><div class="v">24</div><div class="l">measured steps from a 0.691 baseline</div></div>
  </div>
  <div class="team"><span class="t">Team AInovators</span><span class="p">Andi Vehapi</span><span class="p">Edin Grazhda</span><span class="p">Gresa Muqaj</span></div>
</section>""")

slides.append(f"""
<section class="slide">
  <p class="kicker">Our approach</p>
  <h1 class="xl">A language model reads well.<br><em>It should not decide alone.</em></h1>
  <div class="cols" style="grid-template-columns: 1fr 1fr 1fr;">
    <div class="col"><div class="n">01</div><h3>Apertus reads</h3>
      <p>Apertus v1.5 70B copies 15 fields exactly as printed, from the OCR text of one invoice, in German, French, Italian or English. It computes nothing.</p></div>
    <div class="col"><div class="n">02</div><h3>Code verifies</h3>
      <p>Every value is checked against something that cannot invent: the payment QR code, IBAN, reference and UID check digits, Elsinore's registry and payment history, and the invoice's own VAT arithmetic.</p></div>
    <div class="col"><div class="n">03</div><h3>Rules decide</h3>
      <p>12 named rules. Any rule that fires refuses the invoice, and its name is the reason. The system fails closed, and every decision can be explained to an accountant.</p></div>
  </div>
  <div class="why">Why: given the page images, Apertus invented values and scored <b>0.228</b> on 40 invoices,
    <b>0.317</b> with the payment QR code. Given OCR text and the QR code it scored <b>0.744</b>.</div>
  {footer(2)}
</section>""")

slides.append(f"""
<section class="slide">
  <p class="kicker">Architecture</p>
  <h1 class="md">Everything runs inside the organisation.<br><em>One connection: the Apertus endpoint.</em></h1>
  <div class="perimeter">
    <p class="tag">On-premise / air-gapped</p>
    <div class="flow">
      <div class="box">{icon("file-text", 40, ACCENT)}<h4>Invoice PDF</h4><p>Scan, phone photo or digital PDF. 9 in 10 have no text layer.</p></div>
      <div class="arrow">{ARROW}</div>
      <div class="box">{icon("scan-text", 40, ACCENT)}<h4>Text + QR</h4><p>PaddleOCR, open PP-OCRv6 models, local. Payment QR code read by zxing-cpp.</p></div>
      <div class="arrow">{ARROW}</div>
      <div class="box llm">{icon("sparkles", 40, WHITE)}<h4>Apertus v1.5 70B</h4><p>Copies 15 fields as printed, as JSON. One invoice per call, no tools.</p></div>
      <div class="arrow">{ARROW}</div>
      <div class="box">{icon("shield-check", 40, ACCENT)}<h4>Verify</h4><p>QR values win. Check digits. A second OCR look where a check fails.</p></div>
      <div class="arrow">{ARROW}</div>
      <div class="box">{icon("database", 40, ACCENT)}<h4>Check</h4><p>Vendor registry, blacklist, payment history (SQLite). VAT arithmetic.</p></div>
      <div class="arrow">{ARROW}</div>
      <div class="box">{icon("scale", 40, ACCENT)}<h4>Decide</h4><p>12 rules → <b>pay</b> / <b>not_pay</b> with reasons, and a trace per invoice.</p></div>
    </div>
  </div>
  <div class="chips">
    <span style="font-size:25px;color:{MUTED};margin-right:6px;">Deployable as</span>
    <span class="chip">a) On-premise</span><span class="chip">b) Air-gapped</span><span class="chip">c) Sovereign Swiss cloud</span>
  </div>
  <p class="muted" style="font-size:24px;margin:22px 0 0;">Build time downloads packages, OCR models and Apertus weights. At runtime the only call leaves for
    <code style="color:{WHITE}">LLM_BASE_URL</code>: an Apertus server on your own GPUs or in a Swiss cloud.</p>
  {footer(3)}
</section>""")

slides.append(f"""
<section class="slide">
  <p class="kicker">One invoice, end to end</p>
  <h1 class="md">Everything checks out,<br><em>except the bank account.</em></h1>
  <ul class="checks">
    <li><span class="ok">{CHECK}</span><span>Christen Management AG, Zürich<span class="k">known vendor: name and address match the registry</span></span></li>
    <li><span class="ok">{CHECK}</span><span><span class="mono">CHE-014.506.955</span><span class="k">UID passes its mod-11 check digit</span></span></li>
    <li><span class="ok">{CHECK}</span><span>Invoice 00107, CHF 1,857.97<span class="k">total = QR code; net 1,718.75 + VAT 139.22 = total; not paid before</span></span></li>
    <li><span class="ok">{CHECK}</span><span><span class="mono">CH19 3176 8804 7954 8653 2</span><span class="k">IBAN passes mod-97</span></span></li>
    <li><span class="bad">{CROSS}</span><span>Registry holds <span class="mono">CH60 3176 8691 8928 6279 5</span><span class="k">same bank, different account</span></span></li>
  </ul>
  <div class="verdict"><div class="d">not_pay · <span class="mono" style="font-size:27px;">iban_not_vendors</span></div>
    <p>A genuine-looking invoice that diverts the payment to another account. The rule fires on 10 training invoices, and all 10 must be refused.</p></div>
  {example_visual()}
  {footer(4)}
</section>""")

guards = [
    ("Copy, don't compute", "Values as printed, <code>null</code> if not printed. Code converts and calculates."),
    ("One invoice, nothing else", "No registry, no history, no other invoices, no tools. At most 12,000 characters."),
    ("Structured output", "Fixed JSON keys, validated with pydantic. A wrong type is dropped, never guessed."),
    ("Deterministic sources win", "Where the QR code holds a value, it replaces the model's reading."),
    ("Verifiable or empty", "IBAN mod-97, QR reference mod-10, RF mod-97, UID mod-11. Totals must be printed."),
    ("No silent filling", "A missing value is never filled from the registry. 11 frauds use a UID one digit away from a real one."),
    ("Fail closed, and explain", "Any rule refuses the invoice. Its name is the reason in the trace."),
    ("Reproducible", "Answers cached by request hash, OCR by file hash, transcripts committed."),
]
gcols = "\n".join(f'<div class="col" style="padding-top:24px;"><div class="n" style="font-size:24px;">{i + 1:02d}</div>'
                  f'<h3 style="font-size:30px;">{t}</h3><p style="font-size:22px;">{d}</p></div>'
                  for i, (t, d) in enumerate(guards))
slides.append(f"""
<section class="slide">
  <p class="kicker">Guardrails and context restriction</p>
  <h1 class="xl">Apertus never guesses.<br><em>Code never trusts.</em></h1>
  <div class="cols" style="grid-template-columns: repeat(4, 1fr); gap: 44px 48px;">{gcols}</div>
  {footer(5)}
</section>""")

slides.append(f"""
<section class="slide">
  <p class="kicker">The decision</p>
  <h1 class="md">12 rules, found in the training data.<br><em>None of them refuses an invoice we should pay.</em></h1>
  <div style="display:grid;grid-template-columns:1060px 1fr;gap:90px;align-items:start;">
    <div>
      <p class="muted" style="font-size:21px;margin:0 0 12px;">How often each rule fires on the 400 training invoices</p>
      {rules_chart()}
    </div>
    <div style="padding-top:38px;">
      <div class="big" style="margin-bottom:40px;"><div class="v">168 / 168</div><div class="l">invoices to pay are paid</div></div>
      <div class="big" style="margin-bottom:40px;"><div class="v">232 / 232</div><div class="l">invoices to refuse are refused</div></div>
      <p style="font-size:23px;color:{MUTED};margin:0;">Each rule was designed on the true training fields first, then kept only if the full pipeline score rose.
        An invoice can fire several rules.</p>
    </div>
  </div>
  {footer(6)}
</section>""")

slides.append(f"""
<section class="slide">
  <p class="kicker">Evaluation procedure</p>
  <h1 class="md">24 measured steps, <em>from 0.691 to 1.000.</em></h1>
  <div class="legend"><span style="--c:{S1}">Train, all 400 invoices (official scorer)</span><span style="--c:{S2}">Public leaderboard (Kaggle uploads)</span></div>
  {evaluation_chart()}
  <div class="cols" style="grid-template-columns: 1fr 1fr 1fr; gap: 56px; margin-top: 18px;">
    <p style="font-size:23px;margin:0;color:{MUTED};">Every change scored on all 400 training invoices before commit. The score is in the commit message.</p>
    <p style="font-size:23px;margin:0;color:{MUTED};">Kaggle only at milestones: 11 uploads. The leaderboard was a sanity check, not the target.</p>
    <p style="font-size:23px;margin:0;color:{MUTED};">The largest gain was the text, not the rules. Every step and every rejected idea is in <code style="color:{WHITE}">docs/experiments.md</code>.</p>
  </div>
  {footer(7)}
</section>""")

slides.append(f"""
<section class="slide">
  <p class="kicker">Trade-offs</p>
  <h1 class="md">What we measured, <em>and what we left out.</em></h1>
  <table class="t">
    <tr><th style="width:24%">Choice</th><th style="width:33%">Measured</th><th>Decision</th></tr>
    <tr><td class="k">Images or text for Apertus</td><td class="n">0.317 → 0.744 (40 invoices, with QR)</td><td>OCR text. The images serve the OCR, the QR code and the second look.</td></tr>
    <tr><td class="k">Tesseract or PaddleOCR</td><td class="n">0.958 → 0.985, same code</td><td>PaddleOCR: open weights, Apache-2.0, runs locally.</td></tr>
    <tr><td class="k">Apertus 70B or 8B</td><td class="n">extraction 1.000 vs 0.997<br>same 400 decisions</td><td>70B submitted. The 8B needs an eighth of the memory, answers 4× faster: a cheaper deployment.</td></tr>
    <tr><td class="k">OCR medium or tiny models</td><td class="n">1.000 vs 0.9915</td><td>Medium. Tiny is 7× faster on a CPU, but held 2 invoices to pay.</td></tr>
    <tr><td class="k">Classifier or rules</td><td class="n">400 examples</td><td>Rules: too few examples to trust a classifier on fraud.</td></tr>
    <tr><td class="k">Cloud OCR</td><td class="n">not measured</td><td>Left out: it would send every invoice outside.</td></tr>
  </table>
  {footer(8)}
</section>""")

slides.append(f"""
<section class="slide">
  <p class="kicker">Deployment and reproducibility</p>
  <h1 class="md">Deployable on-prem.<br><em>Reproducible from a fresh clone.</em></h1>
  <div style="display:grid;grid-template-columns:1fr 1fr;gap:90px;">
    <div style="display:grid;grid-template-columns:1fr 1fr;gap:44px 48px;">
      <div class="big"><div class="v">2.4 s</div><div class="l">scanned invoice, PDF to decision with Apertus 8B and OCR on one GPU. 7.3 s with the 70B.</div></div>
      <div class="big"><div class="v">0.77 s</div><div class="l">PaddleOCR per scan on one NVIDIA L40S, same submission as on the CPU</div></div>
      <div class="big"><div class="v">2 × 80 GB</div><div class="l">GPUs hold Apertus 70B in bf16. The 8B fits in 18 GB.</div></div>
      <div class="big"><div class="v">3 s</div><div class="l">QR codes, checks and rules for all 200 test invoices, from the cache</div></div>
    </div>
    <div>
      <table class="t">
        <tr><th>Fresh clone, no cache, fresh Apertus calls</th><th></th></tr>
        <tr><td>Decisions identical to v13, the upload at that time</td><td class="n">200 / 200</td></tr>
        <tr><td>Rows identical in every field</td><td class="n">199 / 200</td></tr>
        <tr><td>… the same answers replayed after step 25's fix</td><td class="n">200 / 200</td></tr>
        <tr><td>Time for <code style="color:{WHITE}">make run-test</code></td><td class="n">3.5 min</td></tr>
        <tr><td>Tests (<code style="color:{WHITE}">make test</code>)</td><td class="n">182 pass</td></tr>
      </table>
      <p style="font-size:23px;color:{MUTED};margin-top:28px;">With the answer cache, a rerun writes the uploaded <code style="color:{WHITE}">submission.csv</code> byte for byte.
        PDF to CSV with no manual step: <code style="color:{WHITE}">make install</code>, <code style="color:{WHITE}">make run-test</code>. New scans need <code style="color:{WHITE}">make ocr-paddle</code> first.</p>
    </div>
  </div>
  {footer(9)}
</section>""")

slides.append(f"""
<section class="slide">
  <p class="kicker">Limits and next steps</p>
  <h1 class="md">What a train score of 1.000 <em>does not tell you.</em></h1>
  <div style="display:grid;grid-template-columns:1fr 1fr;gap:96px;">
    <div><h3 class="sec">Known limits</h3>
      <ul class="plain">
        <li>101 of 140 vendors have no IBAN in the registry: a fraudster's valid IBAN on their invoice would be paid. In the data, every changed IBAN of these vendors fails its check digit (14 of 14).</li>
        <li>The rules come from 400 invoices. Generic signals do not help here: a name or address that differs from the registry appears on 31 and 24 invoices we must pay.</li>
        <li>A foreign VAT rate is held for a person to decide. All 77 training invoices from foreign vendors that print a net and a total charge Swiss VAT.</li>
      </ul></div>
    <div><h3 class="sec">Next</h3>
      <ul class="plain">
        <li>Hold the first payment to an IBAN Elsinore has never paid, until a person confirms it.</li>
        <li>{review_next}</li>
        <li>Serve Apertus 8B on own hardware: the same 400 decisions in 18 GB of GPU memory.</li>
      </ul></div>
  </div>
  <div class="close">
    <div class="qr"><img src="qr-repo.svg" alt="QR code of the repository URL"></div>
    <div>
      <p style="font-size:22px;font-weight:700;letter-spacing:.2em;text-transform:uppercase;color:{KICKER};margin:0 0 10px;">Code, report and experiment log</p>
      <p class="mono" style="font-size:30px;color:{WHITE};margin:0 0 12px;">github.com/andivehapi/ainovators-to-pay-or-not-to-pay</p>
      <p style="font-size:24px;color:{MUTED};margin:0;">Team AInovators · Andi Vehapi · Edin Grazhda · Gresa Muqaj</p>
    </div>
  </div>
  {footer(10)}
</section>""")

html = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<title>AInovators: To pay, or not to pay</title>
<!-- Generated by docs/pitch/build_deck.py; its docstring has the command that prints the PDF. -->
<style>{CSS}</style></head>
<body>
{''.join(slides)}
</body></html>
"""
OUT.write_text(html, encoding="utf-8")
print("wrote", OUT, len(slides), "slides")
