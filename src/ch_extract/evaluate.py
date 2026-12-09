"""Score extractors field by field against iXBRL ground truth.

    python -m ch_extract.evaluate data/accounts/ --extractor regex
    python -m ch_extract.evaluate data/accounts/ --extractor llm
"""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path

from .extract import Extractor, LLMExtractor, RegexExtractor, default_llm_client
from .ixbrl import ground_truth, visible_text
from .schema import FIELDS, Accounts


def _norm_name(s: object) -> str:
    return " ".join(str(s).upper().replace("LTD", "LIMITED").replace(".", "").split())


def field_correct(field: str, predicted: object, truth: object, rel_tol: float = 0.005) -> bool | None:
    """None when there is no label to score against."""
    if truth is None:
        return None
    if predicted is None:
        return False
    if field == "company_name":
        return _norm_name(predicted) == _norm_name(truth)
    if isinstance(truth, (int, float)):
        return abs(float(predicted) - float(truth)) <= max(1.0, abs(float(truth)) * rel_tol)
    return predicted == truth


def evaluate(files: list[Path], extractor: Extractor) -> dict:
    per_field: dict[str, list[bool]] = defaultdict(list)
    rows = []
    for path in files:
        html = path.read_text(encoding="utf-8", errors="replace")
        truth = ground_truth(html)
        try:
            pred = extractor.extract(visible_text(html))
        except Exception as err:  # noqa: BLE001 - one bad file must not stop a batch run
            pred, error = Accounts(), str(err)
        else:
            error = None
        result = {"file": path.name, "error": error, "fields": {}}
        for f in FIELDS:
            ok = field_correct(f, getattr(pred, f), truth[f])
            if ok is not None:
                per_field[f].append(ok)
            result["fields"][f] = {"predicted": getattr(pred, f), "truth": truth[f], "correct": ok}
        rows.append(result)
    accuracy = {f: round(sum(v) / len(v), 3) for f, v in per_field.items() if v}
    labelled = {f: len(v) for f, v in per_field.items()}
    return {"extractor": extractor.name, "files": len(files), "field_accuracy": accuracy,
            "labelled_counts": labelled, "rows": rows}


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("folder", type=Path)
    p.add_argument("--extractor", choices=["regex", "llm"], default="regex")
    p.add_argument("--limit", type=int, default=50)
    p.add_argument("--out", type=Path, default=Path("results"))
    args = p.parse_args()

    files = sorted([*args.folder.glob("*.html"), *args.folder.glob("*.xhtml")])[: args.limit]
    extractor = RegexExtractor() if args.extractor == "regex" else LLMExtractor(default_llm_client())
    report = evaluate(files, extractor)
    args.out.mkdir(exist_ok=True)
    (args.out / f"{extractor.name}.json").write_text(json.dumps(report, indent=2, default=str))
    print(f"{extractor.name} on {report['files']} filings")
    for f in FIELDS:
        if f in report["field_accuracy"]:
            print(f"  {f:12s} {report['field_accuracy'][f]:.1%}  (n={report['labelled_counts'][f]})")


if __name__ == "__main__":
    main()
