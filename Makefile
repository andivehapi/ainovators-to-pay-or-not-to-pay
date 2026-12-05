.PHONY: help uv install download-data lint format test score ocr-paddle transcripts run-train run-test analyze compare-vat panel panel-build panel-dev
export PATH := $(HOME)/.local/bin:$(PATH)
COMPETITION ?= hackapertus-artificialy
GROUND_TRUTHS ?= data/train.csv
PREDICTIONS ?= train_submission.csv
ONLY_SUBMITTED ?= false
VAT_BASELINE ?= cache/results/train.jsonl

help: # list the commands
	@awk -F ':.*# ' '/^[a-z-]+:.*# /{printf "%-14s %s\n", $$1, $$2}' Makefile

uv: # install uv, unless it is there
	@command -v uv > /dev/null || curl -LsSf https://astral.sh/uv/install.sh | sh

install: uv # install the dependencies into .venv
	uv sync

download-data: # download the data of the competition from Kaggle into data/
	uv run kaggle competitions download $(COMPETITION) -p data
	uv run python -m zipfile -e data/$(COMPETITION).zip data
	rm data/$(COMPETITION).zip

lint: # check the code with ruff
	uv run ruff check

format: # format the code with ruff
	uv run ruff format

test: # run the tests of utils/, and yours if you add them to tests/
	uv run pytest tests

score: # score your train PREDICTIONS, against train's GROUND_TRUTHS; ONLY_SUBMITTED=true leaves out the invoices you did not predict
	uv run python -m utils.score "$(PREDICTIONS)" "$(GROUND_TRUTHS)" $(if $(filter true,$(ONLY_SUBMITTED)),--only-submitted)

ocr-paddle: # PaddleOCR transcripts of all scans into cache/ (own Python 3.12 environment; about 80 s per scan and worker on a laptop CPU, up to 4 GB each, WORKERS=3)
	uv run --no-project --python 3.12 --with-requirements ocr/requirements.txt python ocr/paddle_ocr.py --workers $(or $(WORKERS),3) data/train data/test

transcripts: # rebuild cache/ocr/ from the PaddleOCR boxes in cache/paddle/, without OCR
	uv run python ocr/paddle_ocr.py --no-ocr data/train data/test

run-train: # run the pipeline on train (LIMIT=40 for a quick try) and score it
	uv run python -m elsinore.run --split train $(if $(LIMIT),--limit $(LIMIT))
	$(MAKE) score ONLY_SUBMITTED=$(if $(LIMIT),true,false)

run-test: # run the pipeline on test and write submission.csv for Kaggle
	uv run python -m elsinore.run --split test

analyze: # which checks predict not_pay on train
	uv run python -m elsinore.analyze

compare-vat: # compare VAT decisions using a complete saved train run, with no model calls
	uv run python -m elsinore.vat_comparison --baseline "$(VAT_BASELINE)"

report: # build AInovators_Report.pdf from technical_report.md (needs pandoc and typst)
	pandoc technical_report.md --columns=2000 --template=docs/report/template.typ -o docs/report/report.typ
	typst compile docs/report/report.typ AInovators_Report.pdf
	rm docs/report/report.typ

panel-build: # build the invoice review panel (needs Node 20+)
	cd panel && npm ci && npm run build

panel: # serve the built panel and its read-only data API at http://127.0.0.1:8000
	uv run python -m elsinore.panel

panel-dev: # the data API for `cd panel && npm run dev` (Vite at http://127.0.0.1:5173)
	uv run python -m elsinore.panel
