"""Shared input reader for explicit local artwork lyric studies."""
from pathlib import Path
import stat


def read_lyric_input(path, *, max_bytes, max_lines, max_line_chars, regular_file_message):
    """Return source bytes and decoded lines; retain caller-specific limits."""
    path = Path(path)
    if not stat.S_ISREG(path.stat().st_mode):
        raise ValueError(regular_file_message)
    with path.open("rb") as stream:
        data = stream.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise ValueError("text byte limit exceeded")
    lines = data.decode("utf-8-sig", errors="strict").splitlines()
    if len(lines) > max_lines or any(len(line) > max_line_chars for line in lines):
        raise ValueError("text line limit exceeded")
    return data, lines
