"""Verbatim copy of MiroFish's seed chunker, for offline verification.

Source: https://github.com/666ghj/MiroFish
Commit: 4ebb2ed6e9d33e12b6c06e59789ca6a14cd74661
File:   backend/app/utils/file_parser.py, lines 161-202 (split_text_into_chunks)
Config: backend/app/config.py:42-44 (DEFAULT_CHUNK_SIZE = 500, DEFAULT_CHUNK_OVERLAP = 50)

Copied so the test suite can prove chunk safety without cloning MiroFish in CI.
Do not "improve" this function: it must keep behaving exactly like the upstream
one. Phase 7 of the finalization CP re-ran the tests against the real upstream
module to confirm both produce identical chunk boundaries.
"""

from __future__ import annotations

from typing import List


def split_text_into_chunks(
    text: str,
    chunk_size: int = 500,
    overlap: int = 50,
) -> List[str]:
    if len(text) <= chunk_size:
        return [text] if text.strip() else []

    chunks = []
    start = 0

    while start < len(text):
        end = start + chunk_size

        if end < len(text):
            for sep in ['。', '！', '？', '.\n', '!\n', '?\n', '\n\n', '. ', '! ', '? ']:
                last_sep = text[start:end].rfind(sep)
                if last_sep != -1 and last_sep > chunk_size * 0.3:
                    end = start + last_sep + len(sep)
                    break

        chunk = text[start:end].strip()
        if chunk:
            chunks.append(chunk)

        start = end - overlap if end < len(text) else len(text)

    return chunks
