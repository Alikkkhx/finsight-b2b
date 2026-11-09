"""Structural CSV bounds and sample disclosure are independent of storage."""

import csv
from io import BytesIO

import pytest
from app.modules.datasets import csv_preview
from app.modules.datasets.csv_preview import (
    MAX_COLUMNS,
    MAX_PREVIEW_CELL_CHARS,
    MAX_RECORD_CHARS,
    SAMPLE_ROWS,
    CsvPreviewError,
    read_csv_preview,
)


@pytest.mark.parametrize("delimiter", [",", ";", "\t"])
@pytest.mark.parametrize("newline", ["\n", "\r\n", "\r"])
def test_preserves_text_quotes_line_endings_and_utf8_bom(delimiter, newline):
    payload = (
        f"имя{delimiter}значение{newline}"
        f'0001{delimiter}"строка{newline}с ""кавычками"""{newline}'
        f'0002{delimiter}"значение{delimiter}целое"'
    ).encode("utf-8-sig")
    source = BytesIO(payload)
    result = read_csv_preview(source, delimiter, include_rows=True)

    assert result.columns == ("имя", "значение")
    assert result.row_count == 2
    assert result.rows == (
        ("0001", f'строка{newline}с "кавычками"'),
        ("0002", f"значение{delimiter}целое"),
    )
    assert not result.cells_truncated
    assert not source.closed


def test_sample_is_bounded_but_count_covers_every_record():
    long_value = "Ж" * (MAX_PREVIEW_CELL_CHARS + 1)
    payload = "value\n" + long_value + "\n" + "".join(f"{i:04d}\n" for i in range(21))
    result = read_csv_preview(BytesIO(payload.encode()), ",", include_rows=True)

    assert result.row_count == 22
    assert len(result.rows) == SAMPLE_ROWS
    assert result.rows[0] == ("Ж" * MAX_PREVIEW_CELL_CHARS,)
    assert result.rows[-1] == ("0018",)
    assert result.cells_truncated
    assert long_value not in repr(result)


def test_metadata_only_omits_all_values_and_truncation_information():
    payload = b"id,amount\nrow-identifier," + b"x" * (MAX_PREVIEW_CELL_CHARS + 1)
    result = read_csv_preview(BytesIO(payload), ",", include_rows=False)

    assert result.columns == ("id", "amount")
    assert result.row_count == 1
    assert result.rows == ()
    assert not result.cells_truncated
    assert "row-identifier" not in repr(result)


def test_header_only_and_empty_values_are_structurally_valid():
    assert read_csv_preview(BytesIO(b"id,amount"), ",", include_rows=True).row_count == 0
    result = read_csv_preview(BytesIO(b'id,amount\n,""\n'), ",", include_rows=True)
    assert result.rows == (("", ""),)


@pytest.mark.parametrize(
    "payload,row",
    [
        (b"", 1),
        (b"\xef\xbb\xbf", 1),
        (b"\n", 1),
        (b"id, \n", 1),
        (b"id,id\n", 1),
        (b"id, id \n", 1),
        (b'"id\nother",amount\n', 1),
        ('"id\u2028other",amount\n'.encode(), 1),
        (b'id,amount\n"missing,1\n', 2),
        (b'id,amount\n"value"extra,1\n', 2),
        (b'id,amount\nbare"quote,1\n', 2),
        (b'id,amount\n "value",1\n', 2),
        (b"id,amount\n1\n", 2),
        (b"id,amount\n1,2,3\n", 2),
        (b"id,amount\n\n", 2),
        (b"id,amount\n1,2\n\xff,3\n", 3),
        (b"id,amount\n1,2\n\xef\xbb,3\n", 3),
        (b"id,amount\n1,2\n\xc2\x85,3\n", 3),
        (b'id,amount\n"1\n\x00",2\n', 2),
    ],
)
def test_malformed_content_has_a_safe_logical_record_number(payload, row):
    with pytest.raises(CsvPreviewError, match="^INVALID_CSV$") as failure:
        read_csv_preview(BytesIO(payload), ",", include_rows=False)
    assert failure.value.code == "INVALID_CSV"
    assert failure.value.row == row


def test_bad_record_after_sample_still_blocks_preview():
    payload = b"id,amount\n" + b"one,1\n" * SAMPLE_ROWS + b"too-few-columns\n"
    with pytest.raises(CsvPreviewError, match="^INVALID_CSV$") as failure:
        read_csv_preview(BytesIO(payload), ",", include_rows=True)
    assert failure.value.row == SAMPLE_ROWS + 2


@pytest.mark.parametrize(
    "payload,limits,row",
    [
        (b"id\n1\n2\n", {"max_rows": 1}, 3),
        (b"id,amount\n1,2\n", {"max_columns": 1}, 1),
        (b"id\n1,2\n", {"max_columns": 1}, 2),
        (b"a" * (MAX_PREVIEW_CELL_CHARS + 1), {}, 1),
        (",".join(f"c{i}" for i in range(MAX_COLUMNS + 1)).encode(), {}, 1),
        (b"id\n" + b"," * (MAX_RECORD_CHARS + 1), {}, 2),
        (b'id\n"' + b"one\n" * (MAX_RECORD_CHARS // 4) + b'"\n', {}, 2),
    ],
)
def test_limits_apply_before_returning_any_preview(payload, limits, row):
    with pytest.raises(CsvPreviewError, match="^CSV_LIMIT_EXCEEDED$") as failure:
        read_csv_preview(BytesIO(payload), ",", include_rows=False, **limits)
    assert failure.value.row == row


def test_exact_record_limit_preserves_stdlib_field_size_setting():
    original_limit = csv.field_size_limit()
    payload = b"id\n" + b"x" * (MAX_RECORD_CHARS - 1) + b"\n"
    result = read_csv_preview(BytesIO(payload), ",", include_rows=True)

    assert result.row_count == 1
    assert result.rows == (("x" * MAX_PREVIEW_CELL_CHARS,),)
    assert csv.field_size_limit() == original_limit


def test_unknown_delimiter_is_not_guessed():
    with pytest.raises(CsvPreviewError, match="^INVALID_CSV$") as failure:
        read_csv_preview(BytesIO(b"a|b\n1|2\n"), "|", include_rows=True)
    assert failure.value.row == 1


def test_deadline_reports_record_being_read(monkeypatch):
    clock = iter([0.0, 0.0, 1.0])
    monkeypatch.setattr(csv_preview, "monotonic", lambda: next(clock))
    with pytest.raises(CsvPreviewError, match="^PREVIEW_TIMEOUT$") as failure:
        read_csv_preview(BytesIO(b"id\n1\n"), ",", include_rows=True, deadline=1.0)
    assert failure.value.row == 2
