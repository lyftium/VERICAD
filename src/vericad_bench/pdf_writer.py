"""Pure-Python PDF 1.4 vector writer and vector text-position reader.

Keeps core generation and deterministic PDF parsing dependency-free (stdlib only)
while producing valid PDF 1.4 files readable by Poppler (pdftotext), PyMuPDF, and viewers.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from pathlib import Path


def _pdf_escape(text: str) -> str:
    """Escape text for a PDF literal string using Latin-1 (WinAnsiEncoding)."""
    raw = text.encode("latin-1", errors="replace").decode("latin-1")
    out: list[str] = []
    for ch in raw:
        if ch == "\\":
            out.append("\\\\")
        elif ch == "(":
            out.append("\\(")
        elif ch == ")":
            out.append("\\)")
        elif ord(ch) < 32 or ord(ch) > 126:
            out.append(f"\\{ord(ch):03o}")
        else:
            out.append(ch)
    return "".join(out)


def _pdf_unescape(raw: str) -> str:
    """Decode a PDF literal string back into Python str."""
    out: list[int] = []
    i = 0
    n = len(raw)
    while i < n:
        ch = raw[i]
        if ch == "\\" and i + 1 < n:
            nxt = raw[i + 1]
            if nxt in ("(", ")", "\\"):
                out.append(ord(nxt))
                i += 2
            elif nxt in "01234567":
                oct_digits = nxt
                j = i + 2
                while j < n and len(oct_digits) < 3 and raw[j] in "01234567":
                    oct_digits += raw[j]
                    j += 1
                out.append(int(oct_digits, 8))
                i = j
            else:
                out.append(ord(nxt))
                i += 2
        else:
            out.append(ord(ch))
            i += 1
    return bytes(out).decode("latin-1", errors="replace")


@dataclass(frozen=True)
class PdfTextSpan:
    text: str
    x: float  # top-left origin X (pts)
    y: float  # top-left origin Y (pts)
    font_size: float
    bold: bool = False


class VectorPdfCanvas:
    """Minimal vector PDF 1.4 canvas using top-left coordinates converted to PDF bottom-left."""

    def __init__(self, width: float, height: float) -> None:
        self.width = width
        self.height = height
        self._ops: list[str] = ["0 0 0 RG", "0 0 0 rg", "1 w"]

    def _ty(self, y: float) -> float:
        return self.height - y

    def set_stroke_gray(self, gray: float, line_width: float = 1.0) -> None:
        self._ops.append(f"{gray:.3f} G {line_width:.2f} w")

    def set_fill_gray(self, gray: float) -> None:
        self._ops.append(f"{gray:.3f} g")

    def draw_rect(
        self,
        x: float,
        y: float,
        w: float,
        h: float,
        line_width: float = 1.0,
        fill_gray: float | None = None,
    ) -> None:
        py = self._ty(y + h)
        if fill_gray is not None:
            self._ops.append(f"{fill_gray:.3f} g {x:.2f} {py:.2f} {w:.2f} {h:.2f} re f 0 g")
        self._ops.append(f"{line_width:.2f} w {x:.2f} {py:.2f} {w:.2f} {h:.2f} re S")

    def draw_line(
        self,
        x1: float,
        y1: float,
        x2: float,
        y2: float,
        line_width: float = 1.0,
    ) -> None:
        self._ops.append(
            f"{line_width:.2f} w {x1:.2f} {self._ty(y1):.2f} m "
            f"{x2:.2f} {self._ty(y2):.2f} l S"
        )

    def draw_circle(
        self,
        cx: float,
        cy: float,
        r: float,
        line_width: float = 1.0,
        fill_gray: float | None = None,
    ) -> None:
        pcy = self._ty(cy)
        k = 0.5522847498 * r
        path = (
            f"{cx + r:.2f} {pcy:.2f} m "
            f"{cx + r:.2f} {pcy + k:.2f} {cx + k:.2f} {pcy + r:.2f} {cx:.2f} {pcy + r:.2f} c "
            f"{cx - k:.2f} {pcy + r:.2f} {cx - r:.2f} {pcy + k:.2f} {cx - r:.2f} {pcy:.2f} c "
            f"{cx - r:.2f} {pcy - k:.2f} {cx - k:.2f} {pcy - r:.2f} {cx:.2f} {pcy - r:.2f} c "
            f"{cx + k:.2f} {pcy - r:.2f} {cx + r:.2f} {pcy - k:.2f} {cx + r:.2f} {pcy:.2f} c"
        )
        if fill_gray is not None:
            self._ops.append(f"{fill_gray:.3f} g {path} f 0 g")
        self._ops.append(f"{line_width:.2f} w {path} S")

    def draw_text(
        self,
        x: float,
        y: float,
        text: str,
        font_size: float = 11.0,
        bold: bool = False,
    ) -> None:
        font_key = "/F2" if bold else "/F1"
        py = self._ty(y)
        esc = _pdf_escape(text)
        self._ops.append(
            f"BT {font_key} {font_size:.1f} Tf 1 0 0 1 {x:.2f} {py:.2f} Tm ({esc}) Tj ET"
        )

    def to_bytes(self) -> bytes:
        stream_str = "\n".join(self._ops) + "\n"
        stream_bytes = stream_str.encode("latin-1")

        objects: list[bytes] = [
            b"<< /Type /Catalog /Pages 2 0 R >>",
            b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            (
                f"<< /Type /Page /Parent 2 0 R "
                f"/MediaBox [0 0 {self.width:.2f} {self.height:.2f}] "
                f"/Resources << /Font << /F1 4 0 R /F2 5 0 R >> >> "
                f"/Contents 6 0 R >>"
            ).encode("ascii"),
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
            (
                b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold "
                b"/Encoding /WinAnsiEncoding >>"
            ),
            (
                f"<< /Length {len(stream_bytes)} >>\nstream\n".encode("ascii")
                + stream_bytes
                + b"endstream"
            ),
        ]

        out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
        offsets: list[int] = [0]
        for idx, obj in enumerate(objects, start=1):
            offsets.append(len(out))
            out.extend(f"{idx} 0 obj\n".encode("ascii"))
            out.extend(obj)
            out.extend(b"\nendobj\n")

        xref_pos = len(out)
        out.extend(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
        out.extend(b"0000000000 65535 f \n")
        for off in offsets[1:]:
            out.extend(f"{off:010d} 00000 n \n".encode("ascii"))

        out.extend(
            (
                f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
                f"startxref\n{xref_pos}\n%%EOF\n"
            ).encode("ascii")
        )
        return bytes(out)

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(self.to_bytes())


_MEDIABOX_RE = re.compile(
    rb"/MediaBox\s*\[\s*([0-9.]+)\s+([0-9.]+)\s+([0-9.]+)\s+([0-9.]+)\s*\]"
)
_TEXT_OP_RE = re.compile(
    r"BT\s+(/F[12])\s+([0-9.]+)\s+Tf\s+1\s+0\s+0\s+1\s+"
    r"([0-9.-]+)\s+([0-9.-]+)\s+Tm\s+\((.*?)\)\s+Tj\s+ET"
)


def extract_pdf_text_spans(pdf_path: Path) -> tuple[float, float, list[PdfTextSpan]]:
    """Extract positioned text spans from a vector PDF generated by VectorPdfCanvas."""
    raw = pdf_path.read_bytes()
    mb = _MEDIABOX_RE.search(raw)
    width = float(mb.group(3)) if mb else 1100.0
    height = float(mb.group(4)) if mb else 780.0

    text_body = raw.decode("latin-1", errors="ignore")
    spans: list[PdfTextSpan] = []
    for m in _TEXT_OP_RE.finditer(text_body):
        font_key = m.group(1)
        fsize = float(m.group(2))
        x = float(m.group(3))
        py = float(m.group(4))
        y = round(height - py, 2)
        txt = _pdf_unescape(m.group(5))
        spans.append(
            PdfTextSpan(
                text=txt,
                x=round(x, 2),
                y=y,
                font_size=fsize,
                bold=(font_key == "/F2"),
            )
        )
    spans.sort(key=lambda s: (round(s.y / 6.0), s.x))
    return width, height, spans


def approx_text_width(text: str, font_size: float) -> float:
    """Rough width estimate in points for Helvetica layout helpers."""
    return math.ceil(len(text) * font_size * 0.56)
