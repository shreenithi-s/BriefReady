import os
import re
from datetime import datetime, timezone
from functools import lru_cache
from io import BytesIO
from pathlib import Path
from threading import Lock
from unicodedata import bidirectional, category, normalize
from xml.sax.saxutils import escape

import reportlab
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont, TTFError
from reportlab.platypus import Paragraph, SimpleDocTemplate

from app.brief_schemas import BriefDocument, BriefEntry


CHARCOAL = HexColor("#232820")
OLIVE = HexColor("#4C5938")
MUTED = HexColor("#5A6255")
RULE = HexColor("#CDD3C4")
OLIVE_TINT = HexColor("#F0F3EB")
MARGIN = 54
REGULAR_FONT = "BriefReadyText"
BOLD_FONT = "BriefReadyTextBold"
RENDER_LOCK = Lock()

PROVENANCE = {
    "client_evidence": "Client evidence",
    "analysis_candidate": "Analysis candidate",
    "blueprint_plan": "Blueprint planning item",
}
REQUIREMENT_SECTIONS = {
    "confirmed": "Confirmed requirements",
    "unclear": "Unclear requirements",
    "missing": "Missing decisions",
    "conflicting": "Conflicting requirements",
    "pending_review": "Requirements pending review",
}


class UnsupportedPdfText(ValueError):
    def __init__(self, codepoints: set[int]):
        self.codepoints = sorted(codepoints)[:6]
        super().__init__("The selected PDF fonts cannot safely render all document text.")


def pdf_filename(title: str) -> str:
    ascii_title = normalize("NFKD", title).encode("ascii", errors="ignore").decode("ascii")
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_title.lower()).strip("-")[:72].rstrip("-")
    return f"briefready-{slug or 'project'}.pdf"


@lru_cache(maxsize=1)
def _pdf_fonts() -> frozenset[int]:
    bundled = Path(reportlab.__file__).resolve().parent / "fonts"
    windows = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
    windows_candidates = ((windows / "arial.ttf", windows / "arialbd.ttf"),) if os.name == "nt" else ()
    regular = os.getenv("BRIEFREADY_PDF_FONT_REGULAR", "").strip()
    bold = os.getenv("BRIEFREADY_PDF_FONT_BOLD", "").strip()

    if bool(regular) != bool(bold):
        raise RuntimeError("Configure both PDF font paths.")

    configured = ((Path(regular), Path(bold)),) if regular else ()

    candidates = (
        *windows_candidates,
        (
            Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
            Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
        ),
        (bundled / "Vera.ttf", bundled / "VeraBd.ttf"),
    )
    if configured:
        candidates = configured

    for regular_path, bold_path in candidates:
        if not regular_path.is_file() or not bold_path.is_file():
            continue
        try:
            fonts = (TTFont(REGULAR_FONT, str(regular_path)), TTFont(BOLD_FONT, str(bold_path)))
            # Exclude restricted, no-subsetting, and bitmap-only embedding flags.
            if any(int.from_bytes(font.face.get_table("OS/2")[8:10], "big") & 0x0302 for font in fonts):
                continue
        except (OSError, TTFError):
            continue
        glyphs = [set(code for code, glyph in font.face.charToGlyph.items() if glyph) for font in fonts]
        for font in fonts:
            pdfmetrics.registerFont(font)
        return frozenset(glyphs[0] & glyphs[1])
    raise RuntimeError("No embeddable PDF font pair is available.")


def _literal_markup(text: str, glyphs: frozenset[int]) -> str:
    unsupported = {
        ord(char) for char in text
        if char not in "\r\n\t" and (
            ord(char) not in glyphs
            or category(char).startswith(("C", "M"))
            or bidirectional(char) in {"R", "AL", "AN"}
        )
    }
    if unsupported:
        raise UnsupportedPdfText(unsupported)

    # PDF displays line breaks and tabs as layout. Preserve space runs while keeping
    # ordinary word breaks available to ReportLab's paragraph wrapper.
    escaped = escape(text.replace("\r\n", "\n").replace("\r", "\n").expandtabs(4))
    lines = []
    for line in escaped.split("\n"):
        line = re.sub(r"^ +| +$", lambda match: "&#160;" * len(match[0]), line)
        line = re.sub(r" {2,}", lambda match: " " + "&#160;" * (len(match[0]) - 1), line)
        lines.append(line or "&#160;")
    return "<br/>".join(lines)


class _BriefLayout:
    def __init__(self, glyphs: frozenset[int]):
        self.glyphs = glyphs
        self.story: list[Paragraph] = []
        body = ParagraphStyle(
            "BriefBody", fontName=REGULAR_FONT, fontSize=10.5, leading=15, textColor=CHARCOAL,
            spaceAfter=7, splitLongWords=True, allowWidows=1,
        )
        self.styles = {
            "body": body,
            "title": ParagraphStyle(
                "BriefTitle", parent=body, fontName=BOLD_FONT, fontSize=29, leading=34,
                spaceAfter=11,
            ),
            "meta": ParagraphStyle(
                "BriefMeta", parent=body, fontSize=9, leading=13, textColor=MUTED,
            ),
            "section": ParagraphStyle(
                "BriefSection", parent=body, fontName=BOLD_FONT, fontSize=13, leading=18,
                spaceBefore=13, spaceAfter=5, keepWithNext=True, textColor=OLIVE,
            ),
            "item": ParagraphStyle(
                "BriefItem", parent=body, fontName=BOLD_FONT, spaceBefore=5, spaceAfter=2,
                keepWithNext=True,
            ),
            "notice": ParagraphStyle(
                "BriefNotice", parent=body, borderPadding=7, leftIndent=7, rightIndent=7,
                backColor=OLIVE_TINT, textColor=OLIVE, spaceBefore=8, spaceAfter=11,
            ),
            "evidence": ParagraphStyle(
                "BriefEvidence", parent=body, leftIndent=12, textColor=MUTED,
            ),
            "history": ParagraphStyle("BriefHistory", parent=body, leading=14, spaceAfter=4),
            "history_meta": ParagraphStyle(
                "BriefHistoryMeta", parent=body, fontSize=9, leading=12, textColor=MUTED, spaceAfter=3,
            ),
        }

    def add(self, text: str, kind: str = "body") -> None:
        self.story.append(Paragraph(_literal_markup(text, self.glyphs), self.styles[kind]))

    def block(self, items: list[tuple[str, str]]) -> None:
        start = len(self.story)
        for text, kind in items:
            self.add(text, kind)
        # Keep short entries with their evidence. Longer entries remain splittable.
        if sum(len(text) for text, _ in items) <= 600 and sum(text.count("\n") for text, _ in items) <= 6:
            for paragraph in self.story[start:-1]:
                paragraph.keepWithNext = True

    def entries(self, heading: str, entries: list[BriefEntry], *, checklist: bool = False) -> None:
        if not entries:
            return
        self.add(heading, "section")
        for item in entries:
            label = PROVENANCE[item.provenance]
            if item.requirement_ids:
                label += " | " + ", ".join(item.requirement_ids)
            self.add(label, "item")
            self.add(("[ ] " if checklist else "") + item.text)
            for quote in item.evidence:
                if quote != item.text:
                    self.add("Evidence: " + quote, "evidence")


def _header_footer(status: str):
    def draw(canvas, document):
        width, height = document.pagesize
        canvas.saveState()
        canvas.setFillColor(OLIVE)
        canvas.setFont(BOLD_FONT, 14)
        canvas.drawString(MARGIN, height - 39, "BriefReady")
        canvas.setFont(REGULAR_FONT, 8.5)
        canvas.drawRightString(width - MARGIN, height - 38, "PROJECT BRIEF")
        canvas.setStrokeColor(RULE)
        canvas.setLineWidth(0.6)
        for y in (height - 49, 47):
            canvas.line(MARGIN, y, width - MARGIN, y)
        canvas.setFillColor(MUTED)
        canvas.drawString(MARGIN, 32, status)
        canvas.drawRightString(width - MARGIN, 32, f"Page {document.page}")
        canvas.restoreState()

    return draw


def _add_content(layout: _BriefLayout, brief: BriefDocument, exported_at: datetime) -> None:
    snapshot = brief.snapshot
    layout.add(snapshot.title, "title")
    layout.add(f"{brief.generated_as.upper()}  |  {snapshot.project_type}  |  {snapshot.domain}", "meta")
    layout.add(
        f"Snapshot generated {brief.generated_at:%Y-%m-%d} UTC  |  PDF generated {exported_at:%Y-%m-%d} UTC",
        "meta",
    )
    if not snapshot.readiness.analysis_current:
        layout.add(
            "Analysis potentially outdated. Clarification processing was pending at generation. "
            "The score describes the last saved analysis. Affected requirements need review.", "notice",
        )
    layout.add("Original client request", "section")
    layout.add(snapshot.original_request)
    layout.add("Project overview", "section")
    layout.add("From saved project analysis", "meta")
    layout.add(snapshot.analysis_overview)
    layout.entries("Objectives", snapshot.objectives)

    if brief.narrative.overview_notes or brief.narrative.objective_notes:
        layout.add("User-authored notes", "section")
        layout.add("These notes sit outside client-confirmed scope.", "meta")
        for label, text in (
            ("Overview notes", brief.narrative.overview_notes),
            ("Objective notes", brief.narrative.objective_notes),
        ):
            if text:
                layout.add(label, "item")
                layout.add(text)

    for key, heading in REQUIREMENT_SECTIONS.items():
        requirements = getattr(snapshot.requirements, key)
        if not requirements:
            continue
        layout.add(heading, "section")
        for item in requirements:
            status = "Recorded status: " + item.status if key == "pending_review" else item.status
            layout.block([
                (f"{item.id} | {item.name}", "item"),
                (f"{status} | {item.applicability.replace('_', ' ')} | {item.category} | "
                 f"{item.importance} importance | Source: {item.source.replace('_', ' ')}", "meta"),
                (item.description, "body"),
                *(("Evidence: " + quote, "evidence") for quote in item.evidence),
            ])

    if snapshot.domain_uncertainties:
        layout.add("Domain uncertainties", "section")
        for uncertainty in snapshot.domain_uncertainties:
            layout.add(uncertainty)
    if snapshot.outstanding_questions:
        layout.add("Outstanding clarification questions", "section")
        for question in snapshot.outstanding_questions:
            layout.add(question.text, "item")
            label = "Blocking" if question.blocking else "Optional"
            layout.add(" | ".join((label, question.id, *question.requirement_ids)), "meta")
            layout.add(question.reason)

    layout.entries("Deliverables checklist", snapshot.deliverables, checklist=True)
    layout.entries("Client constraints", snapshot.constraints)
    layout.entries("Budget", snapshot.budget)
    layout.entries("Timeline", snapshot.timeline)
    layout.entries("Definition of done", snapshot.definition_of_done)
    layout.entries("Acceptance criteria", snapshot.acceptance_criteria)

    layout.add("Readiness and confirmation", "section")
    readiness = snapshot.readiness
    score = f"{readiness.score:g}%" if readiness.score is not None else "Unavailable"
    layout.add(
        f"Requirements completeness: {score} "
        f"({readiness.earned_weight} of {readiness.possible_weight} weighted points).",
    )
    freshness = "current at generation" if readiness.analysis_current else "clarification analysis pending at generation"
    layout.add(f"Analysis: {freshness} | Scope confirmation: {snapshot.confirmation_state}", "meta")
    for reason in readiness.blocker_reasons:
        layout.add(reason)
    if snapshot.confirmed_scope:
        layout.add("Confirmed scope", "section")
        for item in snapshot.confirmed_scope:
            layout.block([
                (f"{item.id} | {item.name}", "item"),
                (item.description, "body"),
                *(("Evidence: " + quote, "evidence") for quote in item.evidence),
            ])

    blueprint = snapshot.blueprint_summary
    if blueprint:
        layout.add("Execution Blueprint summary", "section")
        layout.add(f"Blueprint plan | {blueprint.task_count} planned tasks | Generated {blueprint.generated_at[:10]}", "meta")
        layout.add("Objective", "item")
        layout.add(blueprint.objective)
        layout.add("Implementation strategy", "item")
        layout.add(blueprint.implementation_strategy)
        if blueprint.milestones:
            layout.add("Milestones", "item")
            for milestone in blueprint.milestones:
                layout.add(milestone)
        layout.entries("Blueprint deliverables", blueprint.deliverables)

    if snapshot.clarification_responses:
        layout.add("Clarification history at generation", "section")
        for response in snapshot.clarification_responses:
            label = f"Round {response.round_number} | {response.processing_state}"
            if response.pending_analysis:
                label += " | Pending analysis"
            items = [(label, "item"), ("Response ID: " + response.response_id, "history_meta")]
            for answer in response.answers:
                items.append((answer.question_text or answer.question_id, "item"))
                if answer.requirement_ids:
                    items.append(("Requirements: " + ", ".join(answer.requirement_ids), "history_meta"))
                value = answer.value
                if answer.skipped:
                    text = "Skipped"
                elif value is None:
                    text = "No answer recorded"
                else:
                    text = ", ".join(value) if isinstance(value, list) else str(value)
                items.append((text, "history"))
                if answer.not_applicable:
                    items.append(("Client marked as not applicable", "history_meta"))
                if answer.correction_of:
                    items.append(("Corrects response: " + answer.correction_of, "history_meta"))
            layout.block(items)


def render_brief_pdf(brief: BriefDocument) -> bytes:
    output = BytesIO()
    status = f"{brief.generated_as.capitalize()} project brief"
    # ReportLab's registered TrueType font objects maintain per-document state.
    with RENDER_LOCK:
        layout = _BriefLayout(_pdf_fonts())
        _add_content(layout, brief, datetime.now(timezone.utc))
        document = SimpleDocTemplate(
            output, pagesize=A4, leftMargin=MARGIN, rightMargin=MARGIN,
            topMargin=68, bottomMargin=61, title=brief.snapshot.title, author="BriefReady",
        )
        page = _header_footer(status)
        document.build(layout.story, onFirstPage=page, onLaterPages=page)
    return output.getvalue()
