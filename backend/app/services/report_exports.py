from __future__ import annotations

import csv
import io
import math
import re
from datetime import UTC, datetime
from typing import Any
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Flowable, LongTable, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

BRAND = colors.HexColor("#4352CD")
CYAN = colors.HexColor("#06B6D4")
INK = colors.HexColor("#172033")
MUTED = colors.HexColor("#64748B")
PALE = colors.HexColor("#F1F5F9")
GRID = colors.HexColor("#DCE3EF")
PAGE_WIDTH, PAGE_HEIGHT = A4
MARGIN = 15 * mm


def _items(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def _number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    result = float(value)
    return result if math.isfinite(result) else None


def _date(value: Any) -> str:
    if not value:
        return "Unavailable"
    if isinstance(value, datetime):
        parsed = value
    elif isinstance(value, str):
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return value
    else:
        return str(value)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC).strftime("%d %b %Y, %H:%M UTC")


def _text(value: Any, fallback: str = "Unavailable") -> str:
    if value is None or value == "":
        return fallback
    if isinstance(value, bool):
        return "Yes" if value else "No"
    if isinstance(value, (dict, list)):
        if not value:
            return fallback
        return str(value)
    return str(value)


def _bool(value: Any) -> str:
    return "Yes" if value is True else "No" if value is False else "Unavailable"


def _percent(value: Any) -> str:
    number = _number(value)
    return f"{number:.1f}%" if number is not None else "Unavailable"


def _score(value: Any) -> str:
    number = _number(value)
    if number is None:
        return "Unavailable"
    return f"{(number * 100 if 0 <= number <= 1 else number):.0f}/100"


def _paragraph(value: Any, style: ParagraphStyle) -> Paragraph:
    return Paragraph(escape(_text(value)).replace("\n", "<br/>"), style)


def _list_text(value: Any) -> str:
    entries = _items(value)
    if not entries:
        return "None recorded"
    return "; ".join(_text(entry) for entry in entries)


def _finding_text(value: Any) -> str:
    if isinstance(value, dict):
        title = value.get("title") or value.get("name") or value.get("check")
        detail = value.get("detail") or value.get("description") or value.get("message")
        return " — ".join(part for part in (_text(title, ""), _text(detail, "")) if part)
    return _text(value)


def _response_points(section: dict[str, Any]) -> list[tuple[str, float]]:
    points = []
    for sample in _items(section.get("availability_samples")):
        if not isinstance(sample, dict):
            continue
        value = _number(sample.get("response_time_ms"))
        if value is not None:
            points.append((_date(sample.get("checked_at")), value))
    return points


class ResponseTimeChart(Flowable):
    def __init__(self, points: list[tuple[str, float]]) -> None:
        super().__init__()
        self.points = points
        self.height = 112

    def wrap(self, avail_width: float, avail_height: float) -> tuple[float, float]:
        self.width = avail_width
        return avail_width, self.height

    def draw(self) -> None:
        canvas = self.canv
        canvas.saveState()
        left, right, bottom, top = 38, self.width - 12, 27, self.height - 12
        canvas.setFont("Helvetica", 7.5)
        canvas.setFillColor(MUTED)
        if not self.points:
            canvas.drawString(left, self.height / 2, "No response-time measurements are stored for this report.")
            canvas.restoreState()
            return

        values = [value for _, value in self.points]
        maximum = max(values) or 1
        ceiling = maximum * 1.15
        plot_height = top - bottom
        plot_width = right - left
        for index in range(4):
            y = bottom + plot_height * index / 3
            canvas.setStrokeColor(GRID)
            canvas.setLineWidth(0.5)
            canvas.line(left, y, right, y)
            canvas.setFillColor(MUTED)
            canvas.drawRightString(left - 5, y - 2, f"{ceiling * index / 3:.0f}")
        canvas.setStrokeColor(BRAND)
        canvas.setLineWidth(1.7)
        path = canvas.beginPath()
        for index, (_, value) in enumerate(self.points):
            x = left + (plot_width * index / max(1, len(self.points) - 1))
            y = bottom + (value / ceiling) * plot_height
            if index == 0:
                path.moveTo(x, y)
            else:
                path.lineTo(x, y)
        canvas.drawPath(path)
        canvas.setFillColor(CYAN)
        for index, (_, value) in enumerate(self.points):
            x = left + (plot_width * index / max(1, len(self.points) - 1))
            y = bottom + (value / ceiling) * plot_height
            canvas.circle(x, y, 2.2, stroke=0, fill=1)
        canvas.setFillColor(MUTED)
        canvas.drawString(left, 9, self.points[0][0][:17])
        canvas.drawRightString(right, 9, self.points[-1][0][:17])
        canvas.saveState()
        canvas.translate(9, bottom + plot_height / 2)
        canvas.rotate(90)
        canvas.setFont("Helvetica", 7.5)
        canvas.drawCentredString(0, 0, "Response time (ms)")
        canvas.restoreState()
        canvas.restoreState()


def _styles() -> dict[str, ParagraphStyle]:
    base = getSampleStyleSheet()
    return {
        "title": ParagraphStyle("ReportTitle", parent=base["Title"], fontName="Helvetica-Bold", fontSize=23, leading=27, textColor=INK, alignment=TA_LEFT, spaceAfter=7),
        "subtitle": ParagraphStyle("ReportSubtitle", parent=base["Normal"], fontName="Helvetica", fontSize=9, leading=13, textColor=MUTED, spaceAfter=8),
        "h1": ParagraphStyle("SectionTitle", parent=base["Heading1"], fontName="Helvetica-Bold", fontSize=15, leading=19, textColor=INK, spaceBefore=13, spaceAfter=6, keepWithNext=True),
        "h2": ParagraphStyle("SubsectionTitle", parent=base["Heading2"], fontName="Helvetica-Bold", fontSize=10.5, leading=14, textColor=BRAND, spaceBefore=9, spaceAfter=4, keepWithNext=True),
        "body": ParagraphStyle("ReportBody", parent=base["BodyText"], fontName="Helvetica", fontSize=8.5, leading=12, textColor=INK, spaceAfter=4),
        "small": ParagraphStyle("ReportSmall", parent=base["BodyText"], fontName="Helvetica", fontSize=7.5, leading=10, textColor=MUTED),
        "cell": ParagraphStyle("ReportCell", parent=base["BodyText"], fontName="Helvetica", fontSize=7.4, leading=9.5, textColor=INK),
        "cell_white": ParagraphStyle("ReportHeaderCell", parent=base["BodyText"], fontName="Helvetica-Bold", fontSize=7.2, leading=9, textColor=colors.white),
        "kpi_label": ParagraphStyle("KpiLabel", parent=base["BodyText"], fontName="Helvetica-Bold", fontSize=7, leading=9, textColor=MUTED, alignment=TA_CENTER),
        "kpi_value": ParagraphStyle("KpiValue", parent=base["BodyText"], fontName="Helvetica-Bold", fontSize=12, leading=15, textColor=INK, alignment=TA_CENTER),
        "center": ParagraphStyle("ReportCenter", parent=base["BodyText"], fontName="Helvetica", fontSize=8.5, leading=12, textColor=INK, alignment=TA_CENTER),
    }


def _table(rows: list[list[Any]], widths: list[float], header: bool = True) -> LongTable:
    return LongTable(
        rows,
        colWidths=widths,
        repeatRows=1 if header else 0,
        hAlign="LEFT",
        splitByRow=1,
        splitInRow=1,
        style=TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), BRAND if header else colors.white),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white if header else INK),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 5),
                ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ("LINEBELOW", (0, 0), (-1, -1), 0.35, GRID),
                ("ROWBACKGROUNDS", (0, 1 if header else 0), (-1, -1), [colors.white, PALE]),
            ]
        ),
    )


def _cell(value: Any, styles: dict[str, ParagraphStyle]) -> Paragraph:
    return _paragraph(value, styles["cell"])


def _header_row(values: list[str], styles: dict[str, ParagraphStyle]) -> list[Paragraph]:
    return [_paragraph(value, styles["cell_white"]) for value in values]


def _severity_cell(value: Any, styles: dict[str, ParagraphStyle]) -> Paragraph:
    severity = _text(value, "Unavailable")
    color = {
        "critical": "#991B1B",
        "high": "#DC2626",
        "medium": "#D97706",
        "low": "#64748B",
    }.get(severity.lower(), "#64748B")
    return Paragraph(f'<font color="{color}"><b>{escape(severity.upper())}</b></font>', styles["cell"])


def _kpis(section: dict[str, Any], styles: dict[str, ParagraphStyle], width: float) -> Table:
    samples = [sample for sample in _items(section.get("availability_samples")) if isinstance(sample, dict)]
    response_values = [value for _, value in _response_points(section)]
    mean_response = f"{sum(response_values) / len(response_values):.0f} ms" if response_values else "Unavailable"
    open_incidents = sum(1 for incident in _items(section.get("incidents")) if isinstance(incident, dict) and incident.get("status") in {"open", "acknowledged"})
    values = [
        ("Latest status", "Agent telemetry" if section.get("kind") == "server" else _text(section.get("status"))),
        ("Recorded uptime", _percent(section.get("uptime_percent"))),
        ("Mean response", mean_response),
        ("Stored checks", str(section.get("samples", len(samples)))),
        ("Open incidents", str(open_incidents)),
    ]
    cells = [
        [Paragraph(escape(label.upper()), styles["kpi_label"]), Paragraph(escape(value), styles["kpi_value"])]
        for label, value in values
    ]
    table = Table([cells], colWidths=[width / len(cells)] * len(cells), hAlign="LEFT")
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), PALE),
        ("BOX", (0, 0), (-1, -1), 0.5, GRID),
        ("INNERGRID", (0, 0), (-1, -1), 0.4, GRID),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 8),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
    ]))
    return table


def _flatten_content(value: Any, prefix: str = "") -> list[str]:
    if isinstance(value, dict):
        rows = []
        for key, item in value.items():
            label = f"{prefix}{key.replace('_', ' ').capitalize()}: "
            if isinstance(item, (dict, list)):
                rows.extend(_flatten_content(item, label))
            elif item is not None:
                rows.append(label + _text(item))
        return rows
    if isinstance(value, list):
        rows = []
        for item in value:
            rows.extend(_flatten_content(item, prefix))
        return rows
    return [prefix + _text(value)]


def _draw_page(canvas: Any, doc: Any, title: str) -> None:
    canvas.saveState()
    canvas.setFillColor(BRAND)
    canvas.roundRect(MARGIN, PAGE_HEIGHT - 14 * mm, 18, 18, 4, stroke=0, fill=1)
    canvas.setStrokeColor(colors.white)
    canvas.setLineWidth(1.4)
    canvas.line(MARGIN + 3, PAGE_HEIGHT - 14 * mm + 8, MARGIN + 7, PAGE_HEIGHT - 14 * mm + 8)
    canvas.line(MARGIN + 7, PAGE_HEIGHT - 14 * mm + 8, MARGIN + 10, PAGE_HEIGHT - 14 * mm + 13)
    canvas.line(MARGIN + 10, PAGE_HEIGHT - 14 * mm + 13, MARGIN + 13, PAGE_HEIGHT - 14 * mm + 5)
    canvas.line(MARGIN + 13, PAGE_HEIGHT - 14 * mm + 5, MARGIN + 16, PAGE_HEIGHT - 14 * mm + 8)
    canvas.setFillColor(INK)
    canvas.setFont("Helvetica-Bold", 9)
    canvas.drawString(MARGIN + 24, PAGE_HEIGHT - 14 * mm + 5, "RootLens")
    canvas.setFillColor(MUTED)
    canvas.setFont("Helvetica", 7.5)
    short_title = title if len(title) <= 68 else title[:65] + "..."
    canvas.drawRightString(PAGE_WIDTH - MARGIN, PAGE_HEIGHT - 14 * mm + 5, short_title)
    canvas.setStrokeColor(GRID)
    canvas.line(MARGIN, PAGE_HEIGHT - 19 * mm, PAGE_WIDTH - MARGIN, PAGE_HEIGHT - 19 * mm)
    canvas.line(MARGIN, 13 * mm, PAGE_WIDTH - MARGIN, 13 * mm)
    canvas.setFont("Helvetica", 7.5)
    canvas.setFillColor(MUTED)
    canvas.drawString(MARGIN, 8.5 * mm, "Generated from saved RootLens data")
    canvas.drawRightString(PAGE_WIDTH - MARGIN, 8.5 * mm, f"Page {doc.page}")
    canvas.setTitle(title)
    canvas.setAuthor("RootLens")
    canvas.restoreState()


def _report_period(content: dict[str, Any]) -> tuple[str, str]:
    saved = content.get("reporting_period")
    if isinstance(saved, dict) and (saved.get("start") or saved.get("end")):
        return _date(saved.get("start")), _date(saved.get("end"))
    dates = []
    for section in _items(content.get("sections")):
        if not isinstance(section, dict):
            continue
        for sample in _items(section.get("availability_samples")):
            if isinstance(sample, dict) and sample.get("checked_at"):
                dates.append(sample["checked_at"])
        for key in ("incidents", "recent_scans", "pagespeed_results", "security_checks", "seo_results", "agent_metrics"):
            for row in _items(section.get(key)):
                if isinstance(row, dict):
                    value = row.get("detected_at") or row.get("created_at") or row.get("fetched_at") or row.get("checked_at") or row.get("recorded_at")
                    if value:
                        dates.append(value)
    parsed = []
    for value in dates:
        if isinstance(value, datetime):
            parsed.append(value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC))
        elif isinstance(value, str):
            try:
                value_date = datetime.fromisoformat(value.replace("Z", "+00:00"))
                parsed.append(value_date.replace(tzinfo=UTC) if value_date.tzinfo is None else value_date.astimezone(UTC))
            except ValueError:
                continue
    if not parsed:
        return "Unavailable", "Unavailable"
    return _date(min(parsed)), _date(max(parsed))


def render_report_pdf(title: str, created_at: Any, content: Any) -> bytes:
    saved_content = content if isinstance(content, dict) else {}
    sections = [section for section in _items(saved_content.get("sections")) if isinstance(section, dict)]
    styles = _styles()
    output = io.BytesIO()
    doc = SimpleDocTemplate(
        output,
        pagesize=A4,
        leftMargin=MARGIN,
        rightMargin=MARGIN,
        topMargin=24 * mm,
        bottomMargin=19 * mm,
        title=title,
        author="RootLens",
        subject="Saved monitoring report",
    )
    story: list[Any] = []
    period_start, period_end = _report_period(saved_content)
    story.extend([
        Paragraph(escape(title), styles["title"]),
        Paragraph(
            f"Generated {_date(created_at)} &nbsp;|&nbsp; Reporting period: {escape(period_start)} — {escape(period_end)}",
            styles["subtitle"],
        ),
        Paragraph("Executive summary", styles["h1"]),
    ])
    sites_count = len(sections)
    sample_count = sum(int(section.get("samples") or 0) for section in sections)
    incident_count = sum(
        sum(1 for incident in _items(section.get("incidents")) if isinstance(incident, dict) and not incident.get("simulated"))
        for section in sections
    )
    host_samples = sum(int((section.get("host_telemetry") or {}).get("sample_count") or 0) for section in sections if isinstance(section.get("host_telemetry"), dict))
    summary = (
        f"This report includes {sites_count} monitored website/server section(s), "
        f"{sample_count} stored availability check(s), {incident_count} recorded incident(s), "
        f"and {host_samples} host telemetry sample(s). "
        "Only saved measurements are included; unavailable values are not estimated."
        if sections
        else "No monitored websites or servers were included in this saved report. No metrics are available to summarize."
    )
    story.append(Paragraph(escape(summary), styles["body"]))
    overall_data = [
        _header_row(["Websites / servers", "Stored checks", "Recorded incidents", "Agent samples"], styles),
        [_cell(sites_count, styles), _cell(sample_count, styles), _cell(incident_count, styles), _cell(host_samples, styles)],
    ]
    story.append(_table(overall_data, [doc.width / 4] * 4))
    story.append(Spacer(1, 7))
    story.append(Paragraph(
        "Evidence labels: saved scan and incident fields are recorded observations. RCA and AI statements are hypotheses or recommendations unless independently confirmed by a measurement.",
        styles["small"],
    ))

    for index, section in enumerate(sections):
        website = _text(section.get("website"), "Unnamed monitored website/server")
        story.append(Paragraph(escape(website), styles["h1"]))
        location = _text(section.get("url"), "Standalone server telemetry")
        story.append(Paragraph(escape(location), styles["subtitle"]))
        agents = [item.get("name") for item in _items((section.get("host_telemetry") or {}).get("agents", [])) if isinstance(item, dict) and item.get("name")]
        if agents:
            story.append(Paragraph("Linked agents: " + escape(", ".join(str(item) for item in agents)), styles["small"]))
        story.append(_kpis(section, styles, doc.width))

        story.append(Paragraph("Availability and response time", styles["h2"]))
        availability = [sample for sample in _items(section.get("availability_samples")) if isinstance(sample, dict) and not sample.get("simulated")]
        up_count = sum(1 for sample in availability if sample.get("is_up") is True)
        down_count = sum(1 for sample in availability if sample.get("is_up") is False)
        story.append(Paragraph(
            f"Stored checks: {int(section.get('samples') or len(availability))} &nbsp;|&nbsp; "
            f"Up: {up_count} &nbsp;|&nbsp; Down: {down_count} &nbsp;|&nbsp; "
            f"Recorded uptime: {_percent(section.get('uptime_percent'))}",
            styles["body"],
        ))
        story.append(ResponseTimeChart(_response_points(section)))
        if availability:
            sample_rows = [_header_row(["Checked (UTC)", "Result", "HTTP", "DNS", "TLS", "Response"], styles)]
            for sample in reversed(availability[-10:]):
                response = _number(sample.get("response_time_ms"))
                sample_rows.append([
                    _cell(_date(sample.get("checked_at")), styles),
                    _cell("Up" if sample.get("is_up") is True else "Down" if sample.get("is_up") is False else "Unavailable", styles),
                    _cell(sample.get("http_status"), styles),
                    _cell(_bool(sample.get("dns_ok")), styles),
                    _cell(_bool(sample.get("tls_valid")), styles),
                    _cell(f"{response:.0f} ms" if response is not None else None, styles),
                ])
            story.append(_table(sample_rows, [doc.width * ratio for ratio in (0.25, 0.12, 0.10, 0.12, 0.10, 0.31)]))
        else:
            story.append(Paragraph("No availability samples are stored; uptime and response time are unavailable.", styles["body"]))

        story.append(Paragraph("DNS, SSL and security checks", styles["h2"]))
        security_checks = [item for item in _items(section.get("security_checks")) if isinstance(item, dict)]
        if security_checks:
            security_rows = [_header_row(["Checked (UTC)", "HTTPS", "Redirect", "Certificate", "Expires in", "Issuer"], styles)]
            for item in security_checks[:10]:
                days = item.get("days_until_expiry")
                security_rows.append([
                    _cell(_date(item.get("checked_at")), styles),
                    _cell(_bool(item.get("https_available")), styles),
                    _cell(_bool(item.get("redirects_to_https")), styles),
                    _cell(_bool(item.get("cert_valid")), styles),
                    _cell(f"{days} days" if isinstance(days, int) else None, styles),
                    _cell(item.get("cert_issuer"), styles),
                ])
            story.append(_table(security_rows, [doc.width * ratio for ratio in (0.24, 0.12, 0.15, 0.15, 0.15, 0.19)]))
            headers = security_checks[0].get("headers")
            if isinstance(headers, dict) and headers:
                header_rows = [_header_row(["Security header", "Observed"], styles)]
                header_rows.extend([
                    [_cell(name.replace("-", " ").title(), styles), _cell("Present" if value else "Missing", styles)]
                    for name, value in headers.items()
                ])
                story.append(_table(header_rows, [doc.width * 0.58, doc.width * 0.42]))
            findings = [item for check in security_checks for item in _items(check.get("findings"))]
            if findings:
                finding_rows = [_header_row(["Severity", "Recorded finding"], styles)]
                for finding in findings[:12]:
                    severity = finding.get("severity") if isinstance(finding, dict) else None
                    finding_rows.append([_severity_cell(severity, styles), _cell(_finding_text(finding), styles)])
                story.append(_table(finding_rows, [doc.width * 0.18, doc.width * 0.82]))
        else:
            story.append(Paragraph("No saved SSL/security result is available. DNS status is shown with each availability sample above.", styles["body"]))

        story.append(Paragraph("PageSpeed results", styles["h2"]))
        pagespeed = [item for item in _items(section.get("pagespeed_results")) if isinstance(item, dict)]
        if pagespeed:
            performance_rows = [_header_row(["Date", "Device", "Performance", "Accessibility", "SEO", "Best practices", "LCP / CLS / INP"], styles)]
            for item in pagespeed[:10]:
                lcp = _number(item.get("lcp_ms"))
                cls = _number(item.get("cls"))
                inp = _number(item.get("inp_ms"))
                vitals = " / ".join((
                    f"{lcp:.0f} ms" if lcp is not None else "n/a",
                    f"{cls:.3f}" if cls is not None else "n/a",
                    f"{inp:.0f} ms" if inp is not None else "n/a",
                ))
                performance_rows.append([
                    _cell(_date(item.get("fetched_at")), styles),
                    _cell(item.get("strategy"), styles),
                    _cell(_score(item.get("performance_score")) if item.get("available") else "Unavailable", styles),
                    _cell(_score(item.get("accessibility_score")) if item.get("available") else "Unavailable", styles),
                    _cell(_score(item.get("seo_score")) if item.get("available") else "Unavailable", styles),
                    _cell(_score(item.get("best_practices_score")) if item.get("available") else "Unavailable", styles),
                    _cell(vitals, styles),
                ])
            story.append(_table(performance_rows, [doc.width * ratio for ratio in (0.17, 0.10, 0.13, 0.14, 0.09, 0.14, 0.23)]))
            for item in pagespeed:
                if not item.get("available") and item.get("error_message"):
                    story.append(Paragraph("Unavailable result: " + escape(_text(item.get("error_message"))), styles["small"]))
        else:
            story.append(Paragraph("No saved PageSpeed result is available for this reporting period.", styles["body"]))

        seo_results = [item for item in _items(section.get("seo_results")) if isinstance(item, dict)]
        if seo_results:
            story.append(Paragraph("SEO and page findings", styles["h2"]))
            latest_seo = seo_results[0]
            story.append(Paragraph(
                f"Title: {escape(_text(latest_seo.get('title')))} &nbsp;|&nbsp; "
                f"H1 count: {escape(_text(latest_seo.get('h1_count')))} &nbsp;|&nbsp; "
                f"Robots: {escape(_bool(latest_seo.get('robots_txt_present')))} &nbsp;|&nbsp; "
                f"Sitemap: {escape(_bool(latest_seo.get('sitemap_present')))}",
                styles["body"],
            ))
            seo_findings = [_finding_text(item) for item in _items(latest_seo.get("findings"))]
            if seo_findings:
                story.append(Paragraph(escape(" • ".join(seo_findings[:10])), styles["small"]))

        story.append(Paragraph("Incident history and recorded evidence", styles["h2"]))
        incidents = [item for item in _items(section.get("incidents")) if isinstance(item, dict) and not item.get("simulated")]
        if incidents:
            incident_rows = [_header_row(["Detected", "Incident", "Severity", "Status"], styles)]
            for incident in incidents:
                incident_rows.append([
                    _cell(_date(incident.get("detected_at")), styles),
                    _cell(f"{_text(incident.get('public_id'))}: {_text(incident.get('title'))}", styles),
                    _severity_cell(incident.get("severity"), styles),
                    _cell(incident.get("status"), styles),
                ])
            story.append(_table(incident_rows, [doc.width * ratio for ratio in (0.24, 0.44, 0.15, 0.17)]))
            for incident in incidents:
                evidence = incident.get("evidence")
                symptoms = _items(incident.get("symptoms"))
                if evidence or symptoms:
                    story.append(Paragraph(f"Recorded observations — {_text(incident.get('public_id'))}", styles["small"]))
                    detail = []
                    if symptoms:
                        detail.append("Symptoms: " + _list_text(symptoms))
                    if evidence:
                        detail.append("Evidence: " + _text(evidence))
                    story.append(Paragraph(escape(" ".join(detail)), styles["body"]))
        else:
            story.append(Paragraph("No recorded incidents are available.", styles["body"]))

        rca_rows = [item for item in _items(section.get("rca")) if isinstance(item, dict)]
        if rca_rows:
            story.append(Paragraph("Root-cause analysis — hypotheses, not confirmed causes", styles["h2"]))
            for item in rca_rows:
                story.append(Paragraph(f"Incident {_text(item.get('incident'))}: {escape(_text(item.get('observed_problem')))}", styles["body"]))
                hypotheses = _items(item.get("hypotheses"))
                if hypotheses:
                    story.append(Paragraph("Unverified hypotheses: " + escape(_list_text(hypotheses)), styles["small"]))
                steps = _items(item.get("verification_steps"))
                if steps:
                    story.append(Paragraph("Verification steps: " + escape(_list_text(steps)), styles["small"]))
                actions = _items(item.get("recommended_actions")) + _items(item.get("preventive_measures"))
                if actions:
                    story.append(Paragraph("Suggested actions: " + escape(_list_text(actions)), styles["small"]))

        insights = [item for item in _items(section.get("ai_insights")) if isinstance(item, dict)]
        if insights:
            story.append(Paragraph("AI and rule-based recommendations — advisory", styles["h2"]))
            for insight in insights:
                source = _text(insight.get("source"), "unspecified")
                story.append(Paragraph(f"Incident {_text(insight.get('incident'))} · Source: {escape(source)}", styles["small"]))
                lines = _flatten_content(insight.get("content"))
                if lines:
                    story.append(Paragraph(escape(" • ".join(lines[:12])), styles["body"]))
                story.append(Paragraph("Recommendations are not measurements and are not treated as confirmed causes.", styles["small"]))

        anomalies = [item for item in _items(section.get("ml_anomalies")) if isinstance(item, dict)]
        if anomalies:
            story.append(Paragraph("ML and rule-based anomaly records", styles["h2"]))
            anomaly_rows = [_header_row(["Detected", "Metric", "Result", "Value / baseline", "Method"], styles)]
            for item in anomalies[:20]:
                anomaly_rows.append([
                    _cell(_date(item.get("detected_at")), styles),
                    _cell(item.get("metric"), styles),
                    _cell("Anomaly" if item.get("is_anomaly") is True else "No anomaly", styles),
                    _cell(f"{_text(item.get('value'))} / {_text(item.get('baseline'))}", styles),
                    _cell(f"{_text(item.get('method'))}; model trained: {_bool(item.get('model_trained'))}", styles),
                ])
            story.append(_table(anomaly_rows, [doc.width * ratio for ratio in (0.23, 0.16, 0.14, 0.20, 0.27)]))
        else:
            story.append(Paragraph("No saved anomaly records are available.", styles["body"]))

        forecasts = [item for item in _items(section.get("forecasts")) if isinstance(item, dict)]
        story.append(Paragraph("Forecasts (predictions, not observed measurements)", styles["h2"]))
        if forecasts:
            forecast_rows = [_header_row(["Created", "Metric", "Forecast value", "Evidence"], styles)]
            for item in forecasts[:20]:
                forecast_rows.append([
                    _cell(_date(item.get("detected_at")), styles),
                    _cell(item.get("metric"), styles),
                    _cell(item.get("value"), styles),
                    _cell(item.get("evidence"), styles),
                ])
            story.append(_table(forecast_rows, [doc.width * ratio for ratio in (0.22, 0.16, 0.20, 0.42)]))
        else:
            story.append(Paragraph("No saved forecasts are available.", styles["body"]))

        host = section.get("host_telemetry") if isinstance(section.get("host_telemetry"), dict) else {}
        agent_metrics = [item for item in _items(host.get("metrics")) if isinstance(item, dict)]
        story.append(Paragraph("Monitoring-agent resource metrics", styles["h2"]))
        if agent_metrics:
            metric_rows = [_header_row(["Recorded (UTC)", "CPU", "Memory", "Disk", "Uptime"], styles)]
            for item in agent_metrics[:20]:
                metric_rows.append([
                    _cell(_date(item.get("recorded_at")), styles),
                    _cell(_percent(item.get("cpu_percent")), styles),
                    _cell(_percent(item.get("memory_percent")), styles),
                    _cell(_percent(item.get("disk_percent")), styles),
                    _cell(f"{item.get('uptime_seconds')} s" if item.get("uptime_seconds") is not None else None, styles),
                ])
            story.append(_table(metric_rows, [doc.width * ratio for ratio in (0.30, 0.15, 0.17, 0.15, 0.23)]))
        else:
            story.append(Paragraph("No monitoring-agent resource samples are stored for this website/server.", styles["body"]))
        if index < len(sections) - 1:
            story.append(Spacer(1, 10))

    story.extend([
        Spacer(1, 8),
        Paragraph(
            "Method note: this export uses only the saved report snapshot. It does not trigger new monitoring, PageSpeed, or Gemini requests. Forecasts and recommendations are advisory; only recorded measurements and incident fields are presented as evidence.",
            styles["small"],
        ),
    ])
    doc.build(story, onFirstPage=lambda canvas, page: _draw_page(canvas, page, title), onLaterPages=lambda canvas, page: _draw_page(canvas, page, title))
    return output.getvalue()


def report_filename(title: str, extension: str) -> str:
    slug = re.sub(r"[^A-Za-z0-9._-]+", "-", title.strip()).strip("-._").lower() or "rootlens-report"
    return f"{slug[:100]}.{extension}"


def _csv_cell(value: Any) -> Any:
    if value is None or isinstance(value, (bool, int, float)):
        return value
    text = str(value)
    if text.startswith(("\t", "\r", "\n")) or text.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + text
    return text


def render_report_csv(content: Any) -> str:
    saved_content = content if isinstance(content, dict) else {}
    output = io.StringIO(newline="")
    writer = csv.writer(output)

    def write_row(values: list[Any]) -> None:
        writer.writerow([_csv_cell(value) for value in values])

    write_row(["website", "recorded_at", "metric", "value", "unit", "status", "details"])
    for section in _items(saved_content.get("sections")):
        if not isinstance(section, dict):
            continue
        website = _text(section.get("website"), "Unnamed website/server")
        for sample in _items(section.get("availability_samples")):
            if not isinstance(sample, dict) or sample.get("simulated"):
                continue
            timestamp = sample.get("checked_at", "")
            write_row([website, timestamp, "availability", "up" if sample.get("is_up") is True else "down" if sample.get("is_up") is False else "", "", "", ""])
            for key, unit in (("response_time_ms", "ms"), ("http_status", "code"), ("dns_ok", ""), ("tls_valid", "")):
                value = sample.get(key)
                if value is not None:
                    write_row([website, timestamp, key, value, unit, "", ""])
        for check in _items(section.get("security_checks")):
            if not isinstance(check, dict):
                continue
            timestamp = check.get("checked_at", "")
            for key in ("https_available", "redirects_to_https", "cert_valid", "days_until_expiry"):
                value = check.get(key)
                if value is not None:
                    write_row([website, timestamp, key, value, "days" if key == "days_until_expiry" else "", "", ""])
            headers = check.get("headers")
            if isinstance(headers, dict):
                for name, value in headers.items():
                    write_row([website, timestamp, f"security_header:{name}", "present" if value else "missing", "", "", ""])
        for incident in _items(section.get("incidents")):
            if isinstance(incident, dict) and not incident.get("simulated"):
                write_row([
                    website,
                    incident.get("detected_at", ""),
                    "incident",
                    incident.get("public_id", ""),
                    "",
                    incident.get("status", ""),
                    f"{incident.get('severity', '')}: {incident.get('title', '')}",
                ])
        for result in _items(section.get("pagespeed_results")):
            if isinstance(result, dict):
                for key in ("performance_score", "accessibility_score", "seo_score", "best_practices_score", "lcp_ms", "cls", "inp_ms", "fcp_ms", "tbt_ms"):
                    value = result.get(key)
                    if value is not None:
                        write_row([website, result.get("fetched_at", ""), key, value, "ms" if key.endswith("_ms") else "", "available" if result.get("available") else "unavailable", result.get("strategy", "")])
        host = section.get("host_telemetry") if isinstance(section.get("host_telemetry"), dict) else {}
        for metric in _items(host.get("metrics")):
            if isinstance(metric, dict):
                for key, unit in (("cpu_percent", "%"), ("memory_percent", "%"), ("disk_percent", "%"), ("uptime_seconds", "s")):
                    value = metric.get(key)
                    if value is not None:
                        write_row([website, metric.get("recorded_at", ""), key, value, unit, "", metric.get("agent_name", "")])
        for record_type, key in (("anomaly", "ml_anomalies"), ("forecast", "forecasts")):
            for record in _items(section.get(key)):
                if isinstance(record, dict) and record.get("value") is not None:
                    write_row([website, record.get("detected_at", ""), record.get("metric", record_type), record["value"], "", record_type, record.get("method", "")])
    return output.getvalue()
