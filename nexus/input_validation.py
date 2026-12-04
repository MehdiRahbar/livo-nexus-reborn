"""Authoritative field-level input validation for Studio and pure-tool workflows.
Validates CSV structure/bounds and UTF-8 text word count/length limits before any session or history write.
"""
import csv
import io
import re

from .config_audit import parse_config_bytes
from .file_tools import MAX_INPUT

MAX_CSV_ROWS = 2000
MAX_CSV_ITEM_LEN = 100
MAX_CSV_INT_DIGITS = 9
MAX_TEXT_WORDS = 16000
MAX_TEXT_WORD_LEN = 128


def tokenize_words(text):
    """Extract lowercase Unicode word tokens (letters/digits plus combining marks) matching pure-tool behavior."""
    from .file_tools import tokenize
    return tokenize(text.casefold())


def validate_csv_bytes(raw):
    """Validate bounded CSV bytes and raise ValueError with explicit row/column feedback."""
    if not isinstance(raw, bytes):
        raise ValueError("CSV input must be encoded bytes.")
    if len(raw) > MAX_INPUT:
        raise ValueError(f"CSV input is {len(raw):,} bytes, exceeding the {MAX_INPUT:,}-byte (128 KB) limit.")
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValueError("CSV input must be valid UTF-8 text.") from exc
    if not text.strip():
        raise ValueError("CSV input cannot be empty. Provide header 'item,amount_cents' and data rows.")
    try:
        reader = csv.reader(io.StringIO(text, newline=""), strict=True)
        header = next(reader, None)
        if header != ["item", "amount_cents"]:
            got = ",".join(header) if header else "(missing)"
            raise ValueError(f"CSV header must be exactly 'item,amount_cents' (got '{got}').")
        count = 0
        for row_num, row in enumerate(reader, start=2):
            if not row:
                # Fully blank lines (e.g. a trailing newline pasted from an editor) carry no data.
                continue
            if len(row) != 2:
                raise ValueError(f"CSV row {row_num}: expected 2 columns (item,amount_cents), found {len(row)}.")
            name, amount = row[0].strip(), row[1]
            if not name:
                raise ValueError(f"CSV row {row_num}: item name cannot be empty.")
            if len(row[0]) > MAX_CSV_ITEM_LEN:
                raise ValueError(f"CSV row {row_num}: item name exceeds {MAX_CSV_ITEM_LEN} characters.")
            if not re.fullmatch(rf"-?[0-9]{{1,{MAX_CSV_INT_DIGITS}}}", amount):
                raise ValueError(
                    f"CSV row {row_num}: amount_cents '{amount[:24]}' must be a whole integer up to {MAX_CSV_INT_DIGITS} digits."
                )
            count += 1
            if count > MAX_CSV_ROWS:
                raise ValueError(f"CSV input exceeds the {MAX_CSV_ROWS:,}-row limit.")
    except csv.Error as exc:
        raise ValueError(f"Malformed CSV syntax: {exc}.") from exc


def validate_text_bytes(raw, *, allow_empty=False):
    """Validate UTF-8 text word count and max token length before workflow execution."""
    if not isinstance(raw, bytes):
        raise ValueError("Text input must be encoded bytes.")
    if len(raw) > MAX_INPUT:
        raise ValueError(f"Text input is {len(raw):,} bytes, exceeding the {MAX_INPUT:,}-byte (128 KB) limit.")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError("Text input must be valid UTF-8 text.") from exc
    if not allow_empty and not text.strip():
        raise ValueError("Text input cannot be empty. Enter UTF-8 words to analyze.")
    words = tokenize_words(text)
    if len(words) > MAX_TEXT_WORDS:
        raise ValueError(f"Text input contains {len(words):,} words, exceeding the {MAX_TEXT_WORDS:,}-word limit.")
    overlong = next((w for w in words if len(w) > MAX_TEXT_WORD_LEN), None)
    if overlong is not None:
        raise ValueError(
            f"Text input contains a word of {len(overlong)} characters, exceeding the {MAX_TEXT_WORD_LEN}-character limit."
        )


def validate_config_bytes(raw):
    """Validate bounded JSON configuration bytes before execution or approval storage."""
    if not isinstance(raw, bytes):
        raise ValueError("Config input must be encoded bytes.")
    if len(raw) > MAX_INPUT:
        raise ValueError(f"Config input is {len(raw):,} bytes, exceeding the {MAX_INPUT:,}-byte (128 KB) limit.")
    parse_config_bytes(raw)


def validate_studio_input(kind, raw):
    """Validate interactive Studio submission before creating a run folder or approval entry."""
    if kind == "csv":
        validate_csv_bytes(raw)
        return
    if kind == "text":
        validate_text_bytes(raw, allow_empty=False)
        return
    if kind == "config":
        validate_config_bytes(raw)
        return
    raise ValueError("Unsupported workflow type.")
