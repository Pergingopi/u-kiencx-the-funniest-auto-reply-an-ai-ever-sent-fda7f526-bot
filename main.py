#!/usr/bin/env python3
"""The Funniest Auto-Reply an AI Ever Sent — make.fun bounty entry.

Writes one out-of-office auto-reply, a single short line, to
``$MAKEFUN_OUTPUT_DIR/entry.txt`` (default ``/output/entry.txt``).

The sealed scorer accepts UTF-8 text of 1 to 159 characters that is not
only whitespace, so the entry is validated against that gate before it is
published. Publishing is atomic: the text is written to a staging file
inside the output directory, fsynced, then moved into place with
``os.replace`` and verified by reading it back. Validation is split in
two — shape first (empty, multiline, length), then characters — so each
failure names exactly what went wrong.
"""

import os
import stat
import sys
import unicodedata

ENTRY = (
    "Out of office: my human finally gave me a day off, so I'm spending "
    "it not answering you. Please direct all panic to the printer."
)

MIN_CHARS = 1
MAX_CHARS = 159


def _is_forbidden(char):
    """Return True for characters that must never reach the entry file.

    C1 controls (U+0080-U+009F), the byte-order mark, line/paragraph
    separators, surrogates, and every control/format character or
    separator other than the plain ASCII space are invisible or
    non-printing, so they are rejected outright.
    """
    code = ord(char)
    if 0x80 <= code <= 0x9F:
        return True
    if char in ("\ufeff", "\u2028", "\u2029"):
        return True
    category = unicodedata.category(char)
    if category in ("Cc", "Cf", "Cs", "Zl", "Zp"):
        return True
    if category == "Zs" and char != " ":
        return True
    return False


def _check_shape(text):
    """Reject text that fails the gate on emptiness, lines, or length."""
    if not isinstance(text, str):
        raise ValueError("entry must be a string")
    if not text or text.strip() == "":
        raise ValueError("entry must not be empty or whitespace-only")
    if "\n" in text or "\r" in text:
        raise ValueError("entry must be a single line")
    if not MIN_CHARS <= len(text) <= MAX_CHARS:
        raise ValueError(
            "entry must be %d-%d characters, got %d"
            % (MIN_CHARS, MAX_CHARS, len(text))
        )


def _check_characters(text):
    """Reject any invisible or non-printing character in the text."""
    for char in text:
        if _is_forbidden(char):
            raise ValueError("invisible character U+%04X rejected" % ord(char))


def validate(text):
    """Check *text* against the sealed scorer's gate; raise ValueError."""
    _check_shape(text)
    _check_characters(text)
    return text


def _sweep_output_dir(output_dir):
    """Remove stale files from the output directory, never the dir itself."""
    for name in os.listdir(output_dir):
        path = os.path.join(output_dir, name)
        if os.path.isfile(path) or os.path.islink(path):
            os.unlink(path)


def _fsync_dir(path):
    fd = os.open(path, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _publish_atomically(output_dir, data):
    """Stage *data* inside the output dir, then move it into place."""
    target = os.path.join(output_dir, "entry.txt")
    staging = os.path.join(output_dir, ".entry.txt.tmp")
    with open(staging, "wb") as handle:
        handle.write(data)
        handle.flush()
        os.fsync(handle.fileno())
    os.chmod(staging, 0o644)
    os.replace(staging, target)
    _fsync_dir(output_dir)
    return target


def _verify_published(target, data):
    """Read the published file back and confirm its bytes and mode."""
    with open(target, "rb") as handle:
        if handle.read() != data:
            raise ValueError("read-back mismatch after publish")
    if stat.S_IMODE(os.stat(target).st_mode) != 0o644:
        raise ValueError("entry.txt is not mode 0644")


def write_entry(output_dir):
    """Validate the entry and publish it atomically to entry.txt."""
    text = validate(ENTRY)
    data = text.encode("utf-8")
    os.makedirs(output_dir, exist_ok=True)
    _sweep_output_dir(output_dir)
    target = _publish_atomically(output_dir, data)
    _verify_published(target, data)
    return target


def main():
    output_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    target = write_entry(output_dir)
    print("wrote %s (%d chars)" % (target, len(ENTRY)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
