from __future__ import annotations

from io import BytesIO

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from .services import get_case, verify_custody_chain


def build_case_report(case_id: str) -> bytes:
    case = get_case(case_id)
    if not case:
        raise ValueError("Case not found")
    chain = verify_custody_chain(case_id)
    buffer = BytesIO()
    document = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=18 * mm,
        leftMargin=18 * mm,
        topMargin=18 * mm,
        bottomMargin=18 * mm,
        title=f"TrueTrace integrity report - {case['reference']}",
    )
    styles = getSampleStyleSheet()
    styles.add(
        ParagraphStyle(
            name="ReportTitle",
            parent=styles["Title"],
            fontName="Helvetica-Bold",
            fontSize=20,
            leading=24,
            textColor=colors.HexColor("#102A43"),
            alignment=TA_CENTER,
            spaceAfter=12,
        )
    )
    styles.add(
        ParagraphStyle(
            name="PlainStatus",
            parent=styles["Heading2"],
            fontSize=14,
            leading=18,
            textColor=colors.HexColor("#087E8B" if chain["valid"] else "#B42318"),
            alignment=TA_CENTER,
            spaceAfter=14,
        )
    )

    story = [
        Paragraph("TrueTrace Evidence Integrity Report", styles["ReportTitle"]),
        Paragraph(
            "The custody record is complete and internally consistent."
            if chain["valid"]
            else "The custody record contains a break that requires investigation.",
            styles["PlainStatus"],
        ),
        Table(
            [
                ["Case reference", case["reference"]],
                ["Case title", case["title"]],
                ["Status", case["status"].title()],
                ["Evidence items", str(len(case["evidence"]))],
                ["Custody events checked", str(chain["events_checked"])],
            ],
            colWidths=[45 * mm, 110 * mm],
            style=TableStyle(
                [
                    ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#EAF2F5")),
                    ("TEXTCOLOR", (0, 0), (0, -1), colors.HexColor("#102A43")),
                    ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
                    ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#B8C7D1")),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("PADDING", (0, 0), (-1, -1), 7),
                ]
            ),
        ),
        Spacer(1, 14),
        Paragraph("Evidence items", styles["Heading2"]),
    ]

    if case["evidence"]:
        evidence_rows = [["File", "Collected by", "SHA-256", "State"]]
        for item in case["evidence"]:
            evidence_rows.append(
                [
                    Paragraph(item["public_label"], styles["BodyText"]),
                    item["collector_id"],
                    Paragraph(item["sha256"][:20] + "...", styles["Code"]),
                    item["integrity_status"].title(),
                ]
            )
        story.append(
            Table(
                evidence_rows,
                colWidths=[55 * mm, 35 * mm, 45 * mm, 25 * mm],
                repeatRows=1,
                style=TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#102A43")),
                        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                        ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#C6D1D8")),
                        ("VALIGN", (0, 0), (-1, -1), "TOP"),
                        ("PADDING", (0, 0), (-1, -1), 6),
                    ]
                ),
            )
        )
    else:
        story.append(Paragraph("No evidence has been collected for this case.", styles["BodyText"]))

    story.extend([Spacer(1, 14), Paragraph("Chain of custody", styles["Heading2"])])
    event_rows = [["Time", "Handler", "Action", "What happened"]]
    for event in reversed(case["events"]):
        event_rows.append(
            [
                event["occurred_at"].replace("T", " ").replace("Z", " UTC"),
                event["actor_name"],
                event["action"].replace("_", " ").title(),
                Paragraph("Action recorded in the protected custody log.", styles["BodyText"]),
            ]
        )
    if len(event_rows) > 1:
        story.append(
            Table(
                event_rows,
                colWidths=[37 * mm, 35 * mm, 35 * mm, 53 * mm],
                repeatRows=1,
                style=TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#102A43")),
                        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                        ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#C6D1D8")),
                        ("VALIGN", (0, 0), (-1, -1), "TOP"),
                        ("PADDING", (0, 0), (-1, -1), 5),
                        ("FONTSIZE", (0, 1), (-1, -1), 8),
                    ]
                ),
            )
        )

    story.extend(
        [
            Spacer(1, 16),
            Paragraph("What this report proves", styles["Heading2"]),
            Paragraph(
                "This report checks whether the stored bytes, signed collection manifest and custody-event chain "
                "remain consistent with the record created at collection. It does not prove that the underlying "
                "scene or content was truthful before it was collected.",
                styles["BodyText"],
            ),
        ]
    )
    document.build(story)
    return buffer.getvalue()
