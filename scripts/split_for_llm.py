#!/usr/bin/env python3
"""Cut a KMD package into chunks a chat model will accept.

Chat interfaces count every PDF page as an image and cap a conversation at a
hundred of them, while a real package runs to a hundred and fifty. Two things
make it fit. Pages carrying no specification table — title sheets, general
views, montage plans, 3D renders — hold nothing the importer wants, so
``--only-tables`` drops them. What remains is split into chunks below the cap.

Chunks are imported one after another: the importer is additive, so a later
chunk adds to what earlier ones created rather than duplicating it.

    python3 scripts/split_for_llm.py "project_example/2" -o /tmp/chunks --only-tables

Needs poppler (`pdftotext`, `pdfseparate`, `pdfunite`) — already a backend
dependency, so nothing new to install.
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

# Anchors seen across every template we have looked at: Advance Steel and Tekla,
# Ukrainian and Russian. A page holding none of them carries no table to read.
TABLE_ANCHORS = (
    "специфікація",
    "спецификация",
    "відомість",
    "ведомость",
    "позначення",
    "обозначение",
    "поз.",
)


def page_count(pdf: Path) -> int:
    out = subprocess.run(
        ["pdfinfo", str(pdf)], capture_output=True, text=True, check=True
    ).stdout
    for line in out.splitlines():
        if line.startswith("Pages:"):
            return int(line.split()[1])
    raise RuntimeError(f"pdfinfo reported no page count for {pdf}")


def page_text(pdf: Path, page: int) -> str:
    return subprocess.run(
        ["pdftotext", "-layout", "-f", str(page), "-l", str(page), str(pdf), "-"],
        capture_output=True,
        text=True,
    ).stdout


def carries_a_table(pdf: Path, page: int) -> bool:
    text = page_text(pdf, page).lower()
    return any(anchor in text for anchor in TABLE_ANCHORS)


def select_pages(pdf: Path, *, only_tables: bool) -> list[int]:
    total = page_count(pdf)
    if not only_tables:
        return list(range(1, total + 1))
    return [p for p in range(1, total + 1) if carries_a_table(pdf, p)]


def write_chunk(pdf: Path, pages: list[int], target: Path) -> None:
    """Assemble the given 1-based pages into one PDF."""
    with tempfile.TemporaryDirectory() as tmp:
        tmpdir = Path(tmp)
        singles: list[str] = []
        for page in pages:
            single = tmpdir / f"p{page:05d}.pdf"
            subprocess.run(
                ["pdfseparate", "-f", str(page), "-l", str(page), str(pdf), str(single)],
                check=True,
                capture_output=True,
            )
            singles.append(str(single))
        if len(singles) == 1:
            shutil.copy(singles[0], target)
        else:
            subprocess.run(
                ["pdfunite", *singles, str(target)], check=True, capture_output=True
            )


def split_one(pdf: Path, outdir: Path, *, max_pages: int, only_tables: bool) -> list[Path]:
    pages = select_pages(pdf, only_tables=only_tables)
    total = page_count(pdf)
    dropped = total - len(pages)
    if not pages:
        print(f"  {pdf.name}: жодної сторінки з таблицею — пропущено")
        return []

    # Even chunks beat a full one plus a stub: 96 pages become 48+48, not 90+6.
    chunk_count = -(-len(pages) // max_pages)
    size = -(-len(pages) // chunk_count)
    chunks = [pages[i : i + size] for i in range(0, len(pages), size)]
    written: list[Path] = []
    stem = pdf.stem.replace(" ", "_")
    for idx, chunk in enumerate(chunks, start=1):
        target = (
            outdir / f"{stem}.pdf"
            if len(chunks) == 1
            else outdir / f"{stem}_частина{idx:02d}.pdf"
        )
        write_chunk(pdf, chunk, target)
        written.append(target)
        print(f"  → {target.name}: {len(chunk)} стор. (з {chunk[0]} по {chunk[-1]})")

    note = f", відкинуто без таблиць: {dropped}" if dropped else ""
    print(f"  {pdf.name}: {total} стор. → {len(chunks)} частин{note}")
    return written


def find_redundant(pdfs: list[Path]) -> dict[Path, Path]:
    """Map each PDF whose every page also lives in another PDF to that other one.

    Packages ship a "consolidated" file that is just the other files stapled
    together. Importing both would count the whole BOM twice, and a checksum
    over the file cannot see it — the bytes differ, only the pages repeat.
    """
    fingerprints: dict[Path, list[str]] = {}
    for pdf in pdfs:
        try:
            fingerprints[pdf] = [
                page_text(pdf, p).strip() for p in range(1, page_count(pdf) + 1)
            ]
        except (subprocess.CalledProcessError, RuntimeError):
            fingerprints[pdf] = []

    redundant: dict[Path, Path] = {}
    for pdf, pages in fingerprints.items():
        if not pages:
            continue
        for other, other_pages in fingerprints.items():
            if other is pdf or len(other_pages) >= len(pages):
                continue
            if other_pages and all(page in pages for page in other_pages):
                redundant[other] = pdf
    # Report the container, not its parts: the consolidated file is the one to skip.
    containers = {v for v in redundant.values()}
    return {c: c for c in containers}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="PDF-файл або тека з PDF")
    parser.add_argument("-o", "--outdir", type=Path, default=Path("llm_chunks"))
    parser.add_argument(
        "--max-pages",
        type=int,
        default=90,
        help="сторінок на частину (типово 90, із запасом під ліміт у 100)",
    )
    parser.add_argument(
        "--only-tables",
        action="store_true",
        help="лишити тільки сторінки зі специфікаціями і відомостями",
    )
    args = parser.parse_args(argv)

    if not args.source.exists():
        print(f"Немає такого шляху: {args.source}", file=sys.stderr)
        return 1

    pdfs = (
        sorted(args.source.rglob("*.pdf")) if args.source.is_dir() else [args.source]
    )
    if not pdfs:
        print(f"У {args.source} немає PDF", file=sys.stderr)
        return 1

    args.outdir.mkdir(parents=True, exist_ok=True)

    redundant = find_redundant(pdfs) if len(pdfs) > 1 else {}
    if redundant:
        for pdf in redundant:
            print(
                f"  ! {pdf.name}: складений з решти файлів пакета — пропускаю, "
                f"інакше BOM порахується двічі"
            )
        pdfs = [p for p in pdfs if p not in redundant]

    written: list[Path] = []
    for pdf in pdfs:
        written.extend(
            split_one(pdf, args.outdir, max_pages=args.max_pages, only_tables=args.only_tables)
        )

    print(f"\nГотово: {len(written)} файлів у {args.outdir}")
    if written:
        print("Завантажуй по одному файлу в окремий чат і збирай JSON з кожного.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
