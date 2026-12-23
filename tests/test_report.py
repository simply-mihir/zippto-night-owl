"""The memo must stay on one page, and both PDFs must quote the published figures."""
import re

import pypdfium2
import pytest

from zippto import report_pdf


@pytest.fixture(scope="module")
def pages(tmp_path_factory, con):
    folder = tmp_path_factory.mktemp("pdf")
    report_pdf.main(folder)
    def read(name):
        with pypdfium2.PdfDocument(folder / name) as pdf:
            return [re.sub(r"\s+", " ", page.get_textpage().get_text_range()) for page in pdf]
    return read("cfo_memo.pdf"), read("zippto_report.pdf")


def test_memo_is_one_page_with_decision_three_pieces_of_evidence_and_risks(pages):
    memo = pages[0]
    assert len(memo) == 1
    for text in ("Decision.", "1. Free", "2. The store cost", "3. Fewer stores", "Risks"):
        assert text in memo[0]


def test_report_covers_every_requirement_and_quotes_the_answers(pages):
    report = " ".join(pages[1])
    for text in ("1. Data quality", "2. Unit economics", "3. The 12 questions", "4. Experiment readout", "5. Dashboard", "6. AI judgment", "7. Bonus",
                 "316,981", "32,123,771.74", "16.89%", "475.08", "80.31%", "21.52", "85.72%", "2.72%", "3,702", "102,224", "0.7467"):
        assert text in report
    assert all(f"Q{n}." in report for n in range(1, 13))
    assert "nan" not in report.lower().split()


def test_published_pdfs_include_decision_and_new_evidence():
    from zippto.pipeline import REPORT
    for name, phrases in [
        ("cfo_memo.pdf", ("Risks", "Fewer stores", "50% transfer", "2.19%")),
        ("zippto_report.pdf", ("13,847", "8,769", "3,302", "0.7467", "2.19%", "Codex", "Extra rider")),
    ]:
        with pypdfium2.PdfDocument(REPORT / name) as pdf:
            if name == "cfo_memo.pdf":
                assert len(pdf) == 1
            text = " ".join(page.get_textpage().get_text_range() for page in pdf)
            for phrase in phrases:
                assert phrase in re.sub(r"\s+", " ", text)
