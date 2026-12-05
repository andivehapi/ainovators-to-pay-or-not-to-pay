"""Writes the 10-slide pitch deck as one HTML page, charts as inline SVG.

    python3 docs/pitch/build_deck.py docs/pitch/deck.html
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" --headless=new --no-pdf-header-footer \
        --print-to-pdf=AInovators_Pitch.pdf "file://$PWD/docs/pitch/deck.html"
"""

import sys
from pathlib import Path

OUT = Path(sys.argv[1])

INK = "#0b2545"
RED = "#c8102e"
GREEN = "#0a7d2c"
MUTED = "#5b6577"
GRID = "#e3e6eb"
S1 = "#257de0"  # train series (validated categorical slot 1)
S2 = "#f47230"  # public series (slot 2; contrast WARN -> direct labels + legend)

# ---------------------------------------------------------------- evaluation chart
train = [0.691, 0.747, 0.781, 0.816, 0.826, 0.830, 0.834, 0.842, 0.862, 0.883, 0.889, 0.907,
         0.910, 0.921, 0.937, 0.944, 0.946, 0.952, 0.955, 0.958, 0.985, 0.9999, 0.9999, 1.000]
public = {2: 0.667, 8: 0.783, 11: 0.806, 13: 0.853, 15: 0.926, 17: 0.928, 20: 0.930,
          22: 0.9997, 23: 1.000}

W, H = 1700, 560
L, R, T, B = 90, 120, 30, 70
Y0, Y1 = 0.65, 1.0


def x(step):
    return L + (step - 1) / 23 * (W - L - R)


def y(v):
    return T + (Y1 - v) / (Y1 - Y0) * (H - T - B)


def evaluation_chart():
    parts = [(f'<svg width="{W}" height="{H}" viewBox="0 0 {W} {H}" xmlns="http://www.w3.org/2000/svg" '
              f'font-family="Avenir Next, Helvetica Neue, sans-serif">')]
    for v in (0.7, 0.8, 0.9, 1.0):
        parts.append(f'<line x1="{L}" x2="{W - R}" y1="{y(v):.1f}" y2="{y(v):.1f}" stroke="{GRID}" stroke-width="1"/>')
        parts.append(f'<text x="{L - 16}" y="{y(v) + 8:.1f}" text-anchor="end" font-size="22" fill="{MUTED}">{v:.1f}</text>')
    for s in (1, 5, 10, 15, 20, 24):
        parts.append(f'<text x="{x(s):.1f}" y="{H - 38}" text-anchor="middle" font-size="22" fill="{MUTED}">{s}</text>')
    parts.append(f'<text x="{(L + W - R) / 2:.1f}" y="{H - 4}" text-anchor="middle" font-size="20" fill="{MUTED}">step</text>')
    # train line
    pts = " ".join(f"{x(i + 1):.1f},{y(v):.1f}" for i, v in enumerate(train))
    parts.append(f'<polyline points="{pts}" fill="none" stroke="{S1}" stroke-width="3" stroke-linejoin="round" stroke-linecap="round"/>')
    # public line + markers
    ppts = " ".join(f"{x(s):.1f},{y(v):.1f}" for s, v in public.items())
    parts.append(f'<polyline points="{ppts}" fill="none" stroke="{S2}" stroke-width="3" stroke-linejoin="round" stroke-linecap="round"/>')
    for s, v in public.items():
        parts.append(f'<circle cx="{x(s):.1f}" cy="{y(v):.1f}" r="7" fill="{S2}" stroke="#fff" stroke-width="3"/>')
    parts.append(f'<circle cx="{x(24):.1f}" cy="{y(1.0):.1f}" r="7" fill="{S1}" stroke="#fff" stroke-width="3"/>')
    # end label
    parts.append(f'<text x="{x(24) + 18:.1f}" y="{y(1.0) + 8:.1f}" font-size="24" font-weight="600" fill="{INK}">1.000</text>')
    # annotations
    def note(step, v, to_v, lines):
        cx = x(step)
        parts.append(f'<line x1="{cx:.1f}" y1="{y(v) + 9:.1f}" x2="{cx:.1f}" y2="{y(to_v) - 26:.1f}" stroke="{MUTED}" stroke-width="1"/>')
        for k, line in enumerate(lines):
            weight = "600" if k == 0 else "400"
            fill = INK if k == 0 else MUTED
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
    rw, row, bar = 1080, 50, 22
    label_w, max_bar = 610, 380
    h = row * len(rules)
    parts = [(f'<svg width="{rw}" height="{h}" viewBox="0 0 {rw} {h}" xmlns="http://www.w3.org/2000/svg" '
              f'font-family="Avenir Next, Helvetica Neue, sans-serif">')]
    for i, (name, desc, n) in enumerate(rules):
        cy = i * row + row / 2
        parts.append(f'<text x="0" y="{cy - 3:.1f}" font-family="Menlo, monospace" font-size="20" fill="{INK}">{name}</text>')
        parts.append(f'<text x="0" y="{cy + 18:.1f}" font-size="16" fill="{MUTED}">{desc}</text>')
        w = max(6, n / 116 * max_bar)
        x0 = label_w
        # 4px rounded data-end, square at the baseline
        parts.append(f'<path d="M{x0},{cy - bar / 2:.1f} h{w - 4:.1f} a4,4 0 0 1 4,4 v{bar - 8} a4,4 0 0 1 -4,4 h-{w - 4:.1f} z" fill="{INK}"/>')
        parts.append(f'<text x="{x0 + w + 12:.1f}" y="{cy + 8:.1f}" font-size="22" font-weight="600" fill="{INK}">{n}</text>')
    parts.append(f'<line x1="{label_w}" x2="{label_w}" y1="0" y2="{h}" stroke="#9aa3b2" stroke-width="1"/>')
    parts.append("</svg>")
    return "\n".join(parts)


CSS = f"""
@page {{ size: 1920px 1080px; margin: 0; }}
* {{ box-sizing: border-box; }}
html, body {{ margin: 0; padding: 0; }}
body {{ font-family: "Avenir Next", "Helvetica Neue", Arial, sans-serif; color: {INK};
       -webkit-print-color-adjust: exact; print-color-adjust: exact; }}
.slide {{ width: 1920px; height: 1080px; position: relative; overflow: hidden; background: #fff;
          padding: 84px 110px 90px; break-after: page; page-break-after: always; }}
.slide:last-child {{ break-after: auto; page-break-after: auto; }}
.kicker {{ font-family: Menlo, monospace; font-size: 21px; letter-spacing: .14em; text-transform: uppercase;
           color: {RED}; margin: 0 0 18px; }}
h1 {{ font-size: 60px; font-weight: 600; line-height: 1.1; letter-spacing: -0.012em; margin: 0 0 44px; max-width: 1640px; }}
p, li {{ font-size: 30px; line-height: 1.38; }}
.muted {{ color: {MUTED}; }}
code, .mono {{ font-family: Menlo, monospace; font-size: .86em; }}
.footer {{ position: absolute; left: 110px; right: 110px; bottom: 36px; display: flex; justify-content: space-between;
           font-size: 19px; color: #8a93a3; }}
.cols {{ display: grid; gap: 40px; }}
.card {{ border: 1.5px solid #d8dde5; border-radius: 14px; padding: 36px 38px; background: #fff; }}
.card h3 {{ font-size: 38px; margin: 0 0 12px; font-weight: 600; }}
.card p {{ font-size: 28px; margin: 0; color: #24324a; line-height: 1.4; }}
.num {{ font-family: Menlo, monospace; font-size: 20px; color: {RED}; margin-bottom: 10px; }}
.strip {{ position: absolute; left: 110px; right: 110px; bottom: 100px; border-left: 6px solid {RED};
          padding: 6px 0 6px 26px; font-size: 27px; color: #24324a; }}
/* title slide */
.title {{ background: {INK}; color: #fff; padding: 120px 130px; }}
.title .kicker {{ color: #ff9aa8; }}
.title h1 {{ font-size: 118px; margin: 0 0 26px; letter-spacing: -0.02em; }}
.title .sub {{ font-size: 44px; color: #c9d3e3; margin: 0 0 86px; }}
.title .bar {{ position: absolute; left: 0; top: 0; bottom: 0; width: 22px; background: {RED}; }}
.stats {{ display: flex; gap: 70px; }}
.stat .v {{ font-size: 84px; font-weight: 600; line-height: 1; }}
.stat .l {{ font-size: 25px; color: #c9d3e3; margin-top: 12px; max-width: 360px; line-height: 1.35; }}
.team {{ position: absolute; left: 130px; bottom: 90px; font-size: 27px; color: #c9d3e3; }}
.team b {{ color: #fff; }}
/* architecture */
.flow {{ display: flex; align-items: stretch; gap: 0; }}
.box {{ flex: 1; border: 2px solid {INK}; border-radius: 14px; padding: 22px 20px; background: #fff; }}
.box h4 {{ margin: 0 0 10px; font-size: 27px; font-weight: 600; }}
.box p {{ margin: 0; font-size: 21px; line-height: 1.38; color: #24324a; }}
.box.llm {{ background: {INK}; color: #fff; }}
.box.llm p {{ color: #d5ddea; }}
.arrow {{ width: 46px; display: flex; align-items: center; justify-content: center; font-size: 36px; color: {MUTED}; }}
.perimeter {{ border: 2.5px dashed #9aa3b2; border-radius: 22px; padding: 56px 34px 34px; position: relative; }}
.perimeter .tag {{ position: absolute; top: -20px; left: 30px; background: #fff; padding: 0 14px; font-family: Menlo, monospace;
                   font-size: 21px; letter-spacing: .1em; text-transform: uppercase; color: {MUTED}; }}
.below {{ display: flex; gap: 0; margin-top: 18px; }}
.below > div {{ flex: 1; font-size: 20px; color: {MUTED}; text-align: center; }}
.chips {{ display: flex; gap: 22px; margin-top: 44px; align-items: center; }}
.chip {{ border-radius: 999px; padding: 12px 28px; font-size: 25px; font-weight: 600; border: 2px solid {INK}; }}
/* example */
.example {{ display: grid; grid-template-columns: 540px 1fr; gap: 80px; }}
.example img {{ height: 740px; width: auto; border: 1.5px solid #d8dde5; border-radius: 6px; box-shadow: 0 6px 24px rgba(11,37,69,.12); }}
.checks {{ list-style: none; margin: 0; padding: 0; }}
.checks li {{ display: grid; grid-template-columns: 54px 1fr; font-size: 26px; line-height: 1.35; padding: 13px 0;
              border-bottom: 1px solid {GRID}; }}
.checks .ok {{ color: {GREEN}; font-weight: 700; }}
.checks .bad {{ color: {RED}; font-weight: 700; }}
.checks .k {{ color: {MUTED}; font-size: 21px; display: block; }}
.verdict {{ margin-top: 30px; border-radius: 14px; padding: 24px 30px; background: #fbeff1; border: 2px solid {RED}; }}
.verdict .d {{ font-size: 36px; font-weight: 700; color: {RED}; }}
.verdict p {{ font-size: 24px; margin: 8px 0 0; color: #24324a; }}
/* tables */
table.t {{ border-collapse: collapse; width: 100%; }}
.t th {{ text-align: left; font-size: 22px; color: {MUTED}; font-weight: 600; padding: 0 18px 12px 0; border-bottom: 2px solid {INK}; }}
.t td {{ font-size: 25px; padding: 17px 18px 17px 0; border-bottom: 1px solid {GRID}; vertical-align: top; line-height: 1.33; }}
.t td.n {{ font-family: Menlo, monospace; font-size: 22px; white-space: nowrap; }}
.t td.k {{ font-weight: 600; }}
.tiles {{ display: grid; grid-template-columns: 1fr 1fr; gap: 26px; }}
.tile {{ border: 1.5px solid #d8dde5; border-radius: 14px; padding: 24px 28px; }}
.tile .v {{ font-size: 52px; font-weight: 600; line-height: 1.05; }}
.tile .l {{ font-size: 22px; color: #24324a; margin-top: 10px; line-height: 1.35; }}
.legend {{ display: flex; gap: 40px; font-size: 23px; margin: -18px 0 14px; color: #24324a; }}
.legend span::before {{ content: ""; display: inline-block; width: 30px; height: 4px; border-radius: 2px;
                        vertical-align: middle; margin-right: 12px; background: var(--c); }}
ul.plain {{ margin: 0; padding-left: 30px; }}
ul.plain li {{ font-size: 26px; margin-bottom: 16px; line-height: 1.38; }}
"""


def footer(n):
    return (f'<div class="footer"><span>AInovators · To Pay, or Not to Pay · Hack Apertus Basel 2026</span>'
            f'<span>{n} / 10</span></div>')


slides = []

slides.append("""
<section class="slide title">
  <div class="bar"></div>
  <p class="kicker">Hack Apertus Basel · Artificialy challenge</p>
  <h1>To pay, or not to pay</h1>
  <p class="sub">Apertus reads. Code verifies. Rules decide.</p>
  <div class="stats">
    <div class="stat"><div class="v">1.000</div><div class="l">on the 400 training invoices: every field, every decision</div></div>
    <div class="stat"><div class="v">1.000</div><div class="l">public leaderboard (v13)</div></div>
    <div class="stat"><div class="v">24</div><div class="l">measured steps from a 0.691 baseline</div></div>
  </div>
  <div class="team"><b>Team AInovators</b> &nbsp;·&nbsp; Andi Vehapi &nbsp;·&nbsp; Edin Grazhda &nbsp;·&nbsp; Gresa Muqaj</div>
</section>""")

slides.append(f"""
<section class="slide">
  <p class="kicker">Our approach</p>
  <h1>A language model reads well.<br>It should not decide alone.</h1>
  <div class="cols" style="grid-template-columns: 1fr 1fr 1fr;">
    <div class="card"><div class="num">01</div><h3>Apertus reads</h3>
      <p>Apertus v1.5 70B copies 15 fields exactly as printed, from the OCR text of one invoice, in German, French, Italian or English. It computes nothing.</p></div>
    <div class="card"><div class="num">02</div><h3>Code verifies</h3>
      <p>Every value is checked against something that cannot invent: the payment QR code, IBAN, reference and UID check digits, Elsinore's registry and payment history, and the invoice's own VAT arithmetic.</p></div>
    <div class="card"><div class="num">03</div><h3>Rules decide</h3>
      <p>12 named rules. Any rule that fires refuses the invoice, and its name is the reason. The system fails closed, and every decision can be explained to an accountant.</p></div>
  </div>
  <div class="strip">Why: given the page images, Apertus invented values and scored <b>0.228</b> on 40 invoices.
    Given OCR text it scored <b>0.744</b>, before any check.</div>
  {footer(2)}
</section>""")

slides.append(f"""
<section class="slide">
  <p class="kicker">Architecture</p>
  <h1>Everything runs inside the organisation.<br>One connection: the Apertus endpoint.</h1>
  <div class="perimeter">
    <span class="tag">On-premise / air-gapped</span>
    <div class="flow">
      <div class="box"><h4>Invoice PDF</h4><p>Scan, phone photo or digital PDF. 9 in 10 have no text layer.</p></div>
      <div class="arrow">→</div>
      <div class="box"><h4>Text + QR</h4><p>PaddleOCR, open PP-OCRv6 models, local. Payment QR code read by zxing-cpp.</p></div>
      <div class="arrow">→</div>
      <div class="box llm"><h4>Apertus v1.5 70B</h4><p>Copies 15 fields as printed, as JSON. One invoice per call, no tools.</p></div>
      <div class="arrow">→</div>
      <div class="box"><h4>Verify</h4><p>QR values win. Check digits. A second OCR look where a check fails.</p></div>
      <div class="arrow">→</div>
      <div class="box"><h4>Check</h4><p>Vendor registry, blacklist, payment history (SQLite). VAT arithmetic.</p></div>
      <div class="arrow">→</div>
      <div class="box"><h4>Decide</h4><p>12 rules → <b>pay</b> / <b>not_pay</b> with reasons, and a trace per invoice.</p></div>
    </div>
  </div>
  <div class="chips">
    <span style="font-size:25px;color:{MUTED};margin-right:6px;">Deployable as</span>
    <span class="chip">a) On-premise</span><span class="chip">b) Air-gapped</span><span class="chip">c) Sovereign Swiss cloud</span>
  </div>
  <p class="muted" style="font-size:24px;margin-top:30px;">Build time downloads packages, OCR models and Apertus weights. At runtime the only call leaves for
    <code>LLM_BASE_URL</code>: an Apertus server on your own GPUs or in a Swiss cloud.</p>
  {footer(3)}
</section>""")

slides.append(f"""
<section class="slide">
  <p class="kicker">One invoice, end to end</p>
  <h1 style="margin-bottom:34px;">Everything checks out, except the bank account.</h1>
  <div class="example">
    <img src="invoice-example.png" alt="Scanned invoice 00107 of Christen Management AG">
    <div>
      <ul class="checks">
        <li><span class="ok">✓</span><span>Christen Management AG, Zürich<span class="k">known vendor: name and address match the registry</span></span></li>
        <li><span class="ok">✓</span><span><span class="mono">CHE-014.506.955</span><span class="k">UID passes its mod-11 check digit</span></span></li>
        <li><span class="ok">✓</span><span>Invoice 00107, CHF 1,857.97<span class="k">total = QR code; net 1,718.75 + VAT 139.22 = total; not paid before</span></span></li>
        <li><span class="ok">✓</span><span><span class="mono">CH19 3176 8804 7954 8653 2</span><span class="k">IBAN passes mod-97</span></span></li>
        <li><span class="bad">✗</span><span>Registry holds <span class="mono">CH60 3176 8691 8928 6279 5</span><span class="k">same bank, different account</span></span></li>
      </ul>
      <div class="verdict"><div class="d">not_pay · <span class="mono" style="font-size:30px;">iban_not_vendors</span></div>
        <p>A genuine-looking invoice that diverts the payment to another account. The rule fires on 10 training invoices, and all 10 must be refused.</p></div>
    </div>
  </div>
  {footer(4)}
</section>""")

guards = [
    ("Copy, don't compute", "Values as printed, <code>null</code> if not printed. Code converts and calculates."),
    ("One invoice, nothing else", "No registry, no history, no other invoices, no tools. At most 12,000 characters."),
    ("Structured output", "Fixed JSON keys, validated with pydantic. A wrong type is dropped, never guessed."),
    ("Deterministic sources win", "Where the QR code holds a value, it replaces the model's reading."),
    ("Verifiable or empty", "IBAN mod-97, QR reference mod-10, RF mod-97, UID mod-11. Totals must be printed."),
    ("No silent filling", "Nothing is copied from the registry. 11 frauds use a UID one digit away from a real one."),
    ("Fail closed, and explain", "Any rule refuses the invoice. Its name is the reason in the trace."),
    ("Reproducible", "Answers cached by request hash, OCR by file hash, transcripts committed."),
]
gcards = "\n".join(f'<div class="card" style="padding:30px 30px;min-height:300px;"><div class="num">{i + 1:02d}</div><h3 style="font-size:30px;">{t}</h3>'
                   f'<p style="font-size:24px;">{d}</p></div>' for i, (t, d) in enumerate(guards))
slides.append(f"""
<section class="slide">
  <p class="kicker">Guardrails and context restriction</p>
  <h1>Apertus never guesses. Code never trusts.</h1>
  <div class="cols" style="grid-template-columns: repeat(4, 1fr); gap: 26px;">{gcards}</div>
  {footer(5)}
</section>""")

slides.append(f"""
<section class="slide">
  <p class="kicker">The decision</p>
  <h1>12 rules, found in the training data.<br>None of them refuses an invoice we should pay.</h1>
  <div style="display:grid;grid-template-columns:1080px 1fr;gap:70px;align-items:start;">
    <div>
      <p class="muted" style="font-size:22px;margin:0 0 14px;">How often each rule fires on the 400 training invoices</p>
      {rules_chart()}
    </div>
    <div style="padding-top:40px;">
      <div class="tile" style="margin-bottom:26px;"><div class="v">168 / 168</div><div class="l">invoices to pay are paid</div></div>
      <div class="tile" style="margin-bottom:26px;"><div class="v">232 / 232</div><div class="l">invoices to refuse are refused</div></div>
      <p style="font-size:24px;color:#24324a;">Each rule was designed on the true training fields first, then kept only if the full pipeline score rose.
        An invoice can fire several rules.</p>
    </div>
  </div>
  {footer(6)}
</section>""")

slides.append(f"""
<section class="slide">
  <p class="kicker">Evaluation procedure</p>
  <h1>24 measured steps, from 0.691 to 1.000.</h1>
  <div class="legend"><span style="--c:{S1}">Train, all 400 invoices (official scorer)</span><span style="--c:{S2}">Public leaderboard (Kaggle uploads)</span></div>
  {evaluation_chart()}
  <div class="cols" style="grid-template-columns: 1fr 1fr 1fr; gap: 40px; margin-top: 10px;">
    <p style="font-size:24px;margin:0;">Every change scored on all 400 training invoices before commit. The score is in the commit message.</p>
    <p style="font-size:24px;margin:0;">Kaggle only at milestones: 10 uploads. The leaderboard was a sanity check, not the target.</p>
    <p style="font-size:24px;margin:0;">The largest gain was the text, not the rules. Every step and every rejected idea is in <code>docs/experiments.md</code>.</p>
  </div>
  {footer(7)}
</section>""")

slides.append(f"""
<section class="slide">
  <p class="kicker">Trade-offs</p>
  <h1>What we measured, and what we left out.</h1>
  <table class="t">
    <tr><th style="width:22%">Choice</th><th style="width:36%">Measured</th><th>Decision</th></tr>
    <tr><td class="k">Images or text for Apertus</td><td class="n">0.228 → 0.744 (40 invoices)</td><td>OCR text. The images serve the OCR, the QR code and the second look.</td></tr>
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
  <h1>Runs on-prem today. Reproducible from a fresh clone.</h1>
  <div style="display:grid;grid-template-columns:1fr 1fr;gap:60px;">
    <div class="tiles">
      <div class="tile"><div class="v">≈ 8 s</div><div class="l">scanned invoice, PDF to decision (OCR on one GPU, Apertus 70B)</div></div>
      <div class="tile"><div class="v">0.77 s</div><div class="l">PaddleOCR per scan on one NVIDIA L40S, same submission as on the CPU</div></div>
      <div class="tile"><div class="v">2 × 80 GB</div><div class="l">GPUs hold Apertus 70B in bf16. The 8B fits in 18 GB.</div></div>
      <div class="tile"><div class="v">3 s</div><div class="l">QR codes, checks and rules for all 200 test invoices, from the cache</div></div>
    </div>
    <div>
      <table class="t">
        <tr><th>Fresh clone, no cache, fresh Apertus calls</th><th></th></tr>
        <tr><td>Decisions identical to the uploaded v13</td><td class="n">200 / 200</td></tr>
        <tr><td>Rows identical in every field</td><td class="n">199 / 200</td></tr>
        <tr><td>… after step 25 fixed the one field that varied</td><td class="n">200 / 200</td></tr>
        <tr><td>Time for <code>make run-test</code></td><td class="n">3.5 min</td></tr>
        <tr><td>Tests (<code>make test</code>)</td><td class="n">175 pass</td></tr>
      </table>
      <p style="font-size:23px;color:#24324a;margin-top:26px;">With the answer cache, a rerun writes the uploaded <code>submission.csv</code> byte for byte.
        PDF to CSV with no manual step: <code>make install</code>, <code>make run-test</code>.</p>
    </div>
  </div>
  {footer(9)}
</section>""")

slides.append(f"""
<section class="slide">
  <p class="kicker">Limits and next steps</p>
  <h1>What a train score of 1.000 does not tell you.</h1>
  <div style="display:grid;grid-template-columns:1fr 1fr;gap:80px;">
    <div><h3 style="font-size:32px;margin:0 0 22px;">Known limits</h3>
      <ul class="plain">
        <li>101 of 140 vendors have no IBAN in the registry: a fraudster's valid IBAN on their invoice would be paid. In the data, every changed IBAN fails its check digit (14 of 14).</li>
        <li>The rules come from 400 invoices. Generic signals do not help here: a name or address that differs from the registry appears on 31 and 24 invoices we must pay.</li>
        <li>A foreign VAT rate is held for a person to decide. All 77 training invoices from foreign vendors charge Swiss VAT.</li>
      </ul></div>
    <div><h3 style="font-size:32px;margin:0 0 22px;">Next</h3>
      <ul class="plain">
        <li>Hold the first payment to an IBAN Elsinore has never paid, until a person confirms it.</li>
        <li>A review queue for held invoices, ordered by reason, so people confirm each refusal and new patterns become rules.</li>
        <li>Serve Apertus 8B on own hardware: the same 400 decisions in 18 GB of GPU memory.</li>
      </ul></div>
  </div>
  <div class="strip" style="bottom:110px;">Code, report and experiment log:
    <span class="mono">github.com/andivehapi/ainovators-to-pay-or-not-to-pay</span></div>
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
