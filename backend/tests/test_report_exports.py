from __future__ import annotations

import csv
import re
from io import StringIO

import pytest

from app.services.report_exports import render_report_csv, render_report_pdf


def _pdf_page_count(data: bytes) -> int:
    return len(re.findall(rb"/Type\s*/Page\b", data))


def test_pdf_handles_missing_data_without_blank_pages():
    pdf = render_report_pdf(
        "Website health report",
        "2026-12-03T08:00:00+00:00",
        {"reporting_period": {"start": None, "end": None}, "sections": []},
    )

    assert pdf.startswith(b"%PDF-")
    assert _pdf_page_count(pdf) == 1


def test_pdf_renders_standalone_server_metrics_without_site_availability():
    pdf = render_report_pdf(
        "Server resource report",
        "2026-12-03T08:00:00+00:00",
        {
            "reporting_period": {"start": "2026-12-03T08:00:00+00:00", "end": "2026-12-03T08:00:00+00:00"},
            "sections": [
                {
                    "kind": "server",
                    "website": "Standalone server",
                    "url": None,
                    "status": "unknown",
                    "samples": 0,
                    "uptime_percent": None,
                    "availability_samples": [],
                    "incidents": [],
                    "host_telemetry": {
                        "sample_count": 1,
                        "agents": [{"name": "Standalone server"}],
                        "metrics": [
                            {
                                "recorded_at": "2026-12-03T08:00:00+00:00",
                                "cpu_percent": 18,
                                "memory_percent": 42,
                                "disk_percent": 61,
                                "uptime_seconds": 7200,
                            }
                        ],
                    },
                }
            ],
        },
    )

    assert pdf.startswith(b"%PDF-")
    assert _pdf_page_count(pdf) >= 1


def test_pdf_renders_response_chart_and_paginates_long_saved_report():
    samples = [
        {
            "checked_at": f"2026-12-{(index % 28) + 1:02d}T08:00:00+00:00",
            "is_up": index % 9 != 0,
            "http_status": 200 if index % 9 else 503,
            "response_time_ms": 80 + index * 6,
            "dns_ok": True,
            "tls_valid": True,
        }
        for index in range(60)
    ]
    incidents = [
        {
            "public_id": f"INC-{index:04d}",
            "title": f"Stored incident {index}",
            "severity": "high" if index % 2 else "medium",
            "status": "resolved",
            "detected_at": "2026-12-03T08:00:00+00:00",
            "symptoms": ["Stored observation " + ("evidence " * 18)],
            "evidence": {"http_status": 503, "note": "Recorded value"},
        }
        for index in range(30)
    ]
    pdf = render_report_pdf(
        "Long website report",
        "2026-12-03T08:00:00+00:00",
        {
            "reporting_period": {
                "start": samples[0]["checked_at"],
                "end": samples[-1]["checked_at"],
            },
            "sections": [
                {
                    "website": "Example monitored service",
                    "url": "https://example.test",
                    "status": "healthy",
                    "samples": len(samples),
                    "uptime_percent": 90,
                    "availability_samples": samples,
                    "incidents": incidents,
                    "security_checks": [],
                    "pagespeed_results": [],
                    "rca": [],
                    "ai_insights": [],
                    "ml_anomalies": [],
                    "forecasts": [],
                    "host_telemetry": {"sample_count": 0, "metrics": []},
                }
            ],
        },
    )

    assert pdf.startswith(b"%PDF-")
    assert _pdf_page_count(pdf) >= 2
    assert len(pdf) > 5000


def test_csv_omits_unavailable_measurements_instead_of_inventing_values():
    data = render_report_csv(
        {
            "sections": [
                {
                    "website": "Example site",
                    "availability_samples": [
                        {
                            "checked_at": "2026-12-03T08:00:00+00:00",
                            "is_up": True,
                            "response_time_ms": None,
                            "dns_ok": True,
                        }
                    ],
                    "pagespeed_results": [],
                }
            ]
        }
    )
    rows = list(csv.DictReader(StringIO(data)))

    assert any(row["metric"] == "availability" and row["value"] == "up" for row in rows)
    assert not any(row["metric"] == "response_time_ms" for row in rows)


@pytest.mark.parametrize(
    "value",
    [
        "=1+1",
        "+1+1",
        "-1+1",
        "@SUM(1,1)",
        "\t=1+1",
        "\r=1+1",
        "\n=1+1",
        "\tplain text",
        "\rplain text",
        "\nplain text",
        " =1+1",
        " \t=1+1",
        "\u00a0=1+1",
        ' =HYPERLINK("https://example.test","open"),\r\nnext line',
    ],
)
def test_csv_neutralizes_formula_prefixes_and_whitespace_bypasses(value):
    data = render_report_csv(
        {
            "sections": [
                {
                    "website": value,
                    "availability_samples": [
                        {
                            "checked_at": value,
                            "response_time_ms": value,
                        }
                    ],
                }
            ]
        }
    )
    rows = list(csv.DictReader(StringIO(data)))

    assert rows[0]["website"] == "'" + value
    assert rows[0]["recorded_at"] == "'" + value
    assert rows[1]["value"] == "'" + value


def test_csv_preserves_normal_unicode_multiline_text_empty_cells_and_numbers():
    text = 'München, "example"\nsecond line'
    data = render_report_csv(
        {
            "sections": [
                {
                    "website": text,
                    "availability_samples": [
                        {
                            "checked_at": text,
                            "response_time_ms": -12.5,
                            "http_status": 204,
                        }
                    ],
                }
            ]
        }
    )
    rows = list(csv.DictReader(StringIO(data)))

    assert rows[0]["website"] == text
    assert rows[0]["recorded_at"] == text
    assert rows[0]["unit"] == ""
    assert rows[1]["value"] == "-12.5"
    assert rows[2]["value"] == "204"
