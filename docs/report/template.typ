// Pandoc template for AInovators_Report.pdf: `make report` (needs pandoc and typst).
#let ink = rgb("#0b2545")
#let accent = rgb("#c8102e")
#set document(title: "Technical report: team AInovators")
#set page(
  paper: "a4",
  margin: (x: 1.8cm, top: 1.6cm, bottom: 1.7cm),
  footer: context {
    set text(font: "Avenir Next", size: 7.5pt, fill: luma(110))
    [AInovators · To Pay, or Not to Pay · Hack Apertus Basel 2026]
    h(1fr)
    counter(page).display("1 / 1", both: true)
  },
)
#set text(font: "Charter", size: 10pt, lang: "en")
#set par(justify: true, leading: 0.55em, spacing: 0.75em)
#show raw: set text(font: "Menlo", size: 0.86em)
#show raw.where(block: true): it => block(fill: luma(245), inset: 7pt, radius: 3pt, width: 100%, text(size: 7.6pt, it))
#show heading: set text(font: "Avenir Next", weight: "semibold", fill: ink)
#show heading.where(level: 1): it => block(below: 0.7em, {
  text(18pt, it.body)
  v(-0.35em)
  line(length: 100%, stroke: 1.4pt + accent)
})
#show heading.where(level: 2): it => block(above: 1.05em, below: 0.5em, text(11.5pt, it.body))
#show heading.where(level: 3): it => block(above: 0.85em, below: 0.4em, text(9.8pt, it.body))
#set table(
  stroke: (x, y) => if y == 0 { (bottom: 0.7pt + luma(80)) } else { (bottom: 0.3pt + luma(210)) },
  inset: (x: 4pt, y: 2.6pt),
)
#show table: set text(size: 8.2pt)
#show table: set align(left + horizon)
#show table: set par(justify: false)
#show table.cell.where(y: 0): set text(weight: "bold")
#show figure: set block(above: 0.5em, below: 0.75em, breakable: true)
#show link: set text(fill: ink)
#set list(indent: 0.3em, spacing: 0.55em)
#set enum(indent: 0.3em, spacing: 0.55em)

$body$
