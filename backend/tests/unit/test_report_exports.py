import csv
import io
from datetime import UTC, datetime, timedelta

import pytest

from app.models.enums import DeliveryStatus
from app.schemas.report import DeliveryReportRow
from app.services.report_exports import build_csv, build_pdf, neutralize

NOW = datetime(2026, 11, 24, 10, 0, tzinfo=UTC)


def make_row(**changes) -> DeliveryReportRow:
    values = dict(
        delivery_id=1, reference="LIV-000001", status=DeliveryStatus.LIVREE,
        date_souhaitee=NOW, driver_nom="Jean Kouassi", vehicle_plate="1234AB01",
        started_at=NOW, ended_at=NOW + timedelta(minutes=30), is_late=False,
        delay_minutes=None, motif=None,
    )
    values.update(changes)
    return DeliveryReportRow(**values)


@pytest.mark.parametrize("value", ["=1+1", "+SUM(A1)", "-2+3", "@cmd", "\t=1", "\r=1", "\n=1", "＝1+1"])
def test_formula_prefixes_are_neutralized(value):
    assert neutralize(value) == "'" + value


@pytest.mark.parametrize("value", ["Jean Kouassi", "", "1234AB01", "a=b", "Échec"])
def test_harmless_text_is_left_alone(value):
    assert neutralize(value) == value


def parse(content: bytes, delimiter=";"):
    text = content.decode("utf-8")
    assert text.startswith("\ufeff")  # BOM : Excel reconnaît l'UTF-8
    return list(csv.reader(io.StringIO(text.lstrip("\ufeff")), delimiter=delimiter))


def test_csv_has_header_labels_and_quotes_delimiters():
    row = make_row(motif='Client absent; a dit "revenez demain"', driver_nom="Awa; Traoré")
    rows = parse(build_csv([row], ";"))
    assert rows[0][0] == "Référence"
    assert len(rows) == 2
    assert rows[1][1] == "Livrée"
    assert rows[1][3] == "Awa; Traoré"  # le séparateur dans une valeur ne casse pas les colonnes
    assert rows[1][8] == 'Client absent; a dit "revenez demain"'
    assert rows[1][2] == "2026-11-24 10:00"


def test_csv_neutralizes_every_text_cell():
    row = make_row(driver_nom='=HYPERLINK("http://evil.example")', motif="@SUM(1+1)")
    cells = parse(build_csv([row], ";"))[1]
    assert cells[3] == "'=HYPERLINK(\"http://evil.example\")"
    assert cells[8] == "'@SUM(1+1)"
    assert not any(cell.startswith(("=", "+", "-", "@", "\t", "\r", "\n")) for cell in cells)


def test_csv_supports_the_comma_delimiter():
    rows = parse(build_csv([make_row(), make_row(delivery_id=2, reference="LIV-000002")], ","), ",")
    assert [row[0] for row in rows[1:]] == ["LIV-000001", "LIV-000002"]


def test_late_deliveries_are_flagged():
    row = make_row(status=DeliveryStatus.EN_ATTENTE, is_late=True, delay_minutes=75)
    assert parse(build_csv([row], ";"))[1][7] == "oui (75 min)"


def test_pdf_is_a_valid_document_even_with_hostile_or_exotic_text():
    hostile = "Échec <b>gras</b> & <font color='red'>rouge</font> <img src='http://evil.example/x.png'/> 😀 日本語"
    rows = [make_row(motif=hostile, driver_nom=hostile)] + [make_row(delivery_id=i) for i in range(2, 80)]
    pdf = build_pdf(rows, generated_at=NOW, subtitle="Période : test <script>")
    assert pdf.startswith(b"%PDF")
    assert b"%%EOF" in pdf[-64:]


def test_pdf_without_rows_is_still_valid():
    pdf = build_pdf([], generated_at=NOW, subtitle="Période : test.")
    assert pdf.startswith(b"%PDF")