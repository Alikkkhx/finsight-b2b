"""Bounded structural validation and sampling for verified CSV bytes."""

import csv
import re
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from io import TextIOWrapper
from time import monotonic
from typing import BinaryIO, Literal

CSV_DELIMITERS = (",", ";", "\t")
CsvDelimiter = Literal["comma", "semicolon", "tab"]
CSV_DELIMITER_CHARS: dict[CsvDelimiter, str] = {"comma": ",", "semicolon": ";", "tab": "\t"}
MAX_ROWS = 100_000
MAX_COLUMNS = 64
SAMPLE_ROWS = 20
MAX_PREVIEW_CELL_CHARS = 128
# A logical record can span physical lines. The ceiling also keeps each field
# within the stdlib's default field limit without changing process-global state.
MAX_RECORD_CHARS = 128 * 1024

CsvPreviewCode = Literal["INVALID_CSV", "CSV_LIMIT_EXCEEDED", "PREVIEW_TIMEOUT"]

# Surrogate escapes mark invalid UTF-8 bytes on the physical line that contains
# them. This avoids attributing a decoder read-ahead error to an earlier record.
_INVALID_TEXT = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f\udc80-\udcff]")
_HEADER_LINE_BREAK = re.compile(r"[\r\n\u2028\u2029]")


def _record_pattern(delimiter: str) -> re.Pattern[str]:
    separator = re.escape(delimiter)
    quoted = r'"(?:[^"]++|"")*+"'
    unquoted = rf'[^{separator}"\r\n]*+'
    cell = f"(?:{quoted}|{unquoted})"
    return re.compile(rf"{cell}(?:{separator}{cell})*+(?:\r\n|\r|\n)?")


_RECORD_PATTERNS = {delimiter: _record_pattern(delimiter) for delimiter in CSV_DELIMITERS}


class CsvPreviewError(ValueError):
    """A safe error code and one-based logical record number, including the header."""

    def __init__(self, code: CsvPreviewCode, row: int):
        super().__init__(code)
        self.code = code
        self.row = row


@dataclass(frozen=True, slots=True)
class CsvPreview:
    columns: tuple[str, ...] = field(repr=False)
    row_count: int
    rows: tuple[tuple[str, ...], ...] = field(repr=False)
    cells_truncated: bool


class _RecordLines:
    """Feed csv.reader physical lines from one bounded logical record at a time."""

    def __init__(self, source: TextIOWrapper, delimiter: str, deadline: float | None):
        self._source = source
        self._pattern = _RECORD_PATTERNS[delimiter]
        self._deadline = deadline
        self._row = 1
        self._length = 0
        self._quoted_lines: list[str] = []

    def _check_deadline(self) -> None:
        if self._deadline is not None and monotonic() >= self._deadline:
            raise CsvPreviewError("PREVIEW_TIMEOUT", self._row)

    def __iter__(self) -> Iterator[str]:
        return self

    def __next__(self) -> str:
        self._check_deadline()
        remaining = MAX_RECORD_CHARS - self._length
        line = self._source.readline(remaining + 1)
        if not line:
            raise StopIteration
        if len(line) > remaining:
            raise CsvPreviewError("CSV_LIMIT_EXCEEDED", self._row)
        if _INVALID_TEXT.search(line):
            raise CsvPreviewError("INVALID_CSV", self._row)
        self._length += len(line)
        if self._quoted_lines or '"' in line:
            self._quoted_lines.append(line)
        return line

    def read_record(self, reader: Iterator[list[str]], row: int) -> list[str] | None:
        self._row = row
        self._length = 0
        self._quoted_lines.clear()
        try:
            values = next(reader, None)
        except csv.Error, UnicodeError:
            raise CsvPreviewError("INVALID_CSV", row) from None
        # csv.reader(strict=True) still accepts a bare quote in an unquoted
        # field. Verify the lexical rules on records that contain quotes.
        if self._quoted_lines and not self._pattern.fullmatch("".join(self._quoted_lines)):
            raise CsvPreviewError("INVALID_CSV", row)
        self._check_deadline()
        return values


def _header(columns: list[str] | None, max_columns: int) -> tuple[str, ...]:
    if not columns:
        raise CsvPreviewError("INVALID_CSV", 1)
    if len(columns) > max_columns or any(len(name) > MAX_PREVIEW_CELL_CHARS for name in columns):
        raise CsvPreviewError("CSV_LIMIT_EXCEEDED", 1)
    names = {name.strip() for name in columns}
    if (
        "" in names
        or len(names) != len(columns)
        or any(_HEADER_LINE_BREAK.search(c) for c in columns)
    ):
        raise CsvPreviewError("INVALID_CSV", 1)
    return tuple(columns)


@contextmanager
def csv_records(
    source: BinaryIO,
    delimiter: str,
    *,
    max_rows: int,
    max_columns: int,
    deadline: float | None,
) -> Iterator[tuple[tuple[str, ...], Iterator[list[str]]]]:
    """Stream all bounded logical records while the binary source remains open."""
    if delimiter not in CSV_DELIMITERS:
        raise CsvPreviewError("INVALID_CSV", 1)
    if not 0 <= max_rows <= MAX_ROWS or not 1 <= max_columns <= MAX_COLUMNS:
        raise ValueError("CSV limits must stay within the supported bounds")

    stream = TextIOWrapper(source, encoding="utf-8-sig", errors="surrogateescape", newline="")
    try:
        lines = _RecordLines(stream, delimiter, deadline)
        reader = csv.reader(lines, delimiter=delimiter, strict=True)
        columns = _header(lines.read_record(reader, 1), max_columns)

        def records() -> Iterator[list[str]]:
            row = 2
            while (values := lines.read_record(reader, row)) is not None:
                if row - 1 > max_rows or len(values) > max_columns:
                    raise CsvPreviewError("CSV_LIMIT_EXCEEDED", row)
                if len(values) != len(columns):
                    raise CsvPreviewError("INVALID_CSV", row)
                yield values
                row += 1

        yield columns, records()
    finally:
        stream.detach()


def read_csv_preview(
    source: BinaryIO,
    delimiter: str,
    *,
    include_rows: bool,
    max_rows: int = MAX_ROWS,
    max_columns: int = MAX_COLUMNS,
    deadline: float | None = None,
) -> CsvPreview:
    """Validate every record while retaining only the header and a bounded sample."""
    with csv_records(
        source, delimiter, max_rows=max_rows, max_columns=max_columns, deadline=deadline
    ) as (columns, records):
        rows = []
        row_count = 0
        cells_truncated = False
        for values in records:
            row_count += 1
            if include_rows and len(rows) < SAMPLE_ROWS:
                cells_truncated = cells_truncated or any(
                    len(value) > MAX_PREVIEW_CELL_CHARS for value in values
                )
                rows.append(tuple(value[:MAX_PREVIEW_CELL_CHARS] for value in values))
        return CsvPreview(columns, row_count, tuple(rows), cells_truncated)
