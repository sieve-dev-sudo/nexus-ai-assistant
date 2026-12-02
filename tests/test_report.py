"""
tests/test_report.py — PDF report content (LessonEngine.report_summary
and build_report_html). The HTML builder is pure Python, so these tests
don't need Qt; the Qt PDF writer itself is smoke-tested only when PyQt5
is importable.
"""
import pytest

from LessonCodePython.lesson_engine import LessonEngine, TOPIC_ORDER, TOPIC_TITLES


@pytest.fixture
def engine(tmp_path):
    """A LessonEngine whose progress/history files live in a temp dir."""
    return LessonEngine(progress_path=tmp_path / "progress.json",
                        quiz_history_path=tmp_path / "quiz_history.json")


def _add_attempt(engine, topic, score, total=3, ts="2026-11-18 22:30:12"):
    """Append one fake quiz attempt to the engine's history."""
    engine.quiz_history.append(
        {"timestamp": ts, "topic": topic, "score": score, "total": total})


def test_summary_empty(engine):
    s = engine.report_summary()
    assert s["done"] == 0
    assert s["total"] == len(TOPIC_ORDER)
    assert s["progress_pct"] == 0
    assert s["quizzes_taken"] == 0
    assert s["average_pct"] is None
    assert s["best_by_topic"] == {}


def test_summary_counts_and_best_score(engine):
    engine.progress = {"basic", "loop"}
    _add_attempt(engine, "loop", 1)
    _add_attempt(engine, "loop", 3)
    _add_attempt(engine, "basic", 2)
    s = engine.report_summary()
    assert s["done"] == 2
    assert s["progress_pct"] == round(2 / len(TOPIC_ORDER) * 100)
    assert s["quizzes_taken"] == 3
    assert s["average_pct"] == round((33 + 100 + 67) / 3)
    assert s["best_by_topic"] == {"loop": 100, "basic": 67}


def test_summary_ignores_unknown_progress_keys(engine):
    engine.progress = {"basic", "not_a_topic"}
    assert engine.report_summary()["done"] == 1


def test_summary_zero_total_attempt_does_not_crash(engine):
    _add_attempt(engine, "loop", 0, total=0)
    assert engine.report_summary()["average_pct"] == 0


def test_html_lists_every_topic_title(engine):
    out = engine.build_report_html()
    for key in TOPIC_ORDER:
        assert TOPIC_TITLES[key].replace("&", "&amp;") in out


def test_html_shows_version_and_author(engine):
    out = engine.build_report_html(version="1.2.0")
    assert "v1.2.0" in out
    assert "Mr. Siev E" in out


def test_html_empty_history_message(engine):
    assert "No quizzes taken yet" in engine.build_report_html()


def test_html_history_newest_first(engine):
    _add_attempt(engine, "basic", 3, ts="2026-11-10 09:00:00")
    _add_attempt(engine, "loop", 2, ts="2026-11-18 22:30:00")
    out = engine.build_report_html()
    assert out.index("2026-11-18 22:30") < out.index("2026-11-10 09:00")


def test_html_escapes_data_from_history_file(engine):
    """quiz_history.json is a file on disk: a tampered topic name must
    not inject markup into the report."""
    _add_attempt(engine, "<b>evil</b>", 1)
    out = engine.build_report_html()
    assert "<b>evil</b>" not in out
    assert "&lt;b&gt;evil&lt;/b&gt;" in out


def test_pdf_file_is_written(engine, tmp_path):
    """Smoke test for the Qt PDF writer (skipped when PyQt5 isn't installed)."""
    pytest.importorskip("PyQt5")
    import os
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PyQt5.QtWidgets import QApplication
    from ui.report_pdf import export_pdf

    app = QApplication.instance() or QApplication([])  # must exist for Qt painting
    assert app is not None
    _add_attempt(engine, "loop", 3)
    path = tmp_path / "report.pdf"
    assert export_pdf(engine.build_report_html("1.2.0"), str(path)) is True
    assert path.read_bytes()[:5] == b"%PDF-"


@pytest.mark.parametrize("quizzes", [0, 1, 6])
def test_quiz_history_always_starts_on_page_2(engine, quizzes):
    """Quiz History always starts on a new page, however short it is."""
    for _ in range(quizzes):
        _add_attempt(engine, "loop", 2)
    out = engine.build_report_html()
    assert out.count("page-break-before:always") == 1
    brk = out.index("page-break-before:always")
    assert out.index("Topic Progress") < brk < out.index("Quiz History")


def test_topic_table_has_one_row_per_topic(engine):
    """Topic Progress is a table: # / Topic / Status / Best quiz."""
    engine.progress = {"basic"}
    _add_attempt(engine, "basic", 3)
    out = engine.build_report_html()
    for heading in ("#", "Topic", "Status", "Best quiz"):
        assert f">{heading}</td>" in out
    assert out.count("&nbsp;Done&nbsp;") == 1
    assert out.count("&nbsp;To do&nbsp;") == len(TOPIC_ORDER) - 1
    assert "&nbsp;100%&nbsp;" in out


def test_header_has_no_solid_color_block(engine):
    """The old full-width blue header showed white seams in some PDF
    viewers; the header is now white with a thin accent line."""
    out = engine.build_report_html()
    header = out[:out.index("Topics done")]
    assert 'cellpadding="16"' not in header
    assert "Learning Report" in header


@pytest.mark.parametrize("quizzes", [0, 1, 4, 20])
def test_pdf_has_two_pages(engine, tmp_path, quizzes):
    """Page 1: header, summary, topic table. Page 2: Quiz History."""
    pytest.importorskip("PyQt5")
    import os
    import re
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PyQt5.QtWidgets import QApplication
    from ui.report_pdf import export_pdf

    app = QApplication.instance() or QApplication([])  # keep a reference
    assert app is not None
    for _ in range(quizzes):
        _add_attempt(engine, "loop", 2)
    path = tmp_path / "report.pdf"
    assert export_pdf(engine.build_report_html("1.3.1"), str(path))
    pages = len(re.findall(rb"/Type\s*/Page[^s]", path.read_bytes()))
    assert pages == 2


def test_header_lines_are_stacked(engine):
    """No side-by-side header columns: on Windows the right-hand column
    (date + version) was squeezed and cut off. Each header line is its
    own paragraph, top to bottom."""
    out = engine.build_report_html("1.3.1")
    header = out[:out.index("Topics done")]
    assert 'width="62%"' not in header and 'width="38%"' not in header
    order = [header.index(t) for t in
             ("PYTHON ASSISTANT", "Learning Report", "Generated", "v1.3.1")]
    assert order == sorted(order)


def test_header_without_version(engine):
    out = engine.build_report_html()
    header = out[:out.index("Topics done")]
    assert "Generated" in header and "&nbsp;·&nbsp;" not in header


def test_pdf_summary_uses_lessons_and_best_scores(engine):
    """PDF boxes match the app: quizzes per lesson (x/11) and the
    average of each lesson's best score."""
    _add_attempt(engine, "basic", 0)
    _add_attempt(engine, "basic", 3)
    out = engine.build_report_html()
    assert "Quizzes done" in out and ">1/11<" in out
    s = engine.report_summary()
    assert f">{s['best_average_pct']}%<" in out
