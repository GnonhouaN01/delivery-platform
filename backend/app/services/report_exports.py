import csv
import io
from collections import Counter
from datetime import UTC, datetime
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.models.enums import DeliveryStatus
from app.schemas.report import DeliveryReportRow

STATUS_LABELS = {
    DeliveryStatus.EN_ATTENTE: "En attente",
    DeliveryStatus.AFFECTEE: "Affectée",
    DeliveryStatus.EN_COURS: "En cours",
    DeliveryStatus.LIVREE: "Livrée",
    DeliveryStatus.ECHEC: "Échec",
    DeliveryStatus.ANNULEE: "Annulée",
}

HEADERS = [
    "Référence",
    "Statut",
    "Date souhaitée (UTC)",
    "Livreur",
    "Véhicule",
    "Début mission (UTC)",
    "Fin mission (UTC)",
    "En retard",
    "Motif",
]

# OWASP : une cellule qui commence par l'un de ces caractères peut être exécutée
# comme une formule par Excel ou LibreOffice (y compris les variantes pleine largeur).
_FORMULA_STARTS = "=+-@\t\r\n＝＋－＠"


def neutralize(value: str) -> str:
    """Préfixe d'une apostrophe toute cellule de texte qui pourrait devenir une formule."""
    if value and value[0] in _FORMULA_STARTS:
        return "'" + value
    return value


def _fmt(moment: datetime | None) -> str:
    return moment.astimezone(UTC).strftime("%Y-%m-%d %H:%M") if moment else ""


def _late_text(row: DeliveryReportRow) -> str:
    return f"oui ({row.delay_minutes} min)" if row.is_late else "non"


# --- CSV ---------------------------------------------------------------------


def build_csv(rows: list[DeliveryReportRow], delimiter: str) -> bytes:
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, delimiter=delimiter, lineterminator="\r\n")
    writer.writerow(HEADERS)
    for row in rows:
        # Tout texte saisi par un utilisateur (nom, motif...) passe par neutralize().
        writer.writerow(
            [
                neutralize(row.reference),
                neutralize(STATUS_LABELS[row.status]),
                _fmt(row.date_souhaitee),
                neutralize(row.driver_nom or ""),
                neutralize(row.vehicle_plate or ""),
                _fmt(row.started_at),
                _fmt(row.ended_at),
                _late_text(row),
                neutralize(row.motif or ""),
            ]
        )
    # BOM UTF-8 : Excel reconnaît ainsi l'encodage et affiche correctement les accents.
    return ("\ufeff" + buffer.getvalue()).encode("utf-8")


# --- PDF ---------------------------------------------------------------------


def _pdf_text(value: str) -> str:
    """Texte sûr pour la police standard : les caractères hors Latin-1/cp1252 deviennent '?'."""
    return value.encode("cp1252", errors="replace").decode("cp1252")


def _cell(value: str, max_chars: int) -> str:
    text = _pdf_text(" ".join(value.split()))  # une seule ligne : pas de retour à la ligne
    return text if len(text) <= max_chars else text[: max_chars - 1] + "…"


def _footer(canvas, doc) -> None:
    width = landscape(A4)[0]
    canvas.saveState()
    canvas.setFont("Helvetica", 7)
    canvas.setFillColor(colors.grey)
    canvas.drawString(1.2 * cm, 0.8 * cm, "Document confidentiel : usage interne (donnees d'exploitation).")
    canvas.drawRightString(width - 1.2 * cm, 0.8 * cm, f"Page {doc.page}")
    canvas.restoreState()


def build_pdf(rows: list[DeliveryReportRow], *, generated_at: datetime, subtitle: str) -> bytes:
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=landscape(A4),
        leftMargin=1.2 * cm,
        rightMargin=1.2 * cm,
        topMargin=1.4 * cm,
        bottomMargin=1.6 * cm,
        title="Rapport des livraisons",
        author="Plateforme de gestion des livraisons",
    )
    styles = getSampleStyleSheet()
    # Paragraph interprète des marqueurs : il ne reçoit que du texte échappé et maîtrisé.
    intro = f"Généré le {generated_at.astimezone(UTC):%Y-%m-%d %H:%M} UTC. {subtitle}"
    story = [
        Paragraph("Rapport des livraisons", styles["Title"]),
        Paragraph(escape(_pdf_text(intro)), styles["Normal"]),
        Spacer(1, 0.4 * cm),
    ]

    counts = Counter(row.status for row in rows)
    closed = counts[DeliveryStatus.LIVREE] + counts[DeliveryStatus.ECHEC]
    rate = f"{100 * counts[DeliveryStatus.LIVREE] / closed:.1f} %" if closed else "n/a"
    summary = Table(
        [
            [STATUS_LABELS[s] for s in DeliveryStatus] + ["Total", "Taux de réussite"],
            [str(counts[s]) for s in DeliveryStatus] + [str(len(rows)), rate],
        ],
        hAlign="LEFT",
    )
    summary.setStyle(
        TableStyle(
            [
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8),
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#EEF2F7")),
                ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#B8C4D2")),
                ("ALIGN", (0, 0), (-1, -1), "CENTER"),
            ]
        )
    )
    story += [summary, Spacer(1, 0.5 * cm)]

    if not rows:
        story.append(Paragraph("Aucune livraison ne correspond à ces critères.", styles["Normal"]))
    else:
        # Cellules = chaînes simples (texte brut, aucun marqueur interprété).
        data = [[_pdf_text(h) for h in HEADERS]]
        for row in rows:
            data.append(
                [
                    _cell(row.reference, 14),
                    _cell(STATUS_LABELS[row.status], 12),
                    _fmt(row.date_souhaitee),
                    _cell(row.driver_nom or "", 28),
                    _cell(row.vehicle_plate or "", 12),
                    _fmt(row.started_at),
                    _fmt(row.ended_at),
                    _cell(_late_text(row), 14),
                    _cell(row.motif or "", 32),
                ]
            )
        widths = [2.6, 2.2, 3.0, 4.4, 2.4, 3.0, 3.0, 2.4, 4.3]
        table = Table(data, colWidths=[w * cm for w in widths], repeatRows=1)
        table.setStyle(
            TableStyle(
                [
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, -1), 7),
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1F3A5F")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#EEF2F7")]),
                    ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#B8C4D2")),
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ]
            )
        )
        story.append(table)

    doc.build(story, onFirstPage=_footer, onLaterPages=_footer)
    return buffer.getvalue()