"""Reading session report assembly and JSON/Markdown exporters."""

from __future__ import annotations

import json
from dataclasses import asdict
from typing import TYPE_CHECKING

from reading_tracker.domain.entities import (
    ParagraphReportSummary,
    ReadingDocument,
    ReadingProgress,
    ReadingReport,
    ReadingSession,
)
from reading_tracker.domain.enums import TrackingQuality
from reading_tracker.shared.types import utc_now

if TYPE_CHECKING:
    from reading_tracker.domain.value_objects import CalibrationProfile


def build_reading_report(
    *,
    session: ReadingSession,
    document: ReadingDocument,
    progress: ReadingProgress,
    calibration: CalibrationProfile | None = None,
) -> ReadingReport:
    """Assemble a complete ReadingReport from session, document, progress, and calibration."""
    paragraph_summaries = tuple(
        ParagraphReportSummary(
            paragraph_index=ps.paragraph_index,
            status=ps.status,
            coverage_percentage=round(ps.coverage_ratio * 100.0, 1),
            revisit_count=ps.revisit_count,
        )
        for ps in sorted(progress.paragraph_states.values(), key=lambda s: s.paragraph_index)
    )
    revisited_paragraphs = tuple(sorted({ev.paragraph_index for ev in progress.revisited_sections}))
    cal_conf = calibration.metrics.confidence if calibration is not None else None
    cal_quality = (
        calibration.metrics.quality if calibration is not None else TrackingQuality.UNAVAILABLE
    )

    return ReadingReport(
        session_id=session.id,
        document_id=document.id,
        article_title=document.title,
        article_url=document.url,
        total_words=progress.total_words or document.word_count,
        total_lines=progress.total_lines,
        total_paragraphs=progress.total_paragraphs or document.paragraph_count,
        estimated_reading_seconds=document.estimated_reading_seconds,
        actual_session_duration_seconds=session.total_duration,
        active_reading_duration_seconds=session.active_duration,
        away_duration_seconds=session.away_duration,
        estimated_reading_speed_wpm=session.current_reading_speed,
        estimated_word_coverage_count=len(progress.covered_words),
        estimated_word_coverage_ratio=progress.overall_coverage_ratio,
        covered_lines_count=len(progress.covered_lines),
        covered_paragraphs_count=len(progress.covered_paragraphs),
        potentially_skipped_paragraphs=tuple(progress.skipped_candidates),
        revisited_paragraphs=revisited_paragraphs,
        revisit_event_count=len(progress.revisited_sections),
        tracking_quality=progress.tracking_quality,
        calibration_confidence=cal_conf,
        calibration_quality=cal_quality,
        generated_at=utc_now(),
        paragraph_summaries=paragraph_summaries,
    )


class JsonReportExporter:
    """Exports a ReadingReport to formatted JSON."""

    @property
    def format_name(self) -> str:
        return "json"

    def export(self, report: ReadingReport) -> str:
        payload = asdict(report)
        payload["generated_at"] = report.generated_at.isoformat()
        payload["tracking_quality"] = report.tracking_quality.value
        payload["calibration_quality"] = report.calibration_quality.value
        payload["paragraph_summaries"] = [
            {
                "paragraph_index": p.paragraph_index,
                "status": p.status.value,
                "coverage_percentage": p.coverage_percentage,
                "revisit_count": p.revisit_count,
            }
            for p in report.paragraph_summaries
        ]
        return json.dumps(payload, indent=2)
