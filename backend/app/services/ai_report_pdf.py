"""Professional multi-page ReportLab PDF generator for GeoSense AI multi-agent reports.

Includes GeoSense AI branding, header/footer with page numbers, executive summary,
current pollution statistics, 10-day forecast table, embedded vector forecast chart,
available downscaled pollution map snapshot, health recommendations (strictly omitted
from government reports), government action matrix, limitations, and numbered citations.
"""

from __future__ import annotations

from datetime import datetime, timezone
import io
from pathlib import Path
from typing import Any

from PIL import Image as PILImage
from reportlab.graphics.charts.lineplots import LinePlot
from reportlab.graphics.shapes import Drawing, String
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import (
    Image as RLImage,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import AIReport, AIReportCitation, AIReportSection, City, Prediction

FOREST = colors.HexColor("#142820")
ACCENT = colors.HexColor("#176B50")
TEAL = colors.HexColor("#0F766E")
SLATE = colors.HexColor("#4B5B54")
LIGHT_BG = colors.HexColor("#F4F7F5")
BORDER = colors.HexColor("#D8E2DD")


def _xml_safe(text: Any) -> str:
    s = str(text or "")
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _build_forecast_chart(daily_forecasts: list[dict[str, Any]], pollutant: str) -> Drawing | None:
    if len(daily_forecasts) < 2:
        return None
    d = Drawing(450, 165)
    lp = LinePlot()
    lp.x = 42
    lp.y = 26
    lp.width = 390
    lp.height = 115

    xs = [float(item["horizon_days"]) for item in daily_forecasts]
    means = [(x, float(item["predicted_concentration"])) for x, item in zip(xs, daily_forecasts)]
    uppers = [(x, float(item["upper_bound"])) for x, item in zip(xs, daily_forecasts)]
    lowers = [(x, float(item["lower_bound"])) for x, item in zip(xs, daily_forecasts)]

    lp.data = [means, uppers, lowers]
    lp.lines[0].strokeColor = ACCENT
    lp.lines[0].strokeWidth = 2.2
    lp.lines[1].strokeColor = TEAL
    lp.lines[1].strokeWidth = 1.0
    lp.lines[1].strokeDashArray = [3, 2]
    lp.lines[2].strokeColor = TEAL
    lp.lines[2].strokeWidth = 1.0
    lp.lines[2].strokeDashArray = [3, 2]

    all_y = [p[1] for p in means + uppers + lowers]
    lp.xValueAxis.valueMin = 1
    lp.xValueAxis.valueMax = max(xs)
    lp.xValueAxis.valueStep = 1
    lp.yValueAxis.valueMin = max(0, min(all_y) * 0.85)
    lp.yValueAxis.valueMax = max(all_y) * 1.12 + 1.0

    d.add(lp)
    d.add(
        String(
            42,
            148,
            f"Direct 10-Day {pollutant} Forecast Trajectory (Solid: Mean | Dashed: 80% Conformal Bounds)",
            fontName="Helvetica-Bold",
            fontSize=8.5,
            fillColor=FOREST,
        )
    )
    return d


def _render_raster_preview_png(raster_uri: str | None) -> io.BytesIO | None:
    if not raster_uri or not Path(raster_uri).exists():
        return None
    try:
        import numpy as np
        import rasterio

        with rasterio.open(raster_uri) as src:
            arr = src.read(1).astype(np.float32)
            nodata = src.nodata
        if nodata is not None:
            mask = np.isfinite(arr) & (arr != nodata)
        else:
            mask = np.isfinite(arr)
        if not np.any(mask):
            return None
        vmin = float(np.percentile(arr[mask], 2))
        vmax = float(np.percentile(arr[mask], 98))
        denom = max(vmax - vmin, 1e-6)
        norm = np.clip((arr - vmin) / denom, 0.0, 1.0)
        # Clean scientific forest-teal-amber ramp
        r = np.uint8(np.clip(22 + 215 * norm, 0, 255))
        g = np.uint8(np.clip(115 + 95 * (1.0 - np.abs(norm - 0.5) * 1.6), 0, 255))
        b = np.uint8(np.clip(95 * (1.0 - norm) + 30, 0, 255))
        rgb = np.stack([r, g, b], axis=-1)
        rgb[~mask] = [240, 244, 242]
        img = PILImage.fromarray(rgb, mode="RGB").resize((360, 240))
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        buf.seek(0)
        return buf
    except Exception:
        return None


def generate_ai_report_pdf(db: Session, report: AIReport) -> Path:
    """Render persisted AIReport, sections, citations, charts, and map snapshot into a multi-page PDF."""
    city = db.get(City, report.city_id)
    city_label = f"{city.name}, {city.state}, {city.country}" if city else f"City #{report.city_id}"
    sections = list(
        db.scalars(
            select(AIReportSection)
            .where(AIReportSection.report_id == report.id)
            .order_by(AIReportSection.section_code.asc())
        ).all()
    )
    citations = list(
        db.scalars(
            select(AIReportCitation)
            .where(AIReportCitation.report_id == report.id)
            .order_by(AIReportCitation.citation_number.asc())
        ).all()
    )

    # Hard privacy safeguard: NEVER render Section F in government reports
    if report.report_type == "government":
        sections = [s for s in sections if s.section_code != "F"]

    out_dir = get_settings().storage_root / "ai_reports"
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    city_slug = (city.name if city else "region").lower().replace(" ", "_")
    pdf_path = out_dir / f"geosense_ai_{report.report_type}_{city_slug}_r{report.id}_{stamp}.pdf"

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle("GeoTitle", parent=styles["Title"], textColor=FOREST, fontSize=17, leading=21, alignment=0)
    subtitle_style = ParagraphStyle("GeoSub", parent=styles["Normal"], textColor=SLATE, fontSize=9.5, leading=13)
    h2_style = ParagraphStyle("GeoH2", parent=styles["Heading2"], textColor=FOREST, fontSize=12, leading=15, spaceBefore=10, spaceAfter=5)
    body_style = ParagraphStyle("GeoBody", parent=styles["Normal"], textColor=colors.HexColor("#1E2925"), fontSize=9, leading=13)
    small_style = ParagraphStyle("GeoSmall", parent=styles["Normal"], textColor=SLATE, fontSize=8, leading=11)

    story: list[Any] = []
    story.append(Paragraph(_xml_safe(report.title), title_style))
    story.append(
        Paragraph(
            _xml_safe(
                f"GeoSense AI — Intelligence beyond the visible | Region: {city_label} | "
                f"Report Type: {report.report_type.upper()} | Pollutant: {report.pollutant}"
            ),
            subtitle_style,
        )
    )
    story.append(
        Paragraph(
            _xml_safe(
                f"Generated (UTC): {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')} | "
                f"Forecast Model Version: {report.model_version or 'N/A'} | "
                f"Forecast Issued: {report.forecast_issue_timestamp or 'N/A'}"
            ),
            small_style,
        )
    )
    story.append(Spacer(1, 0.45 * cm))

    for sec in sections:
        story.append(Paragraph(_xml_safe(f"Section {sec.section_code}: {sec.title}"), h2_style))

        # Render clean readable paragraphs from markdown content (skipping raw markdown table pipes when we render a rich table below)
        for line in sec.content_markdown.split("\n"):
            stripped = line.strip()
            if not stripped:
                continue
            if stripped.startswith("|"):
                continue
            cleaned = stripped.lstrip("#>- ").replace("**", "")
            story.append(Paragraph(_xml_safe(cleaned), body_style))
            story.append(Spacer(1, 0.1 * cm))

        # Section D: Rich 10-day forecast table + embedded chart
        if sec.section_code == "D" and sec.structured_data and sec.structured_data.get("daily_forecasts"):
            days = sec.structured_data["daily_forecasts"]
            chart = _build_forecast_chart(days, report.pollutant)
            if chart:
                story.append(Spacer(1, 0.2 * cm))
                story.append(chart)
                story.append(Spacer(1, 0.25 * cm))

            table_data = [["Date", "Horizon", f"Pred ({report.pollutant})", "80% Interval", "CPCB AQI", "Category", "Temp / Wind"]]
            for d in days[:10]:
                w = d.get("weather") or {}
                table_data.append(
                    [
                        str(d.get("valid_date", "")),
                        f"D+{d.get('horizon_days', '')}",
                        f"{d.get('predicted_concentration', '')} {d.get('unit', '')}",
                        f"[{d.get('lower_bound', '')}–{d.get('upper_bound', '')}]",
                        str(d.get("aqi")) if d.get("aqi") is not None else "N/A",
                        str(d.get("aqi_category") or "Sub-index"),
                        f"{w.get('temperature', '—')}°C / {w.get('wind_speed', '—')} m/s",
                    ]
                )
            tbl = Table(table_data, repeatRows=1, colWidths=[2.3 * cm, 1.5 * cm, 2.5 * cm, 2.7 * cm, 1.8 * cm, 2.3 * cm, 2.9 * cm])
            tbl.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, 0), FOREST),
                        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                        ("FONTSIZE", (0, 0), (-1, -1), 7.5),
                        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, LIGHT_BG]),
                        ("GRID", (0, 0), (-1, -1), 0.35, BORDER),
                        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                        ("PADDING", (0, 0), (-1, -1), 4),
                    ]
                )
            )
            story.append(tbl)
            story.append(Spacer(1, 0.3 * cm))

        # Section C: Embed latest downscaled map preview if available
        if sec.section_code == "C":
            latest_pred = db.scalar(
                select(Prediction)
                .where(Prediction.city_id == report.city_id, Prediction.prediction_type == "downscaling")
                .order_by(Prediction.issued_at.desc())
                .limit(1)
            )
            png_buf = _render_raster_preview_png(latest_pred.raster_uri if latest_pred else None)
            if png_buf:
                story.append(Spacer(1, 0.15 * cm))
                story.append(RLImage(png_buf, width=10 * cm, height=6.6 * cm))
                story.append(
                    Paragraph(
                        _xml_safe(
                            f"Figure: Latest {latest_pred.grid_resolution} m AI-downscaled {latest_pred.pollutant} surface estimate "
                            "(statistical model estimate, not native high-resolution satellite observation)."
                        ),
                        small_style,
                    )
                )
                story.append(Spacer(1, 0.2 * cm))

        # Section H: Government Action Matrix Table
        if sec.section_code == "H" and sec.structured_data and sec.structured_data.get("recommendations"):
            recs = sec.structured_data["recommendations"]
            matrix = [["Timeframe", "Category", "Recommended Action", "Authority", "Priority"]]
            for r in recs[:10]:
                matrix.append(
                    [
                        Paragraph(_xml_safe(r.get("timeframe", "")), small_style),
                        Paragraph(_xml_safe(r.get("category", "")), small_style),
                        Paragraph(_xml_safe(r.get("recommended_action", "")[:170]), small_style),
                        Paragraph(_xml_safe(r.get("responsible_authority", "")[:70]), small_style),
                        Paragraph(_xml_safe(str(r.get("priority_level", "")).upper()), small_style),
                    ]
                )
            mtbl = Table(matrix, repeatRows=1, colWidths=[2.3 * cm, 2.7 * cm, 6.2 * cm, 3.2 * cm, 1.6 * cm])
            mtbl.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, 0), ACCENT),
                        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                        ("FONTSIZE", (0, 0), (-1, 0), 7.5),
                        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, LIGHT_BG]),
                        ("GRID", (0, 0), (-1, -1), 0.35, BORDER),
                        ("VALIGN", (0, 0), (-1, -1), "TOP"),
                        ("PADDING", (0, 0), (-1, -1), 4),
                    ]
                )
            )
            story.append(Spacer(1, 0.15 * cm))
            story.append(mtbl)
            story.append(Spacer(1, 0.3 * cm))

    if citations:
        story.append(Paragraph("Numbered Evidence Citations & Data Attribution", h2_style))
        for c in citations:
            line = f"[{c.citation_number}] {c.document_title} — {c.organization}"
            if c.publication_date:
                line += f" ({c.publication_date})"
            if c.page_number:
                line += f", p. {c.page_number}"
            if c.source_url:
                line += f" | {c.source_url}"
            story.append(Paragraph(_xml_safe(line), small_style))
            story.append(Spacer(1, 0.08 * cm))

    def _draw_header_footer(c_obj: Any, doc_obj: Any) -> None:
        c_obj.saveState()
        w, h = A4
        c_obj.setStrokeColor(BORDER)
        c_obj.line(2 * cm, h - 1.3 * cm, w - 2 * cm, h - 1.3 * cm)
        c_obj.setFont("Helvetica", 7.5)
        c_obj.setFillColor(SLATE)
        c_obj.drawString(2 * cm, h - 1.1 * cm, f"GeoSense AI  |  {city_label}  |  {report.report_type.title()} Report")
        c_obj.line(2 * cm, 1.45 * cm, w - 2 * cm, 1.45 * cm)
        c_obj.drawString(2 * cm, 1.0 * cm, "GeoSense AI — Scientific Decision Support (Not a legal order or medical diagnosis)")
        c_obj.drawRightString(w - 2 * cm, 1.0 * cm, f"Page {doc_obj.page}")
        c_obj.restoreState()

    doc = SimpleDocTemplate(
        str(pdf_path),
        pagesize=A4,
        leftMargin=2 * cm,
        rightMargin=2 * cm,
        topMargin=1.8 * cm,
        bottomMargin=1.9 * cm,
        title=report.title,
        author="GeoSense AI Multi-Agent Platform",
    )
    doc.build(story, onFirstPage=_draw_header_footer, onLaterPages=_draw_header_footer)
    return pdf_path
