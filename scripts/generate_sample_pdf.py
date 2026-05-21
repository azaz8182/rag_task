"""
Optional: create a PDF from the markdown guide for PDF upload demos.

Requires: pip install fpdf2
Run: python scripts/generate_sample_pdf.py
"""

from pathlib import Path


def main() -> None:
    try:
        from fpdf import FPDF
    except ImportError as exc:
        raise SystemExit(
            "Install fpdf2 first: pip install fpdf2\n"
            "Or upload samples/api_design_guide.md directly (same content)."
        ) from exc

    md_path = Path(__file__).resolve().parent.parent / "samples" / "api_design_guide.md"
    out = Path(__file__).resolve().parent.parent / "samples" / "api_design_guide.pdf"

    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()
    pdf.set_font("Helvetica", size=11)

    for line in md_path.read_text(encoding="utf-8").splitlines():
        if line.startswith("#"):
            pdf.set_font(style="B")
            pdf.multi_cell(0, 8, line.lstrip("# ").strip())
            pdf.set_font(style="")
        elif line.strip():
            pdf.multi_cell(0, 6, line.strip())

    pdf.output(str(out))
    print(f"Wrote {out}")


if __name__ == "__main__":
    main()
