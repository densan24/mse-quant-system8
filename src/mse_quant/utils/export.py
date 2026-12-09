from __future__ import annotations

import pandas as pd


def to_csv_bytes(df: pd.DataFrame) -> bytes:
    return df.to_csv(index=False).encode()

def to_pdf_bytes(df: pd.DataFrame, title: str, max_rows: int = 200) -> bytes:
    """Simple text-table PDF via PyMuPDF."""
    import pymupdf as fitz
    doc = fitz.open()
    lines = [title, ""] + df.head(max_rows).to_string(index=False, float_format=lambda x: f"{x:,.4f}").splitlines()
    if len(df) > max_rows:
        lines.append(f"... truncated, {len(df) - max_rows} more rows (use CSV)")
    per = 60
    for i in range(0, len(lines), per):
        pg = doc.new_page()
        pg.insert_text((36, 40), "\n".join(lines[i:i + per]), fontsize=7, fontname="cour")
    return doc.tobytes()
