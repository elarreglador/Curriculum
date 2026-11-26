#!/usr/bin/env python3
"""Convierte los Markdown de una candidatura en adjuntos PDF (y DOCX si se pide).

LibreOffice interpreta un .md como texto plano, así que el PDF se genera desde
un HTML temporal. Las imágenes relativas se reescriben como file:// absolutos.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import markdown

REPO = Path(__file__).resolve().parents[4]
DEFAULT_TMP = REPO / "SENSIBLE" / "tmp"

# Estilo editorial sobrio, limitado al subconjunto de CSS2 que respeta el
# importador HTML de LibreOffice (nada de grid/flex). Los encabezados llevan
# font-family explícita: sin ella Writer les aplica su serif por defecto.
# La banda de cabecera es la única tabla del CV. Su fondo se pone con el
# atributo bgcolor en la plantilla: LibreOffice ignora background-color en td.
# El blanco del nombre va en la clase .nombre para no borrar el título de la
# carta. Cada sección se marca solo con una etiqueta gris (.etiqueta); no hay
# un segundo título azul encima. Un eventual h2 se estila igual, para que un
# agente que adapte el CV no introduzca un encabezado de serif por defecto.
CSS = """
@page { size: A4; margin: 1.5cm; }
body { font-family: "Liberation Sans", Arial, sans-serif; font-size: 10.5pt; line-height: 1.30; color: #1c2733; }
h1 { font-family: "Liberation Sans", Arial, sans-serif; font-size: 24pt; line-height: 1.05; color: #243b53; margin: 0 0 2pt 0; margin-left: 0; padding-left: 0; }
h2 { font-family: "Liberation Sans", Arial, sans-serif; font-size: 7.5pt; font-weight: bold; text-transform: uppercase; letter-spacing: 1pt; color: #6b7b8c; margin: 11pt 0 0 0; page-break-after: avoid; page-break-inside: avoid; }
h3 { font-family: "Liberation Sans", Arial, sans-serif; font-size: 10.5pt; font-weight: bold; color: #243b53; margin: 9pt 0 2pt 0; page-break-after: avoid; page-break-inside: avoid; }
p { margin: 4pt 0; }
li { margin: 0 0 2pt 0; page-break-inside: avoid; }
ul { margin: 3pt 0 6pt 0; padding-left: 13pt; }
a { color: #2f7d85; text-decoration: none; }
.luz { color: #d7e2ec; font-style: italic; }
.enlace { font-style: italic; }
.etiqueta { color: #6b7b8c; font-size: 7.5pt; font-weight: bold; text-transform: uppercase; letter-spacing: 1pt; margin: 11pt 0 0 0; page-break-after: avoid; page-break-inside: avoid; }
.nombre { color: #ffffff; font-size: 24pt; font-weight: bold; line-height: 1.05; margin: 0 0 2pt 0; margin-left: 0; }
.rotulo { color: #d7e2ec; font-size: 9.5pt; margin: 0; margin-left: 0; }
.contacto { color: #d7e2ec; font-size: 8.5pt; margin: 3pt 0 0 0; margin-left: 0; padding-left: 0; text-indent: 1.5pt; }
strong { color: #1c2733; }
table { border-collapse: collapse; margin-bottom: 5pt; page-break-inside: avoid; }
td { padding: 8pt 10pt; vertical-align: top; }
img { max-width: 100%; }
code { font-family: "Liberation Mono", monospace; background: #f4f6f8; }
"""

IMG_SRC = re.compile(r'(<img\b[^>]*?\bsrc=["\'])([^"\']+)(["\'])', re.IGNORECASE)
MARKDOWN_LEFTovers = re.compile(r"(^\s*#{1,6}\s|\*\*|^\s*---\s*$)", re.MULTILINE)


def absolute_images(html: str, source_dir: Path) -> str:
    """Replace relative image sources with absolute file URIs."""

    def replace(match: re.Match[str]) -> str:
        src = match.group(2)
        if src.startswith(("http://", "https://", "data:", "file://")):
            return match.group(0)
        resolved = (source_dir / src).resolve()
        return f"{match.group(1)}{resolved.as_uri()}{match.group(3)}"

    return IMG_SRC.sub(replace, html)


def build_html(source: Path, tmp_dir: Path) -> Path:
    """Render one Markdown file as a standalone HTML file."""

    text = source.read_text(encoding="utf-8")
    body = markdown.markdown(
        text, extensions=["tables", "fenced_code", "sane_lists"]
    )
    body = absolute_images(body, source.parent)
    document = (
        "<!DOCTYPE html><html lang=\"es\"><head><meta charset=\"utf-8\">"
        f"<title>{source.stem}</title><style>{CSS}</style></head>"
        f"<body>{body}</body></html>"
    )
    target = tmp_dir / f"{source.stem}.html"
    target.write_text(document, encoding="utf-8")
    return target


def convert(html: Path, output_dir: Path, tmp_dir: Path, formats: list[str]) -> list[Path]:
    """Run LibreOffice headless once per requested format."""

    libreoffice = shutil.which("libreoffice") or shutil.which("soffice")
    if not libreoffice:
        raise RuntimeError("LibreOffice no está instalado (se buscó libreoffice/soffice)")

    profile = tmp_dir / "libreoffice-profile"
    profile.mkdir(parents=True, exist_ok=True)
    filters = {"pdf": "pdf:writer_pdf_Export", "docx": "docx:MS Word 2007 XML"}
    generated: list[Path] = []

    for fmt in formats:
        target = output_dir / f"{html.stem}.{fmt}"
        if target.exists():
            target.unlink()
        command = [
            libreoffice,
            "--headless",
            f"-env:UserInstallation={profile.as_uri()}",
            "--convert-to",
            filters[fmt],
            "--outdir",
            str(output_dir),
            str(html),
        ]
        result = subprocess.run(
            command, capture_output=True, text=True, timeout=180, check=False
        )
        if result.returncode != 0 or not target.exists():
            raise RuntimeError(
                f"Falló la conversión a {fmt}: {result.stdout.strip()} {result.stderr.strip()}"
            )
        generated.append(target)

    return generated


def verify_pdf(pdf: Path) -> str:
    """Check that the PDF does not contain raw Markdown syntax."""

    pdftotext = shutil.which("pdftotext")
    if not pdftotext:
        return "omitido: pdftotext no disponible"
    result = subprocess.run(
        [pdftotext, str(pdf), "-"], capture_output=True, text=True, check=True
    )
    found = MARKDOWN_LEFTovers.search(result.stdout)
    if found:
        raise RuntimeError(f"El PDF contiene sintaxis Markdown: {found.group(0)!r}")
    return "correcto"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("markdown_files", nargs="+", type=Path)
    parser.add_argument("--docx", action="store_true", help="Generar también DOCX")
    parser.add_argument("--tmp-dir", type=Path, default=DEFAULT_TMP)
    parser.add_argument("--verificar", action="store_true")
    args = parser.parse_args()

    formats = ["pdf"] + (["docx"] if args.docx else [])
    tmp_dir = args.tmp_dir.resolve()
    tmp_dir.mkdir(parents=True, exist_ok=True)

    report: list[dict[str, object]] = []
    try:
        for source in args.markdown_files:
            source = source.resolve()
            if not source.is_file():
                raise FileNotFoundError(source)
            html = build_html(source, tmp_dir)
            files = convert(html, source.parent, tmp_dir, formats)
            entry: dict[str, object] = {
                "origen": str(source),
                "generados": [str(path) for path in files],
            }
            if args.verificar:
                entry["verificacion"] = verify_pdf(
                    next(path for path in files if path.suffix == ".pdf")
                )
            report.append(entry)
    except (RuntimeError, OSError, subprocess.SubprocessError) as error:
        print(json.dumps({"error": str(error)}, ensure_ascii=False), file=sys.stderr)
        return 1

    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
