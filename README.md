# Companies House Accounts Extractor

![CI](https://github.com/USERNAME/companies-house-extractor/actions/workflows/ci.yml/badge.svg)

Extracts key financial figures from UK company accounts with an LLM: turnover, profit or loss, net assets, cash and employee count. Accuracy is **scored automatically**, with no hand-labelling.

**Stack:** Python · Pydantic · BeautifulSoup/lxml · Anthropic / OpenAI APIs · pytest · GitHub Actions
**Data:** [Companies House bulk accounts](https://download.companieshouse.gov.uk/en_accountsdata.html), free daily downloads

## The idea
Most UK small-company accounts are filed as **iXBRL**: a human-readable document with machine-readable tags embedded in the same page. One file therefore gives two views:

| View | Used as |
|---|---|
| The visible page, as a person reads it | **Input** to the extractor |
| The hidden XBRL tags (`core:TurnoverRevenue`, `core:NetAssetsLiabilities`, …) | **Ground-truth labels** |

So I can measure an LLM extractor on hundreds of real filings field by field. It's the same task as extracting figures from scanned PDFs, private-company packs or due-diligence documents, where no tags exist.

## Where extraction goes wrong (and how this catches it)
Reading accounts is harder than it looks:
- **£000 columns:** "1,850" under a `£000` heading means £1,850,000
- **Brackets mean negative:** a loss of "(42)"
- **Two years side by side:** the extractor must take the current year, not the comparative
- **Headings that look like numbers:** "Profit and loss account … 2026"

The regex baseline fails on exactly these cases, and the tests pin each failure down. The LLM extractor is prompted for them, validated with Pydantic (types, `employees >= 0`, ISO dates), and given **one repair attempt**: if the output fails validation, the model sees its own reply plus the error and is asked to fix it.

## Scoring
- Numbers must be within 0.5% of the tagged value
- Company names are normalised (`Ltd` = `Limited`)
- Fields that aren't tagged in a filing aren't scored, rather than counted as wrong

The ground-truth parser applies iXBRL `scale` and `sign` attributes. It uses only **current-period, entity-level** contexts, ignoring prior-year and dimensional (share-class) values.

## Run it
```bash
pip install -e ".[dev,anthropic]"
python scripts/download_accounts.py Accounts_Bulk_Data-2026-12-01.zip --sample 200
python -m ch_extract.evaluate data/accounts --extractor regex
LLM_PROVIDER=anthropic ANTHROPIC_API_KEY=... python -m ch_extract.evaluate data/accounts --extractor llm
```
Each run prints field accuracy and writes per-file predictions and labels to `results/` for error analysis.

## Results
Add your numbers after the first run:

| Field | Regex baseline | LLM |
|---|---|---|
| turnover | | |
| profit_loss | | |
| net_assets | | |
| cash | | |
| employees | | |

## Tests
`pytest -q` runs on a synthetic iXBRL filing that mirrors the real structure. The tests cover scale, sign and context handling, hiding the XBRL header from the extractor, the baseline's known failures, JSON parsing, the validate-and-repair loop, and the scoring rules.

## What I'd do next
- Extend to scanned PDF accounts with OCR, and measure the accuracy drop against iXBRL
- Track cost and latency per filing alongside accuracy
- Use the labelled set to compare small and large models on cost against accuracy
