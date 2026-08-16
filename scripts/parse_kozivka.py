"""Parser for the Козівка project export — produces project_example/kozivka.json.

Source dir is data-driven (``--source-dir``); the current export is
``Козівка_20.05.2026`` (305 details / 193 marks / 198 cut files).

Reads four PDF sources and an outer DXF folder tree:

1. **сп/Відправна*.pdf** — main element spec table (filename carries a revision
   date, so it is globbed by prefix):
   mark / qty / name / unit_kg / total_kg / drawing_sheet_no
2. **деталі/поз. N л.M.dwg-A4.pdf** (305 files) — per-detail spec:
   pos / qty_total / profile / length_mm / unit_kg / total_kg / steel_grade
3. **марки/{type}/MARK л.M.dwg-A3 Advance Steel.pdf** (193 files) —
   per-mark BOM table linking detail positions to that mark.
4. **dxf/{thickness}/поз. N [T] M шт.dxf** (198 files) — per-position cut file.

Mark BOM extraction is *region-aware*: ``pdftotext -bbox-layout`` gives the x/y
box of every word, so the СПЕЦИФІКАЦІЯ table is rebuilt from word geometry
rather than whitespace runs. This survives the three failure modes of the old
``-layout`` regex parser: head rows glued to the mark code ("ЗВ-ВП1-27247"),
detail/qty glued on the right ("17 1" → "171" blow-out), and drawing text
bleeding into the table line on large marks (Кф1-1, where the 2-D drawing sits
on the same y-lines as the table).

Each parsed mark is validated against its declared weight (a weld-inclusive
checksum): Σ(component "усіх шт" weight) must reconcile (±2%, the ~1% weld
margin) to the mark's declared weight — cross-checked from BOTH the Відправна
table AND the mark PDF's own "Вага зварних швів" total, since either source can
be mis-extracted in isolation. A component's detail is identified by matching
its (length, unit-weight) against the detail catalog — NOT by reading the
glue-/drawing-noise-prone position number; ``qty`` is derived as
``round(total / unit)`` rather than read from the (т|н) column, which kills the
blow-out class outright. Marks that reconcile to neither source are reported as
FAILED for manual review.

Materials are derived from the details — for plate parts the cut dimensions
belong to the part, but the raw stock is identified by thickness alone
(e.g. "t 6×100×180" and "t 6×50×312" share material "T6"). For non-plate
profiles (Гн., HEA, IPE, …) the full profile string is the material.

Output: project_example/kozivka.json (~200 KB, committed artefact).

Run:
    python scripts/parse_kozivka.py
or
    python scripts/parse_kozivka.py --source-dir /path/to/Козівка --out /path/to/kozivka.json --strict
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from decimal import Decimal
from pathlib import Path

SCHEMA_VERSION = "1.0"

# Reconciliation tolerance: a mark's component weight must land within ±2% of a
# declared total. The 1% weld allowance ("Вага зварних швів 1%") plus rounding
# fits comfortably inside this band.
WEIGHT_TOL = 0.02


def _decimal_str(v: str | float | int | None) -> str | None:
    """Normalize a weight to a 3-decimal string ('9.490').

    Accepts raw regex match strings, ints, or floats; emits Decimal-precision
    string so the canonical JSON keeps Decimal(10,3) precision intact.
    """
    if v is None:
        return None
    return f"{Decimal(str(v)):.3f}"


ROOT = Path(__file__).resolve().parent.parent
DEFAULT_SOURCE = ROOT / "project_example" / "Козівка_20.05.2026"
DEFAULT_OUT = ROOT / "project_example" / "kozivka.json"


# ─────────────────────────────────────────────────────────── helpers ────


def pdftotext(pdf: Path) -> str:
    """Return text-with-layout output of `pdftotext -layout`."""
    result = subprocess.run(
        ["pdftotext", "-layout", str(pdf), "-"],
        capture_output=True,
        text=True,
        check=True,
    )
    return result.stdout


def bbox_words(pdf: Path) -> list[tuple[float, float, float, str]]:
    """Return every word as (xMin, yMin, xMax, text) via `pdftotext -bbox-layout`."""
    xml = subprocess.run(
        ["pdftotext", "-bbox-layout", str(pdf), "-"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    # Drop the default namespace so ElementTree tags are plain "word"/"page".
    xml = re.sub(r'xmlns="[^"]+"', "", xml, count=1)
    out: list[tuple[float, float, float, str]] = []
    for w in ET.fromstring(xml).iter("word"):
        text = (w.text or "").strip()
        if not text:
            continue
        out.append(
            (float(w.get("xMin")), float(w.get("yMin")), float(w.get("xMax")), text)
        )
    return out


def material_identity(profile: str) -> str:
    """Collapse the cut dimensions of a plate to a thickness-only identity.

    "t 6x100x180" → "T6" ; "Гн. 100x60x3" → "Гн. 100x60x3".
    """
    m = re.match(r"^t\s*(\d+)\s*[x×]", profile)
    if m:
        return f"T{m.group(1)}"
    return re.sub(r"\s+", " ", profile.strip())


def material_code(mat_id: str, steel: str) -> str:
    return f"{mat_id}-{steel}".replace(" ", "")


def material_name(mat_id: str, steel: str) -> str:
    if mat_id.startswith("T") and mat_id[1:].isdigit():
        return f"Лист t{mat_id[1:]} {steel}"
    return f"{mat_id} {steel}"


# ──────────────────────────────────────────── 1. parse detail PDFs ────

DETAIL_ROW_RE = re.compile(
    r"^\s*(\d+)\s+(\d+)\s+(.+?)\s+(\d+)\s+([\d.]+)\s+([\d.]+)\s*(С\d+[А-Яа-я]?)\s*$"
)


def parse_detail_pdf(pdf: Path) -> dict | None:
    text = pdftotext(pdf)
    for line in text.splitlines():
        m = DETAIL_ROW_RE.match(line)
        if m:
            return {
                "pos": int(m.group(1)),
                "qty_total": int(m.group(2)),
                "profile": m.group(3).strip(),
                "length_mm": int(m.group(4)),
                "unit_weight_kg": m.group(5),
                "total_weight_kg": m.group(6),
                "steel_grade": m.group(7),
            }
    return None


def parse_all_details(details_dir: Path) -> tuple[dict[int, dict], list[str]]:
    """Returns (pos → row, list_of_failed_filenames)."""
    parsed: dict[int, dict] = {}
    failed: list[str] = []
    for pdf in sorted(details_dir.iterdir()):
        if not pdf.is_file() or pdf.suffix != ".pdf":
            continue
        try:
            row = parse_detail_pdf(pdf)
        except subprocess.CalledProcessError:
            failed.append(pdf.name)
            continue
        if row is None:
            failed.append(pdf.name)
            continue
        row["pdf_path"] = str(pdf.relative_to(details_dir.parent))
        parsed[row["pos"]] = row
    return parsed, failed


# ────────────────────────────────────── 2. parse Відправну (master) ────

# A mark code that starts a record: letter-led token ending in digit(s), followed
# by its quantity number. The lookahead excludes name tokens (e.g. "Элемент" has
# no trailing digit; "тип" is lower-case) so it only fires at record starts.
_OTPRAVNA_MARK_RE = re.compile(r"[А-ЯЁA-Z][А-ЯЁа-яёA-Za-z0-9-]*\d+(?:-\d+)?(?=\s+\d)")
_NUM_RE = re.compile(r"\d+(?:\.\d+)?")


def parse_otpravna(pdf: Path) -> dict[str, dict]:
    """mark → {quantity_planned, name, unit_weight_kg, total_weight_kg, drawing_sheet_no}.

    Відправна prints up to 3 records side-by-side; pdftotext flattens them onto a
    single line. We split each line at mark-code boundaries, then within a record
    (qty is the first number) locate the (unit, total) pair that satisfies
    ``total ≈ unit × qty`` and take the next number as the drawing sheet. Anchoring
    on that relationship — rather than fixed column positions — survives both an
    element name ending in a digit ("Элемент связи, тип 2", a stray interior
    number) and a trailing "Усього:" grand-total bleeding into the last record.

    The type label (Балка / Колонна / …) is discarded: assembly ``name`` is the
    mark code itself (the canonical identity); type-level grouping lives in
    ``nomenclature_group_path``. The unit weight is a declared-weight source for
    the reconciliation gate alongside the mark PDF's own "Вага зварних швів"
    total; see ``indoc_mark_total`` and ``reconcile``.
    """
    out: dict[str, dict] = {}
    for line in pdftotext(pdf).splitlines():
        marks = list(_OTPRAVNA_MARK_RE.finditer(line))
        for i, mm in enumerate(marks):
            mark = mm.group(0)
            end = marks[i + 1].start() if i + 1 < len(marks) else len(line)
            nums = _NUM_RE.findall(line[mm.end() : end])
            if len(nums) < 4:
                continue
            qty = int(float(nums[0]))
            if qty <= 0:
                continue
            # Find the (unit, total) pair anchored by total ≈ unit × qty, with the
            # drawing sheet (an integer page number) immediately after. Pick the
            # least-error pair so a coincidental near-match (e.g. a leaked name
            # digit × qty ≈ the real unit) loses to the exact columns.
            best: tuple[float, int] | None = None
            for j in range(1, len(nums) - 2):
                if "." in nums[j + 2]:  # sheet is an integer page number
                    continue
                unit, total = float(nums[j]), float(nums[j + 1])
                if unit <= 0:
                    continue
                err = abs(total - unit * qty)
                if err <= max(0.02 * total, 0.01) and (best is None or err < best[0]):
                    best = (err, j)
            if best is None:
                continue
            j = best[1]
            out[mark] = {
                "quantity_planned": qty,
                "name": mark,
                "unit_weight_kg": nums[j],
                "total_weight_kg": nums[j + 1],
                "drawing_sheet_no": nums[j + 2],
            }
    return out


# ───────────────────────────────────────── 3. parse mark PDFs (BOM) ────

STEEL_RE = re.compile(r"^С\d{3}[А-Яа-я]?$")
NUM_RE = re.compile(
    r"^\d+(?:\.\d+)?$"
)  # weight cells may be int ("52") or decimal ("0.85")
INT_RE = re.compile(r"^\d+$")

# Last-resort fallback BOMs, keyed mark code → [(part_no, qty), …]. Applied ONLY
# when the geometric parse fails weight reconciliation, and re-validated against the
# declared weight before use, so a clean PDF re-export silently returns to the
# automatic parse. Empty on the Козівка_20.05.2026 export: the column-anchored bbox
# extraction reconciles all 193 marks unaided (Ф1-13, which previously needed an
# override, now parses cleanly). Kept as a documented escape hatch for future exports
# whose СПЕЦИФІКАЦІЯ is too overprinted by the 2-D drawing to reconstruct.
MANUAL_OVERRIDES: dict[str, list[tuple[int, int]]] = {}


def indoc_mark_total(pdf: Path) -> float | None:
    """The mark's own declared total weight — last number on the weld-weight line.

    Every mark spec ends with a row like "Вага зварних швів 1% … 0.27  27.3";
    the trailing number is the grand total (incl. welds). Intra-document, so it
    does not depend on the cross-referenced Відправна table.
    """
    for raw in pdftotext(pdf).splitlines():
        if "Вага зварних швів" in raw:
            nums = re.findall(r"\d+(?:\.\d+)?", raw)
            return float(nums[-1]) if nums else None
    return None


def spec_grand_total(pdf: Path | None, label: str) -> float | None:
    """Last number on the last line carrying ``label`` in a summary spec PDF.

    Reads the cross-check anchors used to prove the import reconciles: the Відправна
    "Усього:" element-weight total and the ТСМ "Загальна маса металу:" raw-metal
    total. Returns None if the file or label is absent.
    """
    if pdf is None or not pdf.exists():
        return None
    found: float | None = None
    for raw in pdftotext(pdf).splitlines():
        if label in raw:
            nums = re.findall(r"\d+(?:\.\d+)?", raw)
            if nums:
                found = float(nums[-1])
    return found


def _row_det_tokens(
    row: list[tuple[float, float, float, str]], code: str, measured: set[int]
) -> set[int]:
    """Position-number tokens printed in a row, minus its measured cell values.

    Reads pure-integer tokens plus a head-row number glued to the mark code
    ("ЗВ-ВП1-27247" → 247), then drops length/qty/unit/total values so only the
    №деталі candidate(s) remain.
    """
    toks: set[int] = set()
    for _x, _y, _xm, t in row:
        if INT_RE.match(t):
            toks.add(int(t))
        elif t.startswith(code):  # de-glue head row "MARK###"
            rest = t[len(code) :]
            if rest.isdigit():
                toks.add(int(rest))
    return toks - measured


def _match_detail(
    length: int | None,
    unit: float,
    measured: set[int],
    row: list[tuple[float, float, float, str]],
    code: str,
    det_by_key: dict[tuple[int, float], list[int]],
    details_by_pos: dict[int, dict],
) -> int | None:
    """Identify the detail a spec row refers to, by physical identity not number.

    Primary key is (length_mm, unit_weight): both come from well-defined columns
    and survive a glued/garbled position number and drawing noise. When several
    details share that identity (interchangeable plates with distinct numbers),
    disambiguate by the №деталі actually printed in the row.
    """

    def _close(u: float) -> bool:
        return abs(u - unit) <= max(0.02, WEIGHT_TOL * unit)

    cands: list[int] = []
    if length is not None:
        for (key_len, key_unit), positions in det_by_key.items():
            if length == key_len and _close(key_unit):
                cands.extend(positions)
    if not cands:  # relax to unit-only (length column may have been misread)
        cands = [
            pos
            for pos, r in details_by_pos.items()
            if _close(float(r["unit_weight_kg"]))
            and (length is None or r["length_mm"] == length)
        ]
    cands = sorted(set(cands))
    if len(cands) == 1:
        return cands[0]
    if len(cands) > 1:
        hit = [c for c in cands if c in _row_det_tokens(row, code, measured)]
        if len(hit) == 1:
            return hit[0]
        return min(hit) if hit else min(cands)
    return None


SPEC_STEEL_RE = re.compile(
    r"С\d{3}"
)  # any steel-grade token (substring) — true row marker


def spec_row_count(pdf: Path) -> int:
    """True number of spec rows = count of steel-grade tokens between the
    СПЕЦИФІКАЦІЯ header and the "Вага зварних швів" footer in the -layout text.

    Steel grades appear only inside the table, never in the 2-D drawing, so this
    is an extraction-independent ground truth used to assert row-completeness.
    """
    seen = False
    n = 0
    for raw in pdftotext(pdf).splitlines():
        if "СПЕЦИФІКАЦІЯ" in raw:
            seen = True
            continue
        if not seen:
            continue
        if "Вага зварних швів" in raw:
            break
        n += len(SPEC_STEEL_RE.findall(raw))
    return n


# Geometry tolerances for spec-table row/column reconstruction (PDF points).
ROW_TOL = 4.0  # y-jitter that still counts as one visual row
COL_TOL = 9.0  # x-jitter within one spec-table column


def _cluster_rows_by_y(
    words: list[tuple[float, float, float, str]], tol: float = ROW_TOL
) -> list[list[tuple[float, float, float, str]]]:
    """Group words into visual rows by yMin proximity (sorted left→right within a row)."""
    rows: list[list[tuple[float, float, float, str]]] = []
    cur: list[tuple[float, float, float, str]] = []
    last_y: float | None = None
    for w in sorted(words, key=lambda t: (t[1], t[0])):
        if last_y is None or abs(w[1] - last_y) <= tol:
            cur.append(w)
        else:
            rows.append(cur)
            cur = [w]
        last_y = w[1]
    if cur:
        rows.append(cur)
    return rows


def _median(xs: list[float]) -> float | None:
    if not xs:
        return None
    xs = sorted(xs)
    n = len(xs)
    return xs[n // 2] if n % 2 else (xs[n // 2 - 1] + xs[n // 2]) / 2


def _pick_col(
    rnums: list[tuple[float, float, float, str]], col_x: float | None
) -> tuple[float, float, float, str] | None:
    """The numeric word in this row nearest a column centre, within tolerance."""
    if col_x is None:
        return None
    best: tuple[float, tuple[float, float, float, str]] | None = None
    for w in rnums:
        d = abs(w[0] - col_x)
        if d <= COL_TOL * 1.6 and (best is None or d < best[0]):
            best = (d, w)
    return best[1] if best else None


def parse_mark_bbox(
    pdf: Path,
    code: str,
    det_by_key: dict[tuple[int, float], list[int]],
    details_by_pos: dict[int, dict],
) -> tuple[list[dict], list[str], int]:
    """Extract BOM components for one mark from its bbox word geometry.

    Each spec row carries exactly one steel grade (С\\d{3}), and a grade never
    appears in the 2-D drawing. So a y-cluster holding two grades is two rows merged
    on a dense A2 sheet (trusses Ф2/Ф3): it is split, each word going to the grade
    nearest in y. Cells are then read by *column centre* — the median x of each
    right-hand numeric across all rows — rather than "the last two numerics before
    the grade". Clean rows dominate the median, so a grand total leaked into the gap
    before the steel column (the Ф2-* weight blow-out, present in ≤1 row) lands
    off-column and is ignored.

    Returns (components, diagnostics, matched_row_count) where each component is
    {part_no, qty}, diagnostics holds notes about rows that could not be matched,
    and matched_row_count is the number of spec rows successfully resolved (for a
    completeness cross-check against ``spec_row_count``).
    """
    words = bbox_words(pdf)
    diags: list[str] = []

    # 1. Visual rows by y; split any cluster that merged two spec rows.
    spec_rows: list[tuple[float, list[tuple[float, float, float, str]]]] = []
    for cluster in _cluster_rows_by_y(words):
        steels = [w for w in cluster if STEEL_RE.match(w[3])]
        if not steels:
            continue
        for s in steels:
            sub = (
                cluster
                if len(steels) == 1
                else [
                    w
                    for w in cluster
                    if min(steels, key=lambda t: abs(w[1] - t[1]))[1] == s[1]
                ]
            )
            spec_rows.append((s[0], sub))

    # 2. Calibrate (Довжина · Маса Однієї · Маса Усіх) column centres from the
    #    right-hand numerics of every row. The median ignores the few stray totals.
    rows_nums: list[
        tuple[
            list[tuple[float, float, float, str]], list[tuple[float, float, float, str]]
        ]
    ] = []
    tot_xs: list[float] = []
    unit_xs: list[float] = []
    len_xs: list[float] = []
    for sx, rwords in spec_rows:
        nums = sorted(
            [w for w in rwords if NUM_RE.match(w[3]) and w[2] < sx], key=lambda w: w[0]
        )
        rows_nums.append((nums, rwords))
        if len(nums) >= 2:
            tot_xs.append(nums[-1][0])
            unit_xs.append(nums[-2][0])
        if len(nums) >= 3:
            len_xs.append(nums[-3][0])
    total_col = _median(tot_xs)
    unit_col = _median(unit_xs)
    length_col = _median(len_xs)

    # 3. Read each row by its calibrated columns; fall back to the rightmost two.
    demand: Counter[int] = Counter()
    matched = 0
    for nums, rwords in rows_nums:
        if len(nums) < 2:
            continue
        uw = _pick_col(nums, unit_col)
        tw = _pick_col(nums, total_col)
        if uw is None or tw is None or uw[0] == tw[0]:
            uw, tw = nums[-2], nums[-1]
        unit, total = float(uw[3]), float(tw[3])
        if unit <= 0:
            continue
        lw = _pick_col(nums, length_col)
        length = (
            int(float(lw[3])) if lw is not None and float(lw[3]).is_integer() else None
        )
        # qty derived from the weights, NOT read from the (т|н) column → immune to the
        # glued-digit blow-out. round() absorbs 2-decimal rounding (0.63/0.31=2.03→2).
        qty = max(1, round(total / unit))
        measured = {
            length or 0,
            qty,
            int(unit) if unit.is_integer() else 0,
            int(total) if total.is_integer() else 0,
        }
        pos = _match_detail(
            length, unit, measured, rwords, code, det_by_key, details_by_pos
        )
        if pos is None:
            diags.append(f"unmatched row: unit={unit} total={total} len={length}")
            continue
        demand[pos] += qty
        matched += 1
    components = [{"part_no": p, "qty": q} for p, q in sorted(demand.items())]
    return components, diags, matched


def mark_name_from_filename(filename: str) -> str:
    """'Б1-1 л.248.dwg-A3 Advance Steel.pdf' → 'Б1-1'.

    Allows lowercase letters in the middle (Кф*, ЗВ-ВП*, etc.).
    """
    m = re.match(r"^([А-ЯЁA-Z][А-ЯЁа-яёA-Za-z0-9-]*\d+(?:-\d+)?)\s+л\.", filename)
    return m.group(1) if m else filename.split(" ")[0]


def iter_mark_pdfs(marks_root: Path):
    """Yield (type_folder, pdf_path) for every mark drawing, sorted."""
    for type_dir in sorted(marks_root.iterdir()):
        if not type_dir.is_dir():
            continue
        for pdf in sorted(type_dir.iterdir()):
            if pdf.is_file() and pdf.suffix == ".pdf":
                yield type_dir.name, pdf


# ──────────────────────────────────────────────── 4. DXF mapping ────

DXF_NAME_RE = re.compile(r"^поз\.\s*(\d+)\s*\[(\d+)\]\s*(\d+)\s*шт\.dxf$")


def map_dxfs(dxf_root: Path) -> dict[int, str]:
    """pos → relative dxf path."""
    mapping: dict[int, str] = {}
    if not dxf_root.exists():
        return mapping
    for thickness_dir in sorted(dxf_root.iterdir()):
        if not thickness_dir.is_dir():
            continue
        for dxf in sorted(thickness_dir.iterdir()):
            m = DXF_NAME_RE.match(dxf.name)
            if not m:
                continue
            pos = int(m.group(1))
            mapping[pos] = str(dxf.relative_to(dxf_root.parent))
    return mapping


# ───────────────────────────────────────────── 5. validation ────


def reconcile(
    got: float, declared_a: float | None, declared_b: float | None
) -> tuple[bool, float | None, str]:
    """Does the component-weight sum reconcile to either declared source?

    Returns (ok, chosen_declared, source_label). Prefers the Відправна value
    when it reconciles; falls back to the in-PDF total. ``chosen_declared`` is
    the reconciling figure (stored as the assembly weight, which also repairs a
    mis-extracted Відправна value).
    """
    for declared, label in ((declared_a, "відправна"), (declared_b, "in-pdf")):
        if declared and declared > 0 and abs(got - declared) <= WEIGHT_TOL * declared:
            return True, declared, label
    return False, declared_a or declared_b, "none"


# ───────────────────────────────────────────── 6. orchestration ────


def build(source: Path, strict: bool) -> dict:
    details_dir = source / "деталі"
    marks_dir = source / "марки"
    spec_dir = source / "сп"
    dxf_dir = source / "dxf"

    print(f"Source: {source}")

    # 1. Details
    print("→ parsing details ...", file=sys.stderr)
    details_by_pos, det_failed = parse_all_details(details_dir)
    print(f"  parsed {len(details_by_pos)}, failed {len(det_failed)}", file=sys.stderr)
    for f in det_failed:
        print(f"    ! {f}", file=sys.stderr)
    if strict and det_failed:
        raise RuntimeError(f"--strict: {len(det_failed)} detail PDFs failed to parse")

    # Identity index for matching mark rows → details: (length_mm, unit_kg) → [pos].
    det_by_key: dict[tuple[int, float], list[int]] = defaultdict(list)
    for pos, row in details_by_pos.items():
        key = (row["length_mm"], round(float(row["unit_weight_kg"]), 3))
        det_by_key[key].append(pos)
    unit_by_pos = {pos: float(r["unit_weight_kg"]) for pos, r in details_by_pos.items()}

    # 2. Materials (derived from details)
    print("→ deriving materials ...", file=sys.stderr)
    seen: dict[tuple[str, str], dict] = {}
    for row in details_by_pos.values():
        mat_id = material_identity(row["profile"])
        steel = row["steel_grade"]
        key = (mat_id, steel)
        if key not in seen:
            seen[key] = {
                "code": material_code(mat_id, steel),
                "name": material_name(mat_id, steel),
                "profile": mat_id,
                "steel_grade": steel,
                "default_unit_short_name": "м",
                "nomenclature_group_path": None,
                "notes": "",
            }
    materials = sorted(seen.values(), key=lambda m: m["code"])
    print(f"  {len(materials)} unique materials", file=sys.stderr)

    # 3. DXFs
    print("→ mapping DXFs ...", file=sys.stderr)
    dxf_map = map_dxfs(dxf_dir)
    print(f"  {len(dxf_map)} DXF files mapped", file=sys.stderr)

    # 4. Parts
    parts_out: list[dict] = []
    for pos in sorted(details_by_pos.keys()):
        row = details_by_pos[pos]
        mat_id = material_identity(row["profile"])
        steel = row["steel_grade"]
        parts_out.append(
            {
                "no": pos,
                "code": None,
                "name": f"Деталь {pos}",
                "material_code": material_code(mat_id, steel),
                "length_mm": row["length_mm"],
                "qty_total": row["qty_total"],
                "unit_weight_kg": _decimal_str(row["unit_weight_kg"]),
                "drawing": {"pdf_path": row["pdf_path"], "sheet_no": None},
                "dxf_path": dxf_map.get(pos),
                "nomenclature_group_path": None,
                "notes": "",
            }
        )

    # 5. Master spec (Відправна) — assembly qty / sheet / secondary declared weight.
    # Filename carries a revision date ("Відправна Козівка 20.05.pdf"), so glob the
    # prefix instead of hardcoding it — the next revision needs no code change.
    otpravna = next(
        iter(sorted(spec_dir.glob("Відправна*.pdf"))),
        spec_dir / "Відправна Козівка.pdf",
    )
    print("→ parsing Відправну ...", file=sys.stderr)
    otp_data = parse_otpravna(otpravna)
    print(f"  {len(otp_data)} marks listed", file=sys.stderr)

    # 6. Marks/assemblies — region-aware BOM extraction + weight reconciliation
    print("→ parsing marks (bbox BOM extraction) ...", file=sys.stderr)
    failed_marks: list[tuple[str, float, float | None, float | None]] = []
    row_drops: list[tuple[str, int, int]] = []  # (code, true_rows, matched_rows)
    tot_true = tot_matched = 0
    mark_demand: Counter[int] = Counter()
    raw: list[tuple] = []
    for type_folder, pdf in iter_mark_pdfs(marks_dir):
        code = mark_name_from_filename(pdf.name)
        true_rows = spec_row_count(pdf)
        components, diags, matched = parse_mark_bbox(
            pdf, code, det_by_key, details_by_pos
        )
        info = otp_data.get(code, {})
        decl_a = float(info["unit_weight_kg"]) if info.get("unit_weight_kg") else None
        decl_b = indoc_mark_total(pdf)
        got = sum(unit_by_pos.get(c["part_no"], 0.0) * c["qty"] for c in components)
        ok, chosen, _src = reconcile(got, decl_a, decl_b)
        if not ok and code in MANUAL_OVERRIDES:
            components = [{"part_no": p, "qty": q} for p, q in MANUAL_OVERRIDES[code]]
            got = sum(unit_by_pos.get(c["part_no"], 0.0) * c["qty"] for c in components)
            ok, chosen, _src = reconcile(got, decl_a, decl_b)
            matched = true_rows  # override restores the full BOM
            print(
                f"    ⓘ {code}: applied manual override (bbox parse below gate)",
                file=sys.stderr,
            )
        tot_true += true_rows
        tot_matched += matched
        if matched < true_rows:
            row_drops.append((code, true_rows, matched))
        if not ok:
            failed_marks.append((code, round(got, 2), decl_a, decl_b))
            for d in diags:
                print(f"    ? {code}: {d}", file=sys.stderr)
        qty_planned = info.get("quantity_planned", 1)
        for c in components:
            mark_demand[c["part_no"]] += c["qty"] * qty_planned
        raw.append((type_folder, code, components, info, chosen, pdf))

    assemblies_out: list[dict] = []
    for type_folder, code, components, info, chosen, pdf in sorted(
        raw, key=lambda r: (r[0], r[1])
    ):
        assemblies_out.append(
            {
                "code": code,
                "name": info.get("name") or code,
                "quantity_planned": info.get("quantity_planned", 1),
                "unit_weight_kg": _decimal_str(round(chosen, 3)) if chosen else None,
                "drawing": {
                    "pdf_path": str(pdf.relative_to(marks_dir.parent)),
                    "sheet_no": (
                        str(info["drawing_sheet_no"])
                        if info.get("drawing_sheet_no")
                        else None
                    ),
                },
                "nomenclature_group_path": [type_folder],
                "components": components,
                "notes": "",
            }
        )

    # 7. Validation report
    total_comp_rows = sum(len(a["components"]) for a in assemblies_out)
    with_comp = sum(1 for a in assemblies_out if a["components"])
    print(
        f"  {with_comp}/{len(assemblies_out)} marks have ≥1 component; "
        f"{total_comp_rows} component rows",
        file=sys.stderr,
    )
    print(
        f"  weight gate: {len(assemblies_out) - len(failed_marks)}/{len(assemblies_out)} reconcile",
        file=sys.stderr,
    )
    # Completeness invariant: every spec row (steel-grade token) must be captured.
    # Independent of the bbox extraction, so it cannot mask its own misses.
    print(
        f"  row completeness: {tot_matched}/{tot_true} spec rows captured",
        file=sys.stderr,
    )
    if row_drops:
        print(f"  DROPPED rows ({len(row_drops)} marks) — review:", file=sys.stderr)
        for code, t, m in row_drops:
            print(f"    ⚠ {code}: captured {m}/{t}", file=sys.stderr)
    if failed_marks:
        print(
            f"  FAILED reconciliation ({len(failed_marks)}) — manual review:",
            file=sys.stderr,
        )
        for code, got, a, b in failed_marks:
            print(f"    ✗ {code}: got={got} відправна={a} in-pdf={b}", file=sys.stderr)

    # Orphans: parts referenced by no mark.
    used = {c["part_no"] for a in assemblies_out for c in a["components"]}
    orphans = sorted(set(details_by_pos) - used)
    print(f"  orphans (parts in no mark): {len(orphans)}", file=sys.stderr)
    if orphans:
        print(f"    {orphans}", file=sys.stderr)

    # qty_total cross-check: Σ(demand across marks) vs the part's declared total.
    qty_mismatch = []
    for pos, row in details_by_pos.items():
        demand = mark_demand.get(pos, 0)
        declared = row["qty_total"]
        if declared and (demand > declared * 2 or demand < declared * 0.5):
            qty_mismatch.append((pos, demand, declared))
    if qty_mismatch:
        print(
            f"  qty_total mismatches ({len(qty_mismatch)}): pos/demand/declared",
            file=sys.stderr,
        )
        for pos, d, decl in sorted(qty_mismatch)[:20]:
            print(f"    ~ поз.{pos}: demand={d} declared={decl}", file=sys.stderr)

    # Grand-total cross-checks against the summary specs — the "everything reconciles"
    # proof. The assembly sum is taken over marks the Відправна actually lists, so a
    # mark missing from it (see ``not_listed``) does not skew the comparison.
    not_listed = [a["code"] for a in assemblies_out if a["code"] not in otp_data]
    asm_sum = sum(
        float(a["unit_weight_kg"]) * a["quantity_planned"]
        for a in assemblies_out
        if a["unit_weight_kg"] and a["code"] in otp_data
    )
    part_sum = sum(
        float(r["unit_weight_kg"]) * r["qty_total"] for r in details_by_pos.values()
    )
    otpravna_total = spec_grand_total(otpravna, "Усього:")
    tsm = next(iter(sorted(spec_dir.glob("ТСМ*.pdf"))), None)
    tsm_total = spec_grand_total(tsm, "Загальна маса металу")

    def _delta(got: float, want: float | None) -> str:
        return f"Δ={abs(got - want) / want * 100:.3f}%" if want else "(no anchor)"

    print(
        f"  checksum marks: Σ(listed unit×qty)={asm_sum:.2f} vs Відправна Усього="
        f"{otpravna_total or 0:.2f}  {_delta(asm_sum, otpravna_total)}",
        file=sys.stderr,
    )
    print(
        f"  checksum metal: Σ(part unit×qty_total)={part_sum:.2f} vs ТСМ="
        f"{tsm_total or 0:.2f}  {_delta(part_sum, tsm_total)}",
        file=sys.stderr,
    )
    if not_listed:
        print(
            f"  marks NOT in Відправна ({len(not_listed)}) — qty_planned defaulted to 1, "
            f"engineer to confirm: {not_listed}",
            file=sys.stderr,
        )

    if strict and failed_marks:
        raise RuntimeError(
            f"--strict: {len(failed_marks)} marks failed weight reconciliation"
        )

    # 8. Pack canonical output
    return {
        "schema_version": SCHEMA_VERSION,
        "project": {
            "code": "KOZV",
            "name": "Козівка",
            "customer_name": "Нове будівництво складської будівлі в с. Козівка",
            "notes": "",
        },
        "materials": materials,
        "parts": parts_out,
        "assemblies": assemblies_out,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--source-dir", default=str(DEFAULT_SOURCE))
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    ap.add_argument(
        "--strict",
        action="store_true",
        help="Fail if any detail PDF fails to parse or any mark fails weight reconciliation.",
    )
    args = ap.parse_args()

    source = Path(args.source_dir)
    out = Path(args.out)
    if not source.exists():
        print(f"!! source dir not found: {source}", file=sys.stderr)
        return 1

    data = build(source, strict=args.strict)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    print(
        f"\n✓ wrote {out} — "
        f"{len(data['materials'])} materials, "
        f"{len(data['parts'])} parts, "
        f"{len(data['assemblies'])} assemblies",
        file=sys.stderr,
    )

    bom_count = sum(len(a["components"]) for a in data["assemblies"])
    bom_marks = sum(1 for a in data["assemblies"] if a["components"])
    print(
        f"  BOM: {bom_count} component rows across {bom_marks}/{len(data['assemblies'])} marks",
        file=sys.stderr,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
