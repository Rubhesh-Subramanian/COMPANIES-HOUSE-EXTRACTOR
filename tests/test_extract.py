import json
from datetime import date
from pathlib import Path

import pytest

from ch_extract.evaluate import evaluate, field_correct
from ch_extract.extract import LLMExtractor, RegexExtractor, parse_amount
from ch_extract.ixbrl import ground_truth, visible_text

FIXTURE = Path(__file__).parent / "fixtures" / "sample_accounts.xhtml"
HTML = FIXTURE.read_text(encoding="utf-8")

TRUTH = {
    "company_name": "SHERWOOD WIDGETS LIMITED",
    "period_end": date(2026, 3, 31),
    "turnover": 1_850_000.0,
    "profit_loss": -42_000.0,
    "net_assets": 530_000.0,
    "cash": 310_000.0,
    "employees": 23,
}


class FakeClient:
    def __init__(self, *replies):
        self.replies = list(replies)
        self.prompts = []

    def complete(self, system, prompt):
        self.prompts.append(prompt)
        return self.replies.pop(0)


def test_ground_truth_applies_scale_sign_and_current_period():
    assert ground_truth(HTML) == TRUTH


def test_ground_truth_ignores_prior_year_and_dimensional_values():
    truth = ground_truth(HTML)
    assert truth["net_assets"] != 572_000.0  # prior year
    assert truth["cash"] == 310_000.0


def test_visible_text_hides_ixbrl_header():
    text = visible_text(HTML)
    assert "Turnover" in text and "1,850" in text
    assert "01234567" in text  # registered number is in the body
    assert "explicitMember" not in text and "EquityClassesDimension" not in text


def test_parse_amount_handles_brackets_and_commas():
    assert parse_amount("(1,234)") == -1234
    assert parse_amount("£ 5,000") == 5000


def test_regex_baseline_misses_thousands_scaling():
    pred = RegexExtractor().extract(visible_text(HTML))
    # The baseline reads "1,850" literally and ignores the £000 column heading,
    # which is exactly the failure an LLM extractor should fix.
    assert pred.turnover == 1850
    assert not field_correct("turnover", pred.turnover, TRUTH["turnover"])
    assert field_correct("employees", pred.employees, TRUTH["employees"])
    # It also grabs the "2026" column heading after "Profit and loss account"
    assert pred.profit_loss == 2026


def test_llm_extractor_parses_json():
    reply = json.dumps({**TRUTH, "period_end": "2026-03-31"})
    pred = LLMExtractor(FakeClient(f"Here you go:\n{reply}")).extract("text")
    assert pred.turnover == 1_850_000 and pred.period_end == date(2026, 3, 31)


def test_llm_extractor_repairs_invalid_output_once():
    bad = json.dumps({"employees": -3})  # fails validation (ge=0)
    good = json.dumps({"employees": 3})
    client = FakeClient(bad, good)
    extractor = LLMExtractor(client)
    assert extractor.extract("text").employees == 3
    assert extractor.repairs == 1
    assert "It was invalid" in client.prompts[1]


def test_llm_extractor_gives_up_after_one_repair():
    with pytest.raises(ValueError):
        LLMExtractor(FakeClient("no json", "still no json")).extract("text")


def test_field_scoring_rules():
    assert field_correct("company_name", "Sherwood Widgets Ltd.", "SHERWOOD WIDGETS LIMITED")
    assert field_correct("net_assets", 530_400, 530_000)        # within 0.5%
    assert not field_correct("net_assets", 572_000, 530_000)    # picked prior year
    assert field_correct("cash", 5, None) is None                # unlabelled, not scored


def test_evaluate_reports_per_field_accuracy(tmp_path):
    (tmp_path / "a.xhtml").write_text(HTML, encoding="utf-8")
    reply = json.dumps({**TRUTH, "period_end": "2026-03-31"})
    report = evaluate([tmp_path / "a.xhtml"], LLMExtractor(FakeClient(reply)))
    assert all(v == 1.0 for v in report["field_accuracy"].values())
    regex = evaluate([tmp_path / "a.xhtml"], RegexExtractor())
    assert regex["field_accuracy"]["turnover"] == 0.0
