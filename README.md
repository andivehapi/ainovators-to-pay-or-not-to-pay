# Hack Apertus Basel — Challenge Partner: Artificialy

**Team AInovators**: Andi Vehapi, Edin Grazhda, Gresa Muqaj

**Result:** 1.000 on the 400 training invoices (every field, every decision) and 1.000 on the
public leaderboard (submission v14).
[Technical report](AInovators_Report.pdf) ·
[pitch deck](AInovators_Pitch.pdf) ·
[demo video, 1 min 55 s](https://github.com/andivehapi/ainovators-to-pay-or-not-to-pay/releases/download/demo/AInovators_demo.mp4) ·
[experiment log](docs/experiments.md) ·
[architecture](docs/architecture.md)

Template repository for [Hack Apertus](https://hackapertus.ch/) submissions.
Every project keeps the same layout, so organizers and judges find the same
things in the same place.

Submissions must use the v1.5 Apertus model family.
The submission must comply with the [HackApertus T&C](https://hackapertus.ch/terms-and-conditions) and the [model and challenge requirements](https://hackapertus.notion.site/basel-challenges-model-requirements)

## AInovators: how to reproduce our submission

**Pipeline** (`src/elsinore/`): PDF → its text layer, or PaddleOCR (open PP-OCRv6 models) of every
page of a scan, with Tesseract for a footer pass and a second look at failing IBANs/UIDs → the
payment QR code (zxing-cpp) → **Apertus v1.5 70B** (Keera gateway) copies the fields as printed →
code converts and checks them (QR values, check digits, Elsinore's records) → `pay` / `not_pay` by
the rules in `src/elsinore/decide.py`, each with its reason.

**Requirements:** `make`, `curl`, [uv](https://docs.astral.sh/uv/) (installed by `make install`),
and Tesseract 5 with German, French, Italian and English:

| System | Tesseract |
| --- | --- |
| Debian, Ubuntu | `sudo apt install tesseract-ocr tesseract-ocr-deu tesseract-ocr-fra tesseract-ocr-ita` |
| macOS | `brew install tesseract`, then put `deu`, `fra`, `ita` from [tessdata_fast](https://github.com/tesseract-ocr/tessdata_fast) into `$(brew --prefix)/share/tessdata` |

The OCR results are committed: `cache/ocr/` holds the transcript of each of the 540 scans, the
Tesseract readings of the footer pass and the second look, and the payment QR code of each of the
600 PDFs, and `cache/paddle/` holds PaddleOCR's raw
word boxes. A rerun therefore reads exactly our text. For a scan without a transcript the pipeline
falls back to Tesseract, so run `make ocr-paddle` first for new scans.

**PaddleOCR for new scans** (optional, not needed for the competition data): `make ocr-paddle` OCRs
every scan in `data/train` and `data/test` that has no result in `cache/paddle/` yet. PaddlePaddle has
no wheels for Python 3.14, so uv runs it in its own Python 3.12 environment (PaddlePaddle 3.3.1,
PaddleOCR 3.8.0, see `ocr/requirements.txt`); the models are downloaded on first use. On a laptop CPU
(Apple M3 Pro) a scan takes about 80 seconds per worker, and each worker needs up to 4 GB of memory,
so 3 workers fit in 18 GB. `make transcripts` rebuilds the transcripts from the stored word boxes in
seconds.

On an NVIDIA GPU, install `paddlepaddle-gpu==3.3.1` from PaddlePaddle's CUDA 12.6 index
(`https://www.paddlepaddle.org.cn/packages/stable/cu126/`) instead of `paddlepaddle`, and run
`python ocr/paddle_ocr.py --device gpu:0 data/train data/test`. On one NVIDIA L40S a scan took
0.77 s (median of the 182 test scans) with 6.9 GB of GPU memory per worker, and the pipeline wrote
the same `submission.csv` from that text.

**Steps:**

```shell
make install
cp .env.example .env     # then set LLM_API_KEY (the Keera gateway key)
make download-data       # needs a Kaggle token in ~/.kaggle/access_token, see below
make test                # 182 tests; after download-data, because 11 of them read data/elsinore.sqlite
make run-test            # writes submission.csv (the file we submit to Kaggle)
make run-train           # writes train_submission.csv and scores it against data/train.csv
```

`make run-test` takes 3.5 to about 10 minutes with fresh model calls. Apertus's answers are cached
in `cache/llm/` (local, not committed), so a second run on the same machine takes seconds and gives
the identical file.

If `LLM_API_KEY` is missing or wrong, or the endpoint cannot be reached, every model call fails
after its retries and the run still finishes: it fails closed, so each invoice is written as
`not_pay` with empty fields (reason `processing_failed` in `cache/results/test.jsonl`, the errors
in the log) and `submission.csv` is overwritten. `git checkout submission.csv` restores our file.

**Reproducibility, measured** (5 Dec 2026, commit `36192a2`, a fresh clone with fresh Apertus
calls, 3.5 minutes): the test decisions were identical to v13, the upload at that time, on 200 of 200 invoices,
and 199 of 200 rows were identical in every field (Apertus on the shared gateway is not fully
deterministic even at temperature 0). The one field that differed led to a guard in `17d0f55`;
replayed through it, the same answers give v13 byte for byte. The uploaded file is now v14
(`74b9335`): v13 with the issue date and due date of one invoice corrected (step 26 of the
[experiment log](docs/experiments.md)). With the answer cache,
`make run-test` writes the uploaded `submission.csv` byte for byte and `make run-train` scores
1.000. An earlier fresh-clone run (4 Dec, `88abe3c`) matched on 200 of 200 decisions and 197 of
200 rows.

## 🎯 The Challenge

**To Pay, or Not to Pay, that is the question.**

Elsinore Research AG, a fictional company in Basel, receives invoices from its vendors in
German, French, Italian and English, as PDFs, scans and phone photos. Some of them must not
be paid. Your system reads each invoice and answers two questions:

1. **What does it say?** Return the fields a payment needs, as structured data.
2. **Do we pay it?** Answer `pay` or `not_pay`.

You receive 400 invoices with their answers, 200 without, and the company's records. Your
answers for the 200 go to Kaggle as one CSV file, and the leaderboard ranks them by how well
you read times how well you decide.

| Where | What you find there |
| --- | --- |
| [The competition on Kaggle](https://www.kaggle.com/competitions/hackapertus-artificialy) | The story, the data, the format of a submission, how it is scored, the rules and the leaderboard |
| [challenge_description.md](challenge_description.md) | The deliverables, and what we judge beyond the leaderboard |
| [discord](https://discord.com/channels/1496448433265840189/1576926102708949062) | The Artificialy's challenge discord. |

## 🔧 Resources & Tools

Check our resources & tools page for detailed information:
[Resources & Tools](https://hackapertus.notion.site/basel-resources-tools)

| Models           | URL                                      |
|------------------|------------------------------------------|
| Apertus v1.5 8B  | [huggingface.co/swiss-ai/Apertus-v1.5-8B](https://huggingface.co/swiss-ai/Apertus-v1.5-8B)  |
| Apertus v1.5 70B | [huggingface.co/swiss-ai/Apertus-v1.5-70B](https://huggingface.co/swiss-ai/Apertus-v1.5-70B) |

## The structure

Keep the files and directories as shown below — don't rename or move them.

| Path | What it is |
| --- | --- |
| `README.md` | The submission requirements |
| `technical_report.md` | The deeper write-up: architecture, evaluation, limitations |
| `challenge_description.md` | Complete Challenge description incl. deliverables |
| `LICENSE` | Apache-2.0 |
| `src/` | Your code |
| `utils/` | What we give you to start from: the model of an extraction and the scoring code |
| `tests/` | The tests of `utils/`, which `make test` runs |
| `pyproject.toml`, `uv.lock` | The Python environment, managed with [uv](https://docs.astral.sh/uv/) |
| `Makefile` | The commands; `make help` lists them |
| `data/` | The data of the competition, on your machine only: Git ignores it |

## Environment

- Include instructions for running the project in your technical report.
- Use the following environment variables:
```
LLM_NAME — name and version of the model
LLM_BASE_URL — endpoint base URL
LLM_API_KEY — your API key
```

## 📦 Submission Requirements & Deliverables

The submission must:
1. follow the template repo and include all prerequisite files and definitions
2. run end-to-end when judges try to run it

### Git repo (URL)
- Create your repo from this template (**Use this template**).
- Keep the layout as it is: don't rename or move its files.
- Set the repo to PUBLIC (Settings --> Collaborators --> Manage Visibility)
- Submit the URL of YOUR Git repo.

### Technical Report (pdf)
- Update [technical_report.md](technical_report.md) in this repository with all the details for your submission.
- Upload a pdf of your technical report to the root of the repo, named as `TeamName_Report.pdf`.
- Format: pdf, max. 6 pages w/o references
- Submit the pdf of the technical report.

### Demo video (URL)
- Max. 2 min demo video of your prototype
- Add the link to the **Demo** field at the top of [technical_report.md](technical_report.md)
- Submit the URL of the video.

### Pitch deck (pdf)
- Max. 10 slides

## Getting started

You need `make` and `curl`, which most machines have. If yours does not:

| System | How to get them |
| --- | --- |
| Debian, Ubuntu | `sudo apt install make curl` |
| macOS | `xcode-select --install` |
| Windows | Work inside [WSL](https://learn.microsoft.com/en-us/windows/wsl/install), then as on Ubuntu |

1. Click **Use this template** to create your own repository, and clone it.
2. Run `make install`. It installs [uv](https://docs.astral.sh/uv/) if you do not have it,
   then the environment into `.venv`. Add what you need with `uv add <package>`.
3. Join [the competition on Kaggle](https://www.kaggle.com/competitions/hackapertus-artificialy) and accept its rules. Then run `make download-data`, which
   downloads the data into `data/`. It needs [your Kaggle API token](#your-kaggle-api-token);
   without one, download the data from the competition's Data tab and unzip it into `data/`.
4. Write your code in `src/`. A module or a package you put there, and `utils`, can be
   imported from anywhere in the environment.
5. Score your answers on train with `make score`, then submit the ones for test on Kaggle.

### Your Kaggle API token

`make download-data` downloads the data with Kaggle's command line tool, which acts as your
Kaggle account and so needs a token of yours.

1. Open <https://www.kaggle.com/settings/api> and click **Generate New Token**, under
   **API**. Copy the token Kaggle shows.
2. Save it in the file the tool reads:

   ```shell
   mkdir -p ~/.kaggle
   echo "<your token>" > ~/.kaggle/access_token
   chmod 600 ~/.kaggle/access_token
   ```

   To keep it out of a file, set it in the terminal you work in instead:
   `export KAGGLE_API_TOKEN="<your token>"`.
3. Run `make download-data`.

The token is a password to your account: keep it out of your repository. If the download
answers `403 Forbidden`, your account has not joined the competition and accepted its rules.

## 🧰 Utilities

`utils/` holds the code Kaggle scores a submission with, so that you start from the model
of an answer instead of writing it, and measure yourself before you submit.

| Module | What it holds |
| --- | --- |
| `constants.py` | The columns of a submission, the values of a currency, a country and a decision, the fields that are scored and their weights |
| `models.py` | `InvoiceExtraction`, the model of an extraction, a prediction, a ground truth and the scores |
| `metric.py` | How a submission is read and scored |
| `score.py` | The command behind `make score` |
| `logging_setup.py` | `setup_logger`, the logging of a run: to the console, and to a file when you give it a directory |


### The model of an extraction

`InvoiceExtraction` is the extraction as a Pydantic model, with the fields and the types the
scoring reads.

```python
import pandas as pd

from utils.models import InvoiceExtraction

# What to ask the model for, as a JSON Schema.
schema = InvoiceExtraction.model_json_schema()

# Read an answer of the model; a value of the wrong type raises a ValidationError.
extraction = InvoiceExtraction.model_validate_json('{"number": "00015", "total": 204.31}')

# Write the rows of a submission. pandas doubles the quotes of the JSON for you.
row = {"id": "doc-0123456789ab", "extraction": extraction.model_dump_json(), "disposition": "pay"}
pd.DataFrame([row]).to_csv("submission.csv", index=False)
```

### Your scores on train

Kaggle returns one number per submission. On train you have the answers, so you can see
the two scores that number is made of.

```shell
make score PREDICTIONS=train_submission.csv
```

`train_submission.csv` is a file of your own, with the columns of `submission.csv` and your
predictions for invoices of train. Every invoice of train is scored, and one the file does
not hold scores 0. To score only the invoices the file holds, and so keep a part of train
aside, add `ONLY_SUBMITTED=true`. The command logs the extraction score, the
classification score and their product, and warns of the rows it
could not read. To see each value it could not read, run it with `-v`:
`uv run python -m utils.score -v train_submission.csv data/train.csv`.

## VAT comparison

The pipeline compares the extracted subtotal and gross total with an explicitly
printed VAT amount, using decimal arithmetic and a one-cent tolerance. It supports
German, French, Italian and English VAT labels, including mixed-rate breakdowns
whose printed bases add up to the subtotal. A clear mismatch adds the payment
refusal reason `vat_total_mismatch`. Missing or ambiguous VAT evidence, incomplete
breakdowns, discounts and rounding adjustments leave the check unknown.

The separate `vat_amounts_ok` check compares each printed rate with its tax amount.
It is diagnostic only: OCR can turn `8.1%` into `81%`. These checks validate printed
arithmetic; they do not validate a rate against tax legislation. The extraction
schema and extracted amounts are unchanged.

To compare VAT decisions with a **complete saved training run**, without new model
calls or OCR, run:

```shell
make compare-vat VAT_BASELINE=cache/results/train.jsonl
```

Keep a copy of the pre-VAT JSONL to measure the before/after effect on subsequent
runs. The command requires `data/train.csv`, the training PDFs and the existing
`cache/ocr/*.txt` transcripts. It rejects missing or duplicate invoice IDs and
incomplete baseline predictions. Outputs stay in ignored
`cache/vat-evaluation/comparison/`: `summary.json` with official scores and input
hashes, `details.jsonl` with per-invoice evidence and changed decisions, and
`candidate.csv`. The comparison preserves saved extractions and existing refusals;
it does not overwrite `submission.csv` or the baseline.

Measured on 4 December 2026 using the frozen
`cache/vat-evaluation/baseline/train.jsonl` (400 invoices):

| Metric | Baseline | With VAT check |
| --- | ---: | ---: |
| Weighted extraction | 0.905173 | 0.905173 |
| Balanced decision accuracy | 0.864327 | 0.872947 |
| Official local score | 0.782365 | 0.790169 |

Four decisions were corrected and none regressed. The balance check covered 117
invoices: 112 passed, five failed (one was already refused), and 283 were unknown.
These are paired training results, not a held-out or Kaggle result. The frozen
baseline SHA-256 is
`b73ef677ad0186f7c53dbdadc9eb2173ee195485b26399717c8ab8448357ce9a`.
The exported candidate was also checked through `python -m utils.score`.

These figures are relative to that frozen baseline, which is local and not committed. They are
not the result of the submission: on `main` the same check is step 8 of the
[experiment log](docs/experiments.md) (train 0.834 to 0.842), and the submitted pipeline scores
1.000 on train.

## Invoice review panel

A local, read-only view of the pipeline's saved decisions: an overview of why invoices were
refused, the invoice list with each refusal reason, and every invoice's 12 decision rules next to
the original PDF. It reads `cache/results/<split>.jsonl` exactly as `make run-test` and
`make run-train` wrote them, makes no model calls and changes nothing, so it always shows the
decisions in `submission.csv` once `make run-test` has run. Its CSV export is that same output.

```shell
make panel-build   # once, and after every change in panel/ (needs Node 20+)
make panel         # then open http://127.0.0.1:8000
```

Create an account on first use. Accounts and sessions live in `cache/panel-auth.sqlite3`
(passwords as scrypt hashes), and the server binds to localhost. For UI work, run `make panel-dev`
and `cd panel && npm run dev`, then open <http://127.0.0.1:5173>.

## License

All Hack Apertus projects are open-sourced. Please check our Terms & Conditions for specific licensing details (6. What you build is open source): https://hackapertus.ch/terms-and-conditions

## Support

### FAQ
💡 https://hackapertus.ch/faq

### Contact

💬 In case you have questions, join the conversation on Discord. Alternatively, send an email to “hello@hackapertus.ch”.
