"""
LessonCodePython/lesson_engine.py — 11 topics + Quiz mode
Order matters: more-specific keywords first to avoid wrong matches.
"""
import json
import csv
import html
import re
from datetime import datetime
from pathlib import Path
from typing import Optional, Set, List, Dict, Any, Pattern, Tuple

from LessonCodePython.theme import C

LESSONS_PATH = Path(__file__).resolve().parent / "lessons.json"
QUIZ_PATH = Path(__file__).resolve().parent / "quizzes.json"
PROGRESS_PATH = Path.home() / ".nexus_ai" / "progress.json"
QUIZ_HISTORY_PATH = Path.home() / ".nexus_ai" / "quiz_history.json"

# ── ordered list so specific topics match BEFORE generic ones ─────────
# Each entry: (tuple_of_keywords, topic_key)
TOPIC_KEYWORDS = [
    # ── specific first ──────────────────────────────────────────────
    (("data structure", "tuple", "set", "dictionary", "dictionaries",
      "dict", "key value", "hashmap", "data_structure"), "data_structures"),
    (("*args", "**kwargs", "kwargs", "lambda", "higher order",
      "map(", "filter(", "advanced function", "default param",
      "functions_advanced", "function advanced"), "functions_advanced"),
    (("file handling", "file_handling", "open(", "readline", "readlines",
      "writelines", "encoding", "file mode", "read file", "write file",
      "append file", "csv", "txt file", "file"), "file_handling"),
    (("class", "object", "inherit", "__init__", "self.",
      "polymor", "encapsul", "instance of", "override",
      "magic method", "__str__", "super()", "oop"), "oop"),
    # ── generic topics after ────────────────────────────────────────
    (("basic", "comment", "indentation", "hello world", "syntax",
      "python basic", "first program"), "basic"),
    (("variable", "data type", "int(", "float(", "bool", "none",
      "type conversion", "ប្រភេទ", "var", "assign"), "variables"),
    (("operator", "arithmetic", "math", "calculation", "modulo",
      "floor div", "bitwise"), "operators"),
    (("if", "else:", "elif", "condition", "conditional",
      "ternary", "លក្ខខណ្ឌ"), "conditional"),
    (("loop", "for", "while", "iterate", "range(",
      "break", "continue", "repeat"), "loop"),
    (("array", "list", "append", "pop(", "sort(", "index", "slice",
      "បញ្ជី", "remove(", "insert("), "array"),
    (("function", "def", "return", "parameter", "argument",
      "អនុគមន៍", "func"), "function"),
]

# Keywords that are word *stems*: they may be followed by any letters
# ("inherit" -> "inheritance", "bool" -> "boolean"). Every other English
# keyword must match as a whole word (an optional s/es/ed/ing ending is
# allowed), so "set" no longer matches "reset"/"offset"/"settings",
# "dict" no longer matches "predict", and "class" no longer matches
# "classic".
STEM_KEYWORDS = {
    "inherit", "polymor", "encapsul", "bool", "assign",
    "default param", "floor div",
}


def _keyword_pattern(kw: str) -> str:
    """Build the regex for one keyword, adding word boundaries on each
    side that starts/ends with a letter, digit, or underscore.

    Khmer keywords keep plain substring matching, because Khmer is
    written without spaces between words (so word boundaries don't
    apply). Keywords that start/end with symbols ("map(", "self.",
    "*args") only get a boundary on their word-character side."""
    if not kw.isascii():
        return re.escape(kw)
    left = r"(?<!\w)" if (kw[0].isalnum() or kw[0] == "_") else ""
    if kw[-1].isalnum() or kw[-1] == "_":
        right = "" if kw in STEM_KEYWORDS else r"(?:s|es|ed|ing)?(?!\w)"
    else:
        right = ""
    return left + re.escape(kw) + right


# Pre-compiled once at import time: one combined regex per topic,
# kept in the same specific-first order as TOPIC_KEYWORDS.
TOPIC_PATTERNS: List[Tuple[Pattern[str], str]] = [
    (re.compile("|".join(_keyword_pattern(kw) for kw in keywords)), topic)
    for keywords, topic in TOPIC_KEYWORDS
]

START_TRIGGERS = ("/start", "/help", "help", "menu", "start", "មុខងារ")
QUIZ_STOP_TRIGGERS = ("/stop", "stop", "/exit", "exit", "stop quiz", "បញ្ឈប់", "ឈប់")
PROGRESS_TRIGGERS = ("/progress", "progress")

# Fixed order for the progress checklist, independent of lessons.json's
# own key ordering (which starts with "/start").
TOPIC_ORDER = [
    "basic", "variables", "operators", "conditional", "loop", "array",
    "function", "data_structures", "functions_advanced", "file_handling", "oop",
]

# One name per topic, used EVERYWHERE: the /start menu, the progress
# checklist, quiz headers, the quiz topic list, the fallback list and
# the PDF report. Each lesson heading in lessons.json starts with
# "<icon> <title>" (a test checks this), so names never drift apart.
# The report uses the plain title (no emoji, so any font renders it).
TOPIC_TITLES = {
    "basic":              "Basic Python",
    "variables":          "Variables & Data Types",
    "operators":          "Operators",
    "conditional":        "Conditional",
    "loop":               "Loop",
    "array":              "Array",
    "function":           "Function",
    "data_structures":    "Data Structures",
    "functions_advanced": "Functions Advanced",
    "file_handling":      "File Handling",
    "oop":                "OOP",
}

TOPIC_ICONS = {
    "basic":              "🔰",
    "variables":          "📦",
    "operators":          "🔢",
    "conditional":        "🔀",
    "loop":               "🔁",
    "array":              "📋",
    "function":           "⚙️",
    "data_structures":    "🗂",
    "functions_advanced": "🔧",
    "file_handling":      "📁",
    "oop":                "🏛",
}


# Words that show the quiz list: "/quiz list" (plain "/quiz" does too).
QUIZ_LIST_WORDS = ("list", "topics", "menu", "?", "បញ្ជី")

# Font for the numbers in the /progress stat boxes. Consolas (on every
# Windows) has a "1" with a flat base, which reads clearly in "1/11";
# the others are fallbacks with the same style of digits.
STAT_FONT = "Consolas, 'Cascadia Mono', 'Courier New', monospace"

# "/quiz = បញ្ជី Quiz" kept in one piece in the /progress tip: Qt would
# otherwise break the line right after "/" in a narrow window. A word
# joiner (U+2060) after "/" and non-breaking spaces hold it together.
QUIZ_TIP = "/\u2060quiz&nbsp;=&nbsp;បញ្ជី&nbsp;Quiz"


def topic_title(key: str) -> str:
    """Plain title (no emoji) for a topic; used by the PDF report."""
    return TOPIC_TITLES.get(key, key)


def topic_label(key: str) -> str:
    """Chat display name for a topic: icon + title, e.g. "🔁 Loop"."""
    icon = TOPIC_ICONS.get(key)
    title = topic_title(key)
    return f"{icon} {title}" if icon else title


def _normalize_name(text: str) -> str:
    """Lower-case and turn spaces/hyphens into "_", so "Data Structures",
    "data-structures" and "data_structures" all compare equal."""
    text = text.strip().lower().strip(" .!?។")
    return re.sub(r"[\s\-]+", "_", text)


# Colors used by the PDF report (light, print-friendly palette that
# matches the app's blue accent).
_R = {
    "accent":   "#2563eb",
    "accent_d": "#1d4ed8",
    "yellow":   "#ffd343",
    "text":     "#16161f",
    "muted":    "#6b6b85",
    "line":     "#e2e2ec",
    "row_alt":  "#f7f7fb",
    "track":    "#e5e7f0",
    "green":    "#059669",
    "green_bg": "#d1fae5",
    "amber":    "#b45309",
    "amber_bg": "#fef3c7",
    "red":      "#b91c1c",
    "red_bg":   "#fee2e2",
    "grey_bg":  "#ededf3",
    "empty_bg": "#eef3ff",
}


def _score_colors(pct: int) -> Tuple[str, str]:
    """Return (text, background) badge colors for a quiz percentage."""
    if pct >= 80:
        return _R["green"], _R["green_bg"]
    if pct >= 50:
        return _R["amber"], _R["amber_bg"]
    return _R["red"], _R["red_bg"]


def _badge(text: str, fg: str, bg: str) -> str:
    """A small colored pill, built as a one-cell table (Qt's rich-text
    engine ignores padding on inline <span> elements)."""
    return (f'<table cellspacing="0" cellpadding="1" style="background-color:{bg};">'
            f'<tr><td style="color:{fg}; font-weight:600; font-size:8.5pt; '
            f'white-space:nowrap;">'
            f'&nbsp;{text}&nbsp;</td></tr></table>')


class LessonEngine:
    """Public entry point for Lesson mode: routes chat messages to a topic lesson, a quiz question/answer, or a progress report."""
    def __init__(self, path: Path = LESSONS_PATH, quiz_path: Path = QUIZ_PATH,
                 progress_path: Path = PROGRESS_PATH,
                 quiz_history_path: Path = QUIZ_HISTORY_PATH) -> None:
        """Load lesson/quiz content and any previously saved progress from disk."""
        self.lessons: Dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
        self.quizzes: Dict[str, Any] = (
            json.loads(quiz_path.read_text(encoding="utf-8"))
            if quiz_path.exists() else {}
        )
        self._quiz_state: Optional[Dict[str, Any]] = None  # {"topic","index","score","total"}
        self.progress_path = progress_path
        self.progress: Set[str] = self._load_progress()
        self.quiz_history_path = quiz_history_path
        self.quiz_history: List[Dict[str, Any]] = self._load_quiz_history()

    def _load_progress(self) -> Set[str]:
        """Read the saved set of completed topics from disk, or start empty if there's no file yet."""
        try:
            if self.progress_path.exists():
                data = json.loads(self.progress_path.read_text(encoding="utf-8"))
                return set(data.get("completed", []))
        except (OSError, ValueError):
            pass
        return set()

    def _save_progress(self) -> None:
        """Persist the current set of completed topics to disk (best-effort — never raises)."""
        try:
            self.progress_path.parent.mkdir(parents=True, exist_ok=True)
            self.progress_path.write_text(
                json.dumps({"completed": sorted(self.progress)},
                           ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        except OSError:
            pass  # progress is a nice-to-have — never crash the app over it

    def _mark_completed(self, topic: str) -> None:
        """Record a topic as viewed/completed and persist it, if not already recorded."""
        if topic not in self.progress:
            self.progress.add(topic)
            self._save_progress()

    def reset_progress(self) -> None:
        """Public: clear ALL learning data (used by the sidebar's
        'Reset Progress' button): studied lessons, quiz history and any
        quiz in progress. Quiz history used to be kept, so /progress and
        the PDF report still showed old scores after a reset."""
        self.progress = set()
        self.quiz_history = []
        self._quiz_state = None
        self._save_progress()
        self._save_quiz_history()

    def _load_quiz_history(self) -> List[Dict[str, Any]]:
        """Read past completed-quiz records from disk, or start empty."""
        try:
            if self.quiz_history_path.exists():
                data = json.loads(self.quiz_history_path.read_text(encoding="utf-8"))
                # Keep only attempts for real lessons, so old or unknown
                # entries (e.g. from a removed quiz) don't skew the stats.
                return [a for a in data.get("attempts", [])
                        if isinstance(a, dict) and a.get("topic") in TOPIC_ORDER]
        except (OSError, ValueError):
            pass
        return []

    def _save_quiz_history(self) -> None:
        """Persist quiz_history to disk (best-effort — never raises)."""
        try:
            self.quiz_history_path.parent.mkdir(parents=True, exist_ok=True)
            self.quiz_history_path.write_text(
                json.dumps({"attempts": self.quiz_history}, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        except OSError:
            pass

    def _record_quiz_attempt(self, topic: str, score: int, total: int) -> None:
        """Append one completed-quiz result and persist it."""
        self.quiz_history.append({
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "topic": topic,
            "score": score,
            "total": total,
        })
        self._save_quiz_history()

    def export_report(self, filepath: str) -> bool:
        """Write a CSV report combining the progress checklist and the
        full quiz-attempt history. Returns True on success."""
        try:
            with open(filepath, "w", newline="", encoding="utf-8") as f:
                writer = csv.writer(f)
                writer.writerow(["=== Progress ==="])
                writer.writerow(["Topic", "Completed"])
                for key in TOPIC_ORDER:
                    writer.writerow([key, "Yes" if key in self.progress else "No"])

                writer.writerow([])
                writer.writerow(["=== Quiz History ==="])
                writer.writerow(["Timestamp", "Topic", "Score", "Total", "Percent"])
                for attempt in self.quiz_history:
                    total = attempt["total"]
                    pct = round(attempt["score"] / total * 100) if total else 0
                    writer.writerow([
                        attempt["timestamp"], attempt["topic"],
                        attempt["score"], total, f"{pct}%",
                    ])
            return True
        except OSError:
            return False

    # ── PDF report ──────────────────────────────────────────────────
    @staticmethod
    def _attempt_pct(attempt: Dict[str, Any]) -> int:
        """Percentage score of one quiz attempt (0 if total is 0/missing)."""
        total = attempt.get("total") or 0
        return round(attempt.get("score", 0) / total * 100) if total else 0

    def report_summary(self) -> Dict[str, Any]:
        """Numbers shown at the top of the PDF report: progress counts,
        quiz count, average score, and each topic's best quiz score."""
        done = len(self.progress & set(TOPIC_ORDER))
        total = len(TOPIC_ORDER)
        percents = [self._attempt_pct(a) for a in self.quiz_history]
        best: Dict[str, int] = {}
        for attempt in self.quiz_history:
            topic = str(attempt.get("topic", ""))
            best[topic] = max(best.get(topic, 0), self._attempt_pct(attempt))
        # Per lesson, like "lessons done": how many lessons' quizzes were
        # taken (retakes count once), and the average of their BEST
        # scores, i.e. the same numbers as the "best quiz" column.
        best_scores = [best[k] for k in TOPIC_ORDER if k in best]
        return {
            "done": done,
            "total": total,
            "progress_pct": round(done / total * 100) if total else 0,
            "quizzes_taken": len(self.quiz_history),          # every attempt
            "average_pct": round(sum(percents) / len(percents)) if percents else None,
            "best_by_topic": best,
            "quiz_topics_done": len(best_scores),             # lessons with a quiz
            "best_average_pct": (round(sum(best_scores) / len(best_scores))
                                 if best_scores else None),
        }

    def build_report_html(self, version: str = "", author: str = "Mr. Siev E") -> str:
        """Build the learning report as HTML for Qt's rich-text engine
        (QTextDocument), which the UI then prints to a PDF file.

        Kept Qt-free on purpose so it stays unit-testable. Uses only the
        HTML/CSS subset QTextDocument supports: tables for layout,
        background colors and font styles (no flexbox, no border-radius).

        Design notes:
        - White header with a thin accent line, and only light fills
          elsewhere. Large solid-color blocks showed thin white seams in
          some PDF viewers (they draw the page in tiles).
        - Topic Progress and Quiz History are real tables with the same
          style (light header row, thin row dividers), so the data reads
          like a table: # / Topic / Status / Best quiz.
        - Page 1: header, summary and the full topic table. Page 2:
          Quiz History (always), so the two tables never share a page."""
        s = self.report_summary()
        now = datetime.now().strftime("%d %b %Y, %H:%M")  # short month: fits on one line
        avg = f"{s['best_average_pct']}%" if s["best_average_pct"] is not None else "–"
        pct = s["progress_pct"]
        nowrap = "white-space:nowrap;"
        muted, line, text = _R["muted"], _R["line"], _R["text"]
        dash = f'<span style="color:{muted};">–</span>'

        def stat(label: str, value: str) -> str:
            """One summary box: small label on top, big value under it."""
            return (f'<td width="25%" style="background-color:{_R["row_alt"]};">'
                    f'<p style="font-size:8pt; color:{muted}; margin:0; {nowrap}">{label}</p>'
                    f'<p style="font-size:16pt; font-weight:700; color:{_R["accent_d"]}; '
                    f'margin:0;">{value}</p></td>')

        def section(title: str, note: str, new_page: bool = False) -> str:
            """Section heading: bold title left, muted note right."""
            brk = " page-break-before:always;" if new_page else ""
            return (f'<table width="100%" cellspacing="0" cellpadding="0" '
                    f'style="margin-top:12px; margin-bottom:5px;{brk}"><tr>'
                    f'<td style="font-size:12pt; font-weight:700; color:{text};">{title}</td>'
                    f'<td align="right" style="font-size:8.5pt; color:{muted}; {nowrap}">'
                    f'{note}</td></tr></table>')

        # Shared table style for both data tables.
        th = (f'background-color:{_R["empty_bg"]}; color:{_R["accent_d"]}; '
              f'font-size:8pt; font-weight:700; {nowrap} '
              f'border-bottom:1px solid {_R["accent"]};')
        td = f'border-bottom:1px solid {line}; font-size:9pt;'

        def table(headers: List[Tuple[str, str, str]], rows: List[str]) -> str:
            """A data table: headers are (title, width, align)."""
            head = "".join(f'<td width="{w}" align="{a}" style="{th}">{t}</td>'
                           for t, w, a in headers)
            return (f'<table width="100%" cellspacing="0" cellpadding="4" '
                    f'style="border-collapse:collapse;">'
                    f'<thead><tr>{head}</tr></thead>' + "".join(rows) + "</table>")

        # ── Topic Progress table ─────────────────────────────────────
        topic_rows = []
        for num, key in enumerate(TOPIC_ORDER, start=1):
            done = key in self.progress
            status = (_badge("Done", _R["green"], _R["green_bg"]) if done
                      else _badge("To do", muted, _R["grey_bg"]))
            best = s["best_by_topic"].get(key)
            if best is None:
                best_cell = dash
            else:
                fg, bg = _score_colors(best)
                best_cell = _badge(f"{best}%", fg, bg)
            name_color = text if done else muted
            topic_rows.append(
                f'<tr><td align="center" valign="middle" style="{td} color:{muted}; {nowrap}">{num}</td>'
                f'<td valign="middle" style="{td} color:{name_color}; font-weight:600;">'
                f'{html.escape(TOPIC_TITLES.get(key, key))}</td>'
                f'<td align="center" valign="middle" style="{td}">{status}</td>'
                f'<td align="center" valign="middle" style="{td}">{best_cell}</td></tr>')
        topic_table = table([("#", "8%", "center"), ("Topic", "52%", "left"),
                             ("Status", "20%", "center"), ("Best quiz", "20%", "center")],
                            topic_rows)

        # ── Quiz History table ───────────────────────────────────────
        if self.quiz_history:
            quiz_rows = []
            for a in reversed(self.quiz_history):  # newest first
                p = self._attempt_pct(a)
                fg, bg = _score_colors(p)
                quiz_rows.append(
                    f'<tr><td valign="middle" style="{td} color:{muted}; {nowrap}">'
                    f'{html.escape(str(a.get("timestamp", ""))[:16])}</td>'
                    f'<td valign="middle" style="{td} font-weight:600;">'
                    f'{html.escape(topic_title(str(a.get("topic", ""))))}</td>'
                    f'<td align="center" valign="middle" style="{td} {nowrap}">'
                    f'{a.get("score", 0)} / {a.get("total", 0)}</td>'
                    f'<td align="center" valign="middle" style="{td}">{_badge(f"{p}%", fg, bg)}</td></tr>')
            quiz_block = table([("Date", "28%", "left"), ("Topic", "40%", "left"),
                                ("Score", "14%", "center"), ("Result", "18%", "center")],
                               quiz_rows)
            n = len(self.quiz_history)
            quiz_note = f"{n} attempt" + ("s" if n != 1 else "")
        else:
            quiz_block = (
                f'<table width="100%" cellspacing="0" cellpadding="12" '
                f'style="background-color:{_R["row_alt"]};"><tr><td align="center">'
                f'<p style="font-size:10pt; font-weight:700; color:{_R["accent_d"]}; '
                f'margin:0;">No quizzes taken yet</p>'
                f'<p style="font-size:9pt; color:{muted}; margin:0;">'
                f'Type <b style="color:{text};">/quiz list</b> in the app '
                f'to test yourself. Your results will appear here.</p>'
                f'</td></tr></table>')
            quiz_note = "0 attempts"

        # Progress bar: a thin 2-cell table, filled cell width = progress %.
        filled = (f'<td width="{pct}%" style="background-color:{_R["accent"]}; '
                  f'font-size:3pt;">&nbsp;</td>' if pct > 0 else "")
        empty = (f'<td style="background-color:{_R["track"]}; font-size:3pt;">&nbsp;</td>'
                 if pct < 100 else "")
        ver = f"v{html.escape(version)}" if version else ""
        ver_html = f' &nbsp;·&nbsp; <b style="color:{text};">{ver}</b>' if ver else ""

        return f"""
<html><body style="font-family:'Segoe UI','Helvetica Neue',Arial,sans-serif;
                   font-size:10pt; color:{text};">

<!-- Header lines are stacked, not in two side-by-side columns: on
     Windows the fonts come out larger, and the right-hand column
     (date + version) got squeezed and cut off. -->
<p style="font-size:8.5pt; color:{_R['accent']}; font-weight:700; margin:0;">
  NEXUS AI &nbsp;:&nbsp; PYTHON ASSISTANT</p>
<p style="font-size:22pt; color:{text}; font-weight:700; margin:0;">
  Learning Report</p>
<p style="font-size:8.5pt; color:{muted}; margin:0;">
  Generated {now}{ver_html}</p>
<table width="100%" cellspacing="0" cellpadding="0" style="margin-top:8px;"><tr>
  <td style="background-color:{_R['accent']}; font-size:1.5pt;">&nbsp;</td></tr></table>

<table width="100%" cellspacing="6" cellpadding="6" style="margin-top:6px;"><tr>
  {stat("Topics done", f"{s['done']}/{s['total']}")}
  {stat("Progress", f"{pct}%")}
  {stat("Quizzes done", f"{s['quiz_topics_done']}/{s['total']}")}
  {stat("Average score", avg)}
</tr></table>
<table width="100%" cellspacing="0" cellpadding="0" style="margin-top:4px;">
  <tr>{filled}{empty}</tr></table>

{section("Topic Progress", f"{s['done']} of {s['total']} completed")}
{topic_table}

{section("Quiz History", quiz_note, new_page=True)}
{quiz_block}

<table width="100%" cellspacing="0" cellpadding="0" style="margin-top:12px;"><tr>
  <td style="background-color:{line}; font-size:1pt;">&nbsp;</td></tr></table>
<table width="100%" cellspacing="0" cellpadding="0" style="margin-top:6px;"><tr>
  <td style="font-size:8pt; color:{muted};">
    <b style="color:{_R['accent_d']};">Nexus AI</b> &nbsp;·&nbsp; 100% offline Python tutor</td>
  <td align="right" style="font-size:8pt; color:{muted};">
    Developed by {html.escape(author)}</td>
</tr></table>
</body></html>"""

    def progress_rows(self) -> List[Dict[str, Any]]:
        """One entry per lesson, in TOPIC_ORDER: its number, key, chat
        label, whether it's been studied, and its best quiz % (or None).
        The /progress card is drawn from this list."""
        best = self.report_summary()["best_by_topic"]
        return [{"num": num, "key": key, "label": topic_label(key),
                 "done": key in self.progress, "best": best.get(key)}
                for num, key in enumerate(TOPIC_ORDER, start=1)]

    def _show_progress(self) -> str:
        """Build the /progress card as Qt rich text (HTML), using the
        current theme's colors so it reads well in dark and light mode:
        a header with the overall %, a progress bar, three stat boxes,
        one row per lesson (status, name, best quiz score) and a short
        tip line."""
        c = C  # current theme palette (dark or light)
        s = self.report_summary()
        done, total, pct = s["done"], s["total"], s["progress_pct"]
        green, amber, red = c["accent_green"], "#f59e0b", "#ef4444"
        muted, text, border = c["text_secondary"], c["text_primary"], c["border"]

        def score_html(value: Optional[int]) -> str:
            if value is None:
                return f'<span style="color:{muted};">–</span>'
            color = green if value >= 80 else amber if value >= 50 else red
            return f'<b style="color:{color};">{value}%</b>'

        # Progress bar: two table cells whose widths add up to 100%.
        fill = max(pct, 0)
        bar_cells = ""
        if fill > 0:
            bar_cells += f'<td width="{fill}%" bgcolor="{green}" style="font-size:4pt;">&nbsp;</td>'
        if fill < 100:
            bar_cells += f'<td width="{100 - fill}%" bgcolor="{border}" style="font-size:4pt;">&nbsp;</td>'
        bar = (f'<table width="100%" cellspacing="0" cellpadding="0">'
               f'<tr>{bar_cells}</tr></table>')

        def stat(value: str, label: str) -> str:
            # Number and label are separate paragraphs, and the number has
            # its own font: in one paragraph, Windows drew the digits with
            # the font of the label next to them, so a Khmer label gave
            # "1/11" a different look from "2/11" beside a Latin label.
            return (f'<td align="center" width="33%" bgcolor="{c["bg_main"]}" style="padding:8px;">'
                    f'<p style="margin:0; font-family:{STAT_FONT}; font-size:16pt; '
                    f'font-weight:400; color:{text};">{value}</p>'
                    f'<p style="margin:0; color:{muted};">{label}</p></td>')

        avg = s["best_average_pct"]
        stats = ('<table width="100%" cellspacing="8" cellpadding="0" style="margin-top:6px;"><tr>'
                 + stat(f"{done}/{total}", "មេរៀនរៀនរួច")
                 + stat(f'{s["quiz_topics_done"]}/{total}', "Quiz បានធ្វើ")
                 + stat(f"{avg}%" if avg is not None else "–", "ពិន្ទុមធ្យមសរុប")
                 + "</tr></table>")

        rows = []
        for row in self.progress_rows():
            mark = (f'<span style="color:{green};">✔</span>' if row["done"]
                    else f'<span style="color:{muted};">○</span>')
            name_color = text if row["done"] else muted
            rows.append(
                f'<tr>'
                f'<td width="28" style="padding:5px 4px;">{mark}</td>'
                f'<td width="28" align="right" style="padding:5px 6px; color:{muted};">{row["num"]}.</td>'
                f'<td style="padding:5px 4px; color:{name_color};">'
                f'{html.escape(row["label"])}</td>'
                f'<td align="right" style="padding:5px 4px;">{score_html(row["best"])}</td>'
                f'</tr>')
        # Headings in their own table: a long heading spanning the narrow
        # ✔ and number columns made Qt widen them and shift every row.
        headings = (f'<table width="100%" cellspacing="0" cellpadding="0"><tr>'
                    f'<td style="padding:4px; color:{muted};"><b>មេរៀនមានដូចខាងក្រោម៖</b></td>'
                    f'<td align="right" style="padding:4px; color:{muted};"><b>ចំនួនភាគរយនៃការតេស្ត</b></td>'
                    f'</tr></table>')
        table = (headings + '<table width="100%" cellspacing="0" cellpadding="0">'
                 + "".join(rows) + "</table>")

        # Congratulate once every lesson is done (no "next lesson" line).
        done_all = (f'<p style="margin-top:10px; color:{green};"><b>🎉 អបអរសាទរ! អ្នករៀនចប់មេរៀនទាំង '
                    f'{total} ហើយ។</b> សាកធ្វើ /quiz ដើម្បីពិនិត្យចំណេះដឹង។</p>'
                    if done == total else "")

        tips = (f'<p style="margin-top:10px; color:{muted};">👉 វាយឈ្មោះ ឬចុចមេរៀននៅ Sidebar '
                f'ដើម្បីរៀន និងធ្វើតេស្ត {QUIZ_TIP}</p>')

        return (f'<p style="font-size:14pt;"><b>📊 របាយការណ៍នៃការសិក្សា</b>'
                f'&nbsp;&nbsp;<b style="color:{green};">{pct}%</b></p>'
                + bar + stats + table + done_all + tips)

    def get_response(self, user_input: str) -> str:
        """Route one chat message to a quiz answer, a quiz start, a progress report, a lesson lookup, or the fallback message."""
        text = user_input.strip()
        lower = text.lower()

        # An active quiz takes priority — the next message is an answer,
        # not a new lesson lookup.
        quiz_arg = self._quiz_command_arg(text)

        if self._quiz_state is not None:
            if lower in QUIZ_STOP_TRIGGERS:
                state = self._quiz_state
                self._quiz_state = None
                return (f"🛑 បញ្ឈប់ Quiz {topic_label(state['topic'])}។ "
                        f"ពិន្ទុ: {state['score']}/{state['index']}")
            # "/progress" mid-quiz shows progress and keeps the quiz going.
            if lower == "/progress":
                return (self._show_progress()
                        + f'<p>📝 Quiz {html.escape(topic_label(self._quiz_state["topic"]))} '
                          f'នៅបន្ត: សូមឆ្លើយ A, B, C ឬ D (ឬ /stop)</p>')
            # "/quiz <topic>" mid-quiz switches to that quiz instead of
            # being treated as an invalid answer.
            if quiz_arg is None or not text.startswith("/"):
                return self._handle_quiz_answer(text)

        if quiz_arg is not None:
            return self._start_quiz(quiz_arg)

        if lower in PROGRESS_TRIGGERS:
            return self._show_progress()

        if lower in START_TRIGGERS:
            return self._render(self.lessons["/start"])

        # Exact name match: the key ("data_structures"), the key with
        # spaces ("data structures") or the displayed title ("Basic Python").
        key = self._resolve_name(text, self.lessons)
        if key is not None:
            self._mark_completed(key)
            return self._render(self.lessons[key])

        # Keyword match: the topic whose matched keyword is the longest
        # wins, so a short everyday word like "for" or "if" can't beat a
        # real topic word ("Explain functions for beginners" is about
        # functions, not loops). Ties go to the earlier, more specific
        # topic in TOPIC_KEYWORDS.
        topic = self._match_topic(lower)
        if topic is not None:
            self._mark_completed(topic)
            return self._render(self.lessons[topic])

        return self._fallback(user_input)

    def _match_topic(self, lower: str) -> Optional[str]:
        """Return the best-matching lesson topic for the text, or None."""
        best_topic: Optional[str] = None
        best_len = 0
        for pattern, topic in TOPIC_PATTERNS:
            if topic not in self.lessons:
                continue
            longest = max((len(m.group(0)) for m in pattern.finditer(lower)),
                          default=0)
            if longest > best_len:  # strict ">" keeps the earlier topic on a tie
                best_topic, best_len = topic, longest
        return best_topic

    @staticmethod
    def _resolve_name(text: str, available: Dict[str, Any]) -> Optional[str]:
        """Exact topic name -> key: accepts the key ("file_handling"), the
        key written with spaces or hyphens ("file handling"), or the
        displayed title with or without its icon ("🔰 Basic Python")."""
        name = _normalize_name(text)
        if name in available and name != "/start":
            return name
        for key in TOPIC_ORDER:
            if key in available and name in (
                    _normalize_name(TOPIC_TITLES[key]),
                    _normalize_name(topic_label(key))):
                return key
        return None

    # ── Quiz mode ───────────────────────────────────────────────────
    @staticmethod
    def _quiz_command_arg(text: str) -> Optional[str]:
        """If the message is a quiz command, return what follows it
        ("" for a bare "/quiz"); otherwise None. Accepts "/quiz loop",
        "/quiz5", "quiz loop" and "quiz me on loops"."""
        lower = text.lower()
        if lower.startswith("/quiz"):
            return text[5:].strip()
        if lower == "quiz" or lower.startswith("quiz "):
            return text[4:].strip()
        return None

    def _resolve_quiz_topic(self, arg: str) -> Optional[str]:
        """Turn whatever the user typed after /quiz into a quiz key.

        Tries, in order: a number from the progress list ("5"), an exact
        name (key, key with spaces, or title), then the same keyword
        matching lessons use ("loops", "for loop", "classes")."""
        name = _normalize_name(arg)
        if name.isdigit():
            num = int(name)
            if 1 <= num <= len(TOPIC_ORDER) and TOPIC_ORDER[num - 1] in self.quizzes:
                return TOPIC_ORDER[num - 1]
            return None
        key = self._resolve_name(arg, self.quizzes)
        if key is not None:
            return key
        topic = self._match_topic(arg.lower())
        return topic if topic in self.quizzes else None

    def _quiz_menu(self) -> str:
        """Numbered list of quiz topics, in the same order and with the
        same names as the progress checklist."""
        return "\n".join(f"  {num}. {topic_label(key)}"
                         for num, key in enumerate(TOPIC_ORDER, start=1)
                         if key in self.quizzes)

    def _start_quiz(self, arg: str) -> str:
        """"/quiz <lesson>" starts that lesson's quiz. Plain "/quiz" or
        "/quiz list" shows the numbered list of lesson quizzes."""
        if not arg or _normalize_name(arg) in QUIZ_LIST_WORDS:
            return (f"📝 Quiz តាមមេរៀន: វាយ /quiz និងលេខ ឬឈ្មោះមេរៀន\n\n"
                    f"{self._quiz_menu()}\n\n"
                    f"ឧទាហរណ៍: /quiz 5 ឬ /quiz loop")
        topic = self._resolve_quiz_topic(arg)
        if topic is None:
            return (f"❌ គ្មាន Quiz សម្រាប់ '{arg[:40]}' ទេ។ "
                    f"សូមជ្រើសរើសពីបញ្ជីនេះ:\n\n{self._quiz_menu()}\n\n"
                    f"ឧទាហរណ៍: /quiz 5 ឬ /quiz loop")
        self._quiz_state = {"topic": topic, "questions": list(self.quizzes[topic]),
                            "index": 0, "score": 0,
                            "total": len(self.quizzes[topic])}
        return self._present_question()

    def cancel_quiz(self) -> Optional[Dict[str, Any]]:
        """End the quiz in progress without saving it (used by Clear
        Chat). Returns a copy of its state so Undo can bring it back,
        or None if no quiz was running."""
        state = self._quiz_state
        self._quiz_state = None
        return dict(state) if state is not None else None

    def restore_quiz(self, state: Optional[Dict[str, Any]]) -> None:
        """Bring back a quiz ended by cancel_quiz() (Undo Clear Chat)."""
        if state is not None:
            self._quiz_state = dict(state)

    def _present_question(self) -> str:
        """Format the current quiz question with its lettered answer options."""
        state = self._quiz_state
        assert state is not None  # only called while a quiz is active
        q = state["questions"][state["index"]]
        options_text = "\n".join(
            f"  {chr(65 + i)}. {opt}" for i, opt in enumerate(q["options"])
        )
        return (f"📝 Quiz: {topic_label(state['topic'])} "
                f"(សំណួរ {state['index'] + 1}/{state['total']})\n\n"
                f"{q['question']}\n\n{options_text}\n\n"
                f"សូមឆ្លើយ A, B, C ឬ D (វាយ /stop ដើម្បីបញ្ឈប់)")

    def _handle_quiz_answer(self, text: str) -> str:
        """Score the given answer against the current quiz question, then advance to the next question or finish the quiz."""
        state = self._quiz_state
        assert state is not None  # only called while a quiz is active
        q = state["questions"][state["index"]]
        answer = text.strip().upper()
        letters = tuple(chr(65 + i) for i in range(len(q["options"])))
        # Only a single option letter counts as an answer. Anything else
        # (a typo like "E", or a whole sentence) asks the same question
        # again instead of silently counting it as wrong.
        if answer not in letters:
            return (f"⚠️ សូមឆ្លើយតែអក្សរ {', '.join(letters)} ប៉ុណ្ណោះ "
                    f"(វាយ /stop ដើម្បីបញ្ឈប់)\n\n{self._present_question()}")
        chosen = ord(answer) - 65

        if chosen == q["answer"]:
            state["score"] += 1
            feedback = "✅ ត្រឹមត្រូវ!"
        else:
            correct_letter = chr(65 + q["answer"])
            feedback = (f"❌ មិនត្រឹមត្រូវ។ ចម្លើយត្រឹមត្រូវ: "
                        f"{correct_letter}. {q['options'][q['answer']]}")
        explain = q.get("explain", "")
        state["index"] += 1

        if state["index"] >= state["total"]:
            score, total = state["score"], state["total"]
            self._record_quiz_attempt(state["topic"], score, total)
            self._quiz_state = None
            return (f"{feedback}\n{explain}\n\n"
                    f"🎉 Quiz {topic_label(state['topic'])} បញ្ចប់! "
                    f"ពិន្ទុ: {score}/{total}")

        return f"{feedback}\n{explain}\n\n{self._present_question()}"

    @staticmethod
    def _render(entry: Any) -> str:
        """Format a lesson entry's theory text plus its runnable example, if any."""
        if isinstance(entry, dict):
            theory = entry.get("theory", "")
            example = entry.get("example", "")
            return f"{theory}\n\n📝 ឧទាហរណ៍ (Example):\n\n```python\n{example}\n```"
        return entry

    def _fallback(self, user_input: str) -> str:
        """Response used when the input matches no command, topic, or keyword."""
        topics = [k for k in TOPIC_ORDER if k in self.lessons]
        listing = "\n".join(f"  {num}. {topic_label(k)}"
                            for num, k in enumerate(topics, start=1))
        return (
            f'🤔 ខ្ញុំមិនយល់អំពីអ្វីដែលអ្នកសរសេរ: "{user_input[:60]}"\n\n'
            f"💡 Topics ({len(topics)}):\n\n{listing}\n\n"
            f"👉 វាយ /start ដើម្បីមើល menu ពេញ"
        )
