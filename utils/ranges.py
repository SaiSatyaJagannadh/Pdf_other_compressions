"""Page-range parsing: '1-3,5,7-9' -> zero-based page indexes."""
from __future__ import annotations

import re

from utils.errors import UserError

_TOKEN = re.compile(r"(\d*)\s*-\s*(\d*)|(\d+)")


def parse_groups(text: str, page_count: int) -> list[list[int]]:
    """Return one list of zero-based pages per comma-separated part.

    Supports '5', '2-4', '8-' (to the end), '-3' (from the start) and '4-2' (reversed).
    """
    groups: list[list[int]] = []
    for part in re.sub("[\u2012-\u2015\u2212]", "-", text).split(","):
        part = part.strip()
        if not part:
            continue
        match = _TOKEN.fullmatch(part)
        if match is None or part == "-":
            raise UserError(f'"{part}" is not a valid page range. Use a format like 1-3,5,7-9.')
        first, last, single = match.groups()
        start = int(single or first or 1)
        end = int(single or last or page_count)
        for page in (start, end):
            if not 1 <= page <= page_count:
                raise UserError(f"Page {page} does not exist. This PDF has {page_count} page(s).")
        step = 1 if end >= start else -1
        groups.append([p - 1 for p in range(start, end + step, step)])
    if not groups:
        raise UserError("Enter at least one page, for example 1-3,5,7-9.")
    return groups


def parse_pages(text: str, page_count: int) -> list[int]:
    """Flat list of zero-based pages in the order written, duplicates removed."""
    return list(dict.fromkeys(p for group in parse_groups(text, page_count) for p in group))


def every_n(page_count: int, n: int) -> list[list[int]]:
    """Split page_count pages into consecutive chunks of n."""
    if n < 1:
        raise UserError("Pages per file must be at least 1.")
    return [list(range(i, min(i + n, page_count))) for i in range(0, page_count, n)]
