#!/usr/bin/env python3
"""Generate a self-contained HTML report mapping every backend API endpoint to
its frontend consumers, lifecycle position, and consolidation candidates.

Run::

    python scripts/build_api_map.py                # default localhost:8000
    python scripts/build_api_map.py --openapi-file /tmp/openapi.json
    python scripts/build_api_map.py --output docs/api-map.html

Inputs (auto-detected):
  * Backend OpenAPI spec at http://localhost:8000/api/openapi.json
    (override with --openapi-url or --openapi-file).
  * Backend api.py modules under backend/apps/*/api.py.
  * Frontend sources under frontend/src/ (Orval-generated client +
    feature wrappers + TanStack file-based routes).

Output: a single self-contained HTML file (default docs/api-map.html) with
inline CSS/JS and embedded JSON data — no CDN required.
"""

from __future__ import annotations

import argparse
import ast
import html
import json
import re
import sys
import urllib.error
import urllib.request
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
BACKEND_APPS = REPO_ROOT / "backend" / "apps"
FRONTEND_SRC = REPO_ROOT / "frontend" / "src"
DEFAULT_OUTPUT = REPO_ROOT / "docs" / "api-map.html"
DEFAULT_OPENAPI_URL = "http://localhost:8000/api/openapi.json"

NINJA_METHODS = {"get", "post", "put", "patch", "delete"}


# ---------------------------------------------------------------------------
# OpenAPI loading
# ---------------------------------------------------------------------------


def load_openapi(url: str | None, file: Path | None) -> dict[str, Any]:
    if file:
        return json.loads(file.read_text())
    target = url or DEFAULT_OPENAPI_URL
    try:
        with urllib.request.urlopen(target, timeout=10) as resp:
            return json.loads(resp.read().decode())
    except (urllib.error.URLError, OSError) as exc:
        print(
            f"Failed to fetch {target!r}: {exc}.\n"
            "Hint: ensure the dev backend is running (`./scripts/dev-up.sh -d`) or pass "
            "--openapi-file with a cached copy of openapi.json.",
            file=sys.stderr,
        )
        raise SystemExit(2) from exc


# ---------------------------------------------------------------------------
# Backend AST scan: operationId → (file, line, handler)
# ---------------------------------------------------------------------------


@dataclass
class BackendHandler:
    operation_id: str
    file: str
    line: int
    handler: str
    auth: str
    summary: str


def scan_backend() -> dict[str, BackendHandler]:
    """Walk backend/apps/*/api.py and index Ninja route handlers.

    Ninja's default operation_id is `{module_dotted_path}_{function_name}`.
    `apps.bom.api.create_part_endpoint` → `apps_bom_api_create_part_endpoint`.
    """
    index: dict[str, BackendHandler] = {}
    if not BACKEND_APPS.exists():
        return index

    for api_file in sorted(BACKEND_APPS.glob("*/api.py")):
        # Ninja default operation_id = "{module_dotted_path_with_underscores}_{fn}"
        # e.g. apps/bom/api.py + list_assemblies → "apps_bom_api_list_assemblies".
        module_name = (
            api_file.relative_to(REPO_ROOT / "backend")
            .with_suffix("")
            .as_posix()
            .replace("/", "_")
        )
        try:
            tree = ast.parse(api_file.read_text(), filename=str(api_file))
        except SyntaxError:
            continue
        for node in ast.walk(tree):
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            for dec in node.decorator_list:
                info = extract_route_decorator(dec)
                if not info:
                    continue
                _method, _path, auth_hint = info
                op_id = f"{module_name}_{node.name}"
                rel = api_file.relative_to(REPO_ROOT).as_posix()
                docstring = (ast.get_docstring(node) or "").strip().splitlines()
                summary = docstring[0] if docstring else ""
                index[op_id] = BackendHandler(
                    operation_id=op_id,
                    file=rel,
                    line=node.lineno,
                    handler=node.name,
                    auth=auth_hint or "(default)",
                    summary=summary,
                )
                break
    return index


def extract_route_decorator(dec: ast.expr) -> tuple[str, str, str] | None:
    """Pull (method, path, auth_hint) out of a @router.<method>(...) call."""
    if not isinstance(dec, ast.Call):
        return None
    func = dec.func
    method = None
    if isinstance(func, ast.Attribute) and func.attr in NINJA_METHODS:
        method = func.attr
    elif isinstance(func, ast.Name) and func.id in NINJA_METHODS:
        method = func.id
    if not method:
        return None
    path = ""
    if dec.args:
        first = dec.args[0]
        if isinstance(first, ast.Constant) and isinstance(first.value, str):
            path = first.value
    auth_hint = ""
    for kw in dec.keywords:
        if kw.arg == "auth":
            try:
                auth_hint = ast.unparse(kw.value)
            except Exception:
                auth_hint = "?"
    return method, path, auth_hint


# ---------------------------------------------------------------------------
# Frontend scan
# ---------------------------------------------------------------------------


# Match every Orval-generated symbol shape:
#   apps...        — raw fn (lowercase first)
#   useApps...     — react-query hook
#   getApps...     — factory (QueryKey/QueryOptions/Url)
#   Apps...        — type alias (QueryError/QueryResult/Params/Body/...)
HOOK_RE = re.compile(r"\b(?:apps|useApps|getApps|Apps)[A-Z][A-Za-z0-9]*\b")
IMPORT_RE = re.compile(r"""from\s+['"]([^'"]+)['"]""", re.MULTILINE)
TS_EXTENSIONS = (".ts", ".tsx")


def derive_feature(rel_path: str) -> str:
    """Витягти ім'я frontend-фічера з шляху файлу.

    Examples:
      "frontend/src/features/work-orders/hooks/use-xxx.ts"  → "work-orders"
      "frontend/src/features/references/users/use-yyy.ts"   → "references"
      "frontend/src/routes/work-orders/$id.tsx"             → "routes:work-orders"
      "frontend/src/lib/api/generated/foo.ts"               → "api-generated"
      "frontend/src/components/documents/x.tsx"             → "components"
    """
    p = rel_path.removeprefix("frontend/src/")
    if p.startswith("features/"):
        parts = p.split("/")
        return parts[1] if len(parts) > 1 else "features"
    if p.startswith("routes/"):
        parts = p.split("/")
        return "routes:" + parts[1] if len(parts) > 1 else "routes"
    if p.startswith("lib/api/generated"):
        return "api-generated"
    if p.startswith("lib/"):
        parts = p.split("/")
        return "lib:" + parts[1] if len(parts) > 1 else "lib"
    if p.startswith("components/"):
        return "components"
    return p.split("/")[0] if "/" in p else "root"


def endpoint_anchor(method: str, path: str) -> str:
    """Стабільний URL-anchor для endpoint: `ep-GET-api-work-orders-id-post`.

    Працює як deep-link target і як CSS id selector.
    """
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", path).strip("-")
    return f"ep-{method}-{slug}"


def grep_pattern_for(ep: dict) -> str:
    """Готовий grep-shell-pattern для пошуку endpoint у frontend.

    Покриває: хук, raw-fn, path-template ('${id}' замість '{id}').
    """
    parts: list[str] = []
    if ep.get("hook"):
        parts.append(ep["hook"])
    if ep.get("raw_fn") and ep["raw_fn"] != ep.get("hook"):
        parts.append(ep["raw_fn"])
    # path with templates removed (e.g. /api/work-orders/{id}/post → /api/work-orders/)
    base = re.sub(r"\{[^}]+\}", "", ep["path"]).rstrip("/")
    if base:
        parts.append(base)
    return " | ".join(parts) if parts else ep["path"]

# Suffixes Orval adds to a base operationId for related symbols.
# We strip them to recover the canonical camelCase operationId form
# (`appsBomApiListProjects`) and group all symbol mentions together.
ORVAL_SUFFIXES = (
    "QueryKey",
    "QueryOptions",
    "QueryResult",
    "QueryError",
    "SuspenseQueryOptions",
    "SuspenseQueryResult",
    "InfiniteQueryOptions",
    "InfiniteQueryResult",
    "MutationOptions",
    "MutationResult",
    "MutationError",
    "MutationBody",
    "Response",
    "Params",
    "Body",
    "Url",
    "200",
    "201",
    "204",
    "400",
    "404",
    "409",
    "422",
)


def canonicalize_hook(name: str) -> str:
    """Strip Orval's `use|get` prefix and suffix decorations, return camelCase
    operationId-like core. `getAppsBomApiListProjectsQueryKey` →
    `appsBomApiListProjects`. `AppsBomApiListProjectsQueryResult` → `appsBomApiListProjects`.
    """
    core = name
    if core.startswith("use"):
        core = core[3:]
    elif core.startswith("get"):
        core = core[3:]
    # Trim known suffixes
    for suf in ORVAL_SUFFIXES:
        if core.endswith(suf):
            core = core[: -len(suf)]
            break
    # Lowercase first char (`AppsBomApi...` → `appsBomApi...`)
    if core[:4] == "Apps":
        core = core[0].lower() + core[1:]
    return core


@dataclass
class FrontendFile:
    rel: str
    hooks: set[str] = field(default_factory=set)
    imports: set[str] = field(default_factory=set)


def scan_frontend() -> tuple[dict[str, FrontendFile], dict[str, set[str]]]:
    """Returns (file_index, canonical_key → files).

    canonical_key is the camelCase operationId form (e.g. `appsBomApiListProjects`)
    so any Orval-generated symbol referring to that endpoint — the hook
    `useAppsBomApiListProjects`, raw fn `appsBomApiListProjects`, key factory
    `getAppsBomApiListProjectsQueryKey`, options factory
    `getAppsBomApiListProjectsQueryOptions`, error type
    `AppsBomApiListProjectsQueryError`, etc — all collapse to the same bucket.
    """
    files: dict[str, FrontendFile] = {}
    hook_to_files: dict[str, set[str]] = defaultdict(set)
    if not FRONTEND_SRC.exists():
        return files, hook_to_files

    skip_segments = {"generated", "__snapshots__", "test", "tests"}
    for path in sorted(FRONTEND_SRC.rglob("*")):
        if not path.is_file() or path.suffix not in TS_EXTENSIONS:
            continue
        if set(path.relative_to(FRONTEND_SRC).parts) & skip_segments:
            continue
        rel = path.relative_to(REPO_ROOT).as_posix()
        try:
            text = path.read_text(errors="ignore")
        except OSError:
            continue
        raw_hits = set(HOOK_RE.findall(text))
        canonical = {canonicalize_hook(h) for h in raw_hits}
        imports = set(IMPORT_RE.findall(text))
        files[rel] = FrontendFile(rel=rel, hooks=canonical, imports=imports)
        for key in canonical:
            hook_to_files[key].add(rel)
    return files, hook_to_files


def resolve_import(source_file: str, import_path: str) -> str | None:
    if import_path.startswith("@/"):
        target = FRONTEND_SRC / import_path[2:]
    elif import_path.startswith(".") or import_path.startswith(".."):
        target = ((REPO_ROOT / source_file).parent / import_path).resolve()
    else:
        return None
    candidates = [
        target,
        target.with_suffix(".ts"),
        target.with_suffix(".tsx"),
        target / "index.ts",
        target / "index.tsx",
    ]
    for cand in candidates:
        try:
            if cand.is_file() and str(cand).startswith(str(REPO_ROOT)):
                return cand.relative_to(REPO_ROOT).as_posix()
        except OSError:
            continue
    return None


def transitive_closure(
    start: str, files: dict[str, FrontendFile], max_depth: int = 10
) -> set[str]:
    seen = {start}
    frontier = [start]
    for _ in range(max_depth):
        next_frontier: list[str] = []
        for f in frontier:
            ff = files.get(f)
            if not ff:
                continue
            for imp in ff.imports:
                resolved = resolve_import(f, imp)
                if resolved and resolved not in seen and resolved in files:
                    seen.add(resolved)
                    next_frontier.append(resolved)
        if not next_frontier:
            break
        frontier = next_frontier
    return seen


def file_to_route(rel: str) -> str | None:
    prefix = "frontend/src/routes/"
    if not rel.startswith(prefix):
        return None
    tail = rel[len(prefix) :]
    if tail in {"__root.tsx", "__root.ts"}:
        return "(root)"
    for ext in TS_EXTENSIONS:
        if tail.endswith(ext):
            tail = tail[: -len(ext)]
            break
    segments = []
    for seg in tail.split("/"):
        if seg == "index":
            continue
        if seg.startswith("_") and seg != "_layout":
            return None
        if seg == "_layout":
            continue
        segments.append(seg)
    return "/" + "/".join(segments) if segments else "/"


# ---------------------------------------------------------------------------
# Operation classification
# ---------------------------------------------------------------------------


def operation_id_to_hook(op_id: str) -> str:
    parts = op_id.split("_")
    camel = "".join(p[:1].upper() + p[1:] for p in parts if p)
    return "use" + camel


def operation_id_to_raw(op_id: str) -> str:
    parts = op_id.split("_")
    if not parts:
        return op_id
    head, *rest = parts
    return head + "".join(p[:1].upper() + p[1:] for p in rest if p)


def classify(path: str, tag: str) -> tuple[str, str]:
    p = path
    if p.startswith("/api/health") or p.startswith("/api/auth"):
        return ("Auth & System", "Auth")
    if p.startswith("/api/users") or p.startswith("/api/positions"):
        return ("References", "Users & positions")
    if p.startswith("/api/catalog/materials"):
        return ("Catalog", "Materials")
    if "drawing" in p:
        return ("BOM", "Drawings")
    if "nomenclature-groups" in p or "global-nomenclature-tree" in p:
        return ("BOM", "Nomenclature groups")
    if "units-of-measure" in p:
        return ("References", "Units")
    if "assembly-components" in p or "/components/" in p:
        return ("BOM", "Components")
    if "used-in" in p:
        return ("BOM", "Used-in lookups")
    if "structure-tree" in p:
        return ("BOM", "Structure tree")
    if "parts-availability" in p or "assemblies-availability" in p:
        return ("BOM", "Availability")
    if "material-issues" in p:
        return ("Documents", "Material issues")
    if "/reports" in p or "production-reports" in p:
        return ("Documents", "Production reports")
    if "goods-receipts" in p:
        return ("Documents", "Goods receipts")
    if "stock-receipts" in p:
        return ("Documents", "Stock receipts")
    if "/parts" in p:
        return ("BOM", "Parts")
    if "/assemblies" in p:
        return ("BOM", "Assemblies")
    if re.match(r"^/api/projects(?:/\{project_id\})?$", p):
        return ("BOM", "Projects")
    if "storekeeping" in p:
        return ("Work Orders", "Storekeeping dashboard")
    if "task-lines" in p:
        return ("Work Orders", "Task lines")
    if "issue-lines" in p:
        return ("Work Orders", "Issue lines")
    if "output-lines" in p:
        return ("Work Orders", "Output lines")
    if "cut-plan" in p:
        return ("Work Orders", "Cut plan (read-only)")
    if "/operations" in p:
        return ("References", "Operations")
    if "work-orders" in p:
        return ("Work Orders", "Work order CRUD & state")
    if "material-stock-items" in p:
        return ("Inventory", "Material stock items (remnants)")
    if "material-stock-lots" in p:
        return ("Inventory", "Material stock lots (raw)")
    if "stock-lots" in p:
        return ("Inventory", "Stock lots (parts/assemblies)")
    if "deficits" in p:
        return ("Work Orders", "Deficits")
    return (tag.capitalize() if tag else "Other", "Other")


# ---------------------------------------------------------------------------
# Duplicate / lifecycle detection
# ---------------------------------------------------------------------------


def norm_path(path: str) -> str:
    return re.sub(r"\{[^}]+\}", "{_}", path).rstrip("/")


def detect_trailing_slash_dups(endpoints: list[dict]) -> list[tuple[str, str]]:
    pairs = []
    by_key: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for e in endpoints:
        by_key[(e["method"], norm_path(e["path"]))].append(e)
    for entries in by_key.values():
        if len(entries) < 2:
            continue
        if len({e["path"].endswith("/") for e in entries}) > 1:
            for i in range(len(entries)):
                for j in range(i + 1, len(entries)):
                    pairs.append((entries[i]["op_id"], entries[j]["op_id"]))
    return pairs


def detect_scoped_global_pairs(endpoints: list[dict]) -> list[tuple[str, str, str]]:
    by_method_tail: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for e in endpoints:
        path = e["path"]
        m = re.match(
            r"^/api/projects/\{project_id\}(?:/work-orders/\{work_order_id\})?/(.*)$",
            path,
        )
        if m:
            tail = "/" + m.group(1)
            by_method_tail[(e["method"], norm_path(tail))].append(
                {"endpoint": e, "kind": "scoped"}
            )
            continue
        if path.startswith("/api/") and not path.startswith("/api/projects/"):
            tail = path[len("/api"):]
            by_method_tail[(e["method"], norm_path(tail))].append(
                {"endpoint": e, "kind": "global"}
            )

    pairs: list[tuple[str, str, str]] = []
    for (method, tail), entries in by_method_tail.items():
        kinds = {entry["kind"] for entry in entries}
        if {"scoped", "global"} <= kinds:
            scoped = [x["endpoint"] for x in entries if x["kind"] == "scoped"]
            globals_ = [x["endpoint"] for x in entries if x["kind"] == "global"]
            for s in scoped:
                for g in globals_:
                    pairs.append(
                        (s["op_id"], g["op_id"], f"{method} tail {tail}")
                    )
    return pairs


# ---------------------------------------------------------------------------
# Endpoint assembly + linking
# ---------------------------------------------------------------------------


def build_endpoints(spec: dict, backend_idx: dict[str, BackendHandler]) -> list[dict]:
    endpoints: list[dict] = []
    for path, methods in spec.get("paths", {}).items():
        for method, op in methods.items():
            if method.lower() not in NINJA_METHODS:
                continue
            op_id = op.get("operationId", "")
            tag = (op.get("tags") or ["other"])[0]
            group, subgroup = classify(path, tag)
            hook = operation_id_to_hook(op_id) if op_id else ""
            raw_fn = operation_id_to_raw(op_id) if op_id else ""
            backend = backend_idx.get(op_id)

            request_schema = ""
            request_body = op.get("requestBody")
            if isinstance(request_body, dict):
                content = request_body.get("content", {})
                first = next(iter(content.values()), {})
                ref = (first.get("schema") or {}).get("$ref", "")
                request_schema = ref.rsplit("/", 1)[-1] if ref else ""

            response_schema = ""
            for status, resp in (op.get("responses") or {}).items():
                if not status.startswith("2"):
                    continue
                content = (resp or {}).get("content", {})
                first = next(iter(content.values()), {})
                schema = (first or {}).get("schema") or {}
                if "$ref" in schema:
                    response_schema = schema["$ref"].rsplit("/", 1)[-1]
                    break
                if schema.get("type") == "array":
                    items = schema.get("items", {})
                    if "$ref" in items:
                        response_schema = (
                            "list[" + items["$ref"].rsplit("/", 1)[-1] + "]"
                        )
                        break

            ep_dict = {
                "op_id": op_id,
                "method": method.upper(),
                "path": path,
                "tag": tag,
                "group": group,
                "subgroup": subgroup,
                "summary": (op.get("summary") or "").strip()
                or (backend.summary if backend else ""),
                "hook": hook,
                "raw_fn": raw_fn,
                "request_schema": request_schema,
                "response_schema": response_schema,
                "file": backend.file if backend else "",
                "line": backend.line if backend else 0,
                "handler": backend.handler if backend else "",
                "auth": backend.auth if backend else "(default)",
                "usage_files": [],
                "usage_count": 0,
                "routes": [],
                "features": [],
                "duplicate_partners": [],
                "status": "active",
            }
            ep_dict["anchor"] = endpoint_anchor(ep_dict["method"], ep_dict["path"])
            ep_dict["grep_pattern"] = grep_pattern_for(ep_dict)
            endpoints.append(ep_dict)
    endpoints.sort(key=lambda e: (e["group"], e["subgroup"], e["path"], e["method"]))
    return endpoints


def path_template_to_url_regex(path: str) -> re.Pattern:
    r"""Build a regex that matches occurrences of `path` as a URL string in
    frontend source — accepts both literal segments and template-string
    interpolations like ``${userId}``.

    Examples (where BT denotes a backtick)::

        /api/users               → matches '/api/users', "/api/users?..." but NOT /api/users/123
        /api/users/{id}          → matches '/api/users/${id}', BT/api/users/42BT
        /api/users/{id}/archive  → matches BT/api/users/${id}/archiveBT
    """
    # Split on {param} placeholders, escape literal segments separately
    parts = re.split(r"\{[^}]+\}", path)
    escaped = [re.escape(p) for p in parts]
    # Each placeholder = "one path segment" (not slash, not quote, not ? # ;)
    placeholder = r"[^'\"`/?#;\s]+"
    body = placeholder.join(escaped)
    # Anchor: must be preceded by a string-opener (', ", `) so we don't
    # match inside comments or unrelated text. Followed by a string-closer,
    # query-string, fragment, or end-of-line. NOT followed by `/` — that
    # would mean a longer path that should match a different endpoint.
    pattern = r"['\"`]" + body + r"(?=['\"`?#]|$)"
    return re.compile(pattern, re.MULTILINE)


def scan_frontend_url_strings(
    endpoints: list[dict], files: dict[str, FrontendFile]
) -> dict[str, set[str]]:
    """For each endpoint, find frontend files that mention its path template
    as a string literal (covers hand-rolled `customFetch('/api/...')` calls
    that bypass the Orval-generated client).

    Returns ``{op_id: set[file_rel_path]}``.
    """
    compiled = [(ep["op_id"], path_template_to_url_regex(ep["path"])) for ep in endpoints]
    op_to_files: dict[str, set[str]] = defaultdict(set)
    for rel, ff in files.items():
        # Re-read file text (we discarded it during scan_frontend to save memory).
        try:
            text = (REPO_ROOT / rel).read_text(errors="ignore")
        except OSError:
            continue
        if "/api/" not in text:
            continue
        for op_id, rx in compiled:
            if rx.search(text):
                op_to_files[op_id].add(rel)
    return op_to_files


def link_usage(
    endpoints: list[dict],
    hook_to_files: dict[str, set[str]],
    files: dict[str, FrontendFile],
) -> None:
    """Compute, for every endpoint, the union of:
      - frontend files that import an Orval-generated symbol for it
        (``useAppsXxx``, ``appsXxx``, ``getAppsXxxQueryKey``, ...);
      - frontend files that mention the endpoint's path template as a
        string literal (hand-rolled ``customFetch('/api/...')`` callers).
    Then trace each route file's transitive import closure to surface
    "which routes reach this endpoint".
    """
    route_closures: dict[str, set[str]] = {}
    for rel in files:
        route = file_to_route(rel)
        if route is None:
            continue
        route_closures[route] = transitive_closure(rel, files)

    url_usage = scan_frontend_url_strings(endpoints, files)

    for ep in endpoints:
        usage_files = set()
        for name in {ep["hook"], ep["raw_fn"]}:
            if name:
                usage_files |= hook_to_files.get(name, set())
        usage_files |= url_usage.get(ep["op_id"], set())
        ep["usage_files"] = sorted(usage_files)
        ep["usage_count"] = len(usage_files)
        routes = set()
        for route, closure in route_closures.items():
            if usage_files & closure:
                routes.add(route)
        ep["routes"] = sorted(routes)
        # Phase B: derive FE features (Orval-generated не лічиться як справжній feature).
        features = {derive_feature(f) for f in usage_files}
        features.discard("api-generated")
        ep["features"] = sorted(features)


def annotate_status(endpoints: list[dict]) -> None:
    for e in endpoints:
        if e["path"].startswith("/api/health") or e["path"].startswith("/api/auth"):
            e["status"] = "system" if e["usage_count"] == 0 else "active"
        elif e["duplicate_partners"]:
            e["status"] = "dup"
        elif e["usage_count"] == 0:
            e["status"] = "orphan"
        else:
            e["status"] = "active"


def annotate_duplicates(
    endpoints: list[dict],
    trailing: list[tuple[str, str]],
    scoped: list[tuple[str, str, str]],
) -> None:
    by_op = {e["op_id"]: e for e in endpoints}
    for a, b in trailing:
        for x, y in ((a, b), (b, a)):
            other = by_op.get(y)
            if x in by_op and other:
                by_op[x]["duplicate_partners"].append(
                    {"kind": "trailing-slash", "op_id": y, "path": other["path"]}
                )
    for s, g, _ in scoped:
        for x, y, label in ((s, g, "global twin"), (g, s, "scoped twin")):
            other = by_op.get(y)
            if x in by_op and other:
                by_op[x]["duplicate_partners"].append(
                    {"kind": label, "op_id": y, "path": other["path"]}
                )


# ---------------------------------------------------------------------------
# Lifecycle map
# ---------------------------------------------------------------------------


def build_lifecycles(endpoints: list[dict]) -> list[dict]:
    """Зібрати state-machine view для кожного типу документа.

    Розкладає всі endpoint-и базового шляху на класи:
    - ``draft_ops``     — діють лише на DRAFT (POST create, PATCH update, DELETE).
    - ``posted_ops``    — діють лише на POSTED (GET read, DELETE-posted якщо є).
    - ``transition_post`` / ``transition_unpost`` — переходи між станами.
    - ``other_ops``     — інше (issue/recall/cancel якщо існують).

    Додає ``side_effect`` — коротку нотатку що документ робить на ``post``.
    """
    # base path → (display name, side-effect note, kind)
    DOC_BASES: list[tuple[str, str, str, str]] = [
        (
            "/api/work-orders",
            "Work Order",
            "validate + lock наряд; 0 stock-мутацій (ADR-0004)",
            "lock",
        ),
        (
            "/api/material-issues",
            "Material Issue · global",
            "склад → цех: consumes StockLot/MaterialStockLot на post",
            "consume",
        ),
        (
            "/api/projects/{project_id}/work-orders/{work_order_id}/material-issues",
            "Material Issue · scoped",
            "склад → цех: consumes stock на post",
            "consume",
        ),
        (
            "/api/production-reports",
            "Production Report · global",
            "pure work-log; 0 stock-мутацій (ADR-0003)",
            "log",
        ),
        (
            "/api/projects/{project_id}/work-orders/{work_order_id}/reports",
            "Production Report · scoped",
            "pure work-log; 0 stock-мутацій",
            "log",
        ),
        (
            "/api/warehouse/goods-receipts",
            "Goods Receipt",
            "цех → склад: produces StockLot/MaterialStockLot або повертає матеріал",
            "produce",
        ),
        (
            "/api/stock-receipts",
            "Stock Receipt · global",
            "external → склад: produces MaterialStockLot на post",
            "produce",
        ),
        (
            "/api/projects/{project_id}/stock-receipts",
            "Stock Receipt · scoped",
            "external → склад: produces stock на post",
            "produce",
        ),
    ]
    result = []
    for base, name, side_effect, kind in DOC_BASES:
        bucket = []
        for ep in endpoints:
            if ep["path"] == base or ep["path"].startswith(base + "/"):
                tail = ep["path"][len(base):]
                if "/lines" in tail or tail.count("/") > 3:
                    continue
                bucket.append(ep)
        if not bucket:
            continue
        ops = []
        for ep in bucket:
            suffix = ep["path"][len(base):] or "/"
            verb = "other"
            if "/post" in suffix and "/unpost" not in suffix:
                verb = "post"
            elif "/unpost" in suffix:
                verb = "unpost"
            elif "/cancel" in suffix:
                verb = "cancel"
            elif "/issue" in suffix and "/issue-lines" not in suffix:
                verb = "issue"
            elif "/recall" in suffix:
                verb = "recall"
            elif "drafts" in suffix:
                verb = "create-draft"
            elif ep["method"] == "POST" and suffix in ("/", ""):
                verb = "create"
            elif ep["method"] in ("PATCH", "PUT"):
                verb = "update"
            elif ep["method"] == "DELETE":
                verb = "delete"
            elif ep["method"] == "GET":
                verb = "read"
            ops.append(
                {
                    "method": ep["method"],
                    "verb": verb,
                    "suffix": suffix,
                    "path": ep["path"],
                    "op_id": ep["op_id"],
                    "anchor": ep.get("anchor", ""),
                }
            )
        verbs_present = {o["verb"] for o in ops}
        # Класифікуємо ops за тим, у якому стані / переході вони живуть.
        draft_ops = [
            o for o in ops if o["verb"] in ("create", "create-draft", "update", "delete")
        ]
        posted_ops = [o for o in ops if o["verb"] == "read"]
        transition_post = [o for o in ops if o["verb"] == "post"]
        transition_unpost = [o for o in ops if o["verb"] == "unpost"]
        other_ops = [
            o for o in ops if o["verb"] in ("issue", "recall", "cancel", "other")
        ]
        result.append(
            {
                "name": name,
                "base": base,
                "side_effect": side_effect,
                "kind": kind,
                "ops": ops,
                "draft_ops": draft_ops,
                "posted_ops": posted_ops,
                "transition_post": transition_post,
                "transition_unpost": transition_unpost,
                "other_ops": other_ops,
                "has_post": "post" in verbs_present,
                "has_unpost": "unpost" in verbs_present,
                "has_delete": "delete" in verbs_present,
                "has_create": "create" in verbs_present or "create-draft" in verbs_present,
                "has_update": "update" in verbs_present,
                "has_read": "read" in verbs_present,
                "asymmetric": "post" in verbs_present and "unpost" not in verbs_present,
                "reversible": "post" in verbs_present and "unpost" in verbs_present,
            }
        )
    result.sort(key=lambda d: -len(d["ops"]))
    return result


# ---------------------------------------------------------------------------
# Consolidation candidates
# ---------------------------------------------------------------------------


def build_consolidations(
    endpoints: list[dict],
    trailing: list[tuple[str, str]],
    scoped: list[tuple[str, str, str]],
) -> list[dict]:
    by_op = {e["op_id"]: e for e in endpoints}
    out: list[dict] = []

    for a, b in trailing:
        ea, eb = by_op.get(a), by_op.get(b)
        if not ea or not eb:
            continue
        out.append(
            {
                "title": "Trailing-slash twin",
                "kind": "trailing-slash",
                "reason": "Дві версії одного path: з і без trailing slash. Зазвичай одна — lightweight, інша — rich. Дублює clients, схеми і тести.",
                "risk": "low",
                "endpoints": [
                    {"method": ea["method"], "path": ea["path"]},
                    {"method": eb["method"], "path": eb["path"]},
                ],
            }
        )

    # Group scoped-vs-global by resource family
    by_resource: dict[str, list[tuple[str, str]]] = defaultdict(list)
    for s, g, _ in scoped:
        ea, eb = by_op.get(s), by_op.get(g)
        if not ea or not eb:
            continue
        # extract resource family from global path tail
        m = re.match(r"^/api/([^/]+)", eb["path"])
        family = m.group(1) if m else "(other)"
        by_resource[family].append((s, g))
    for family, pairs in by_resource.items():
        eps = []
        unique = list({(s, g) for s, g in pairs})
        for s, g in unique[:1]:
            ea, eb = by_op.get(s), by_op.get(g)
            if not ea or not eb:
                continue
            eps = [
                {"method": ea["method"], "path": ea["path"]},
                {"method": eb["method"], "path": eb["path"]},
            ]
        if not eps:
            continue
        out.append(
            {
                "title": f"Scoped vs global · {family}",
                "kind": "scoped-vs-global",
                "reason": (
                    f"Знайдено {len(unique)} пар(а/и) endpoint-ів родини "
                    f"`/{family}`: один проєкт-скоупований через "
                    "`/projects/{project_id}/work-orders/{wo_id}/...`, інший — глобальний. "
                    "ADR-0003 Iter 2 створив standalone editor → подвоєний шар. "
                    "Якщо обидва редактори активні — лишити; якщо ні — видалити невикористовуваний."
                ),
                "risk": "med",
                "endpoints": eps,
            }
        )

    stock_lots = [e for e in endpoints if e["path"].endswith("/stock-lots") or "/stock-lots/" in e["path"]]
    msl = [e for e in endpoints if "material-stock-lots" in e["path"]]
    if stock_lots and msl:
        out.append(
            {
                "title": "Parallel lot hierarchies",
                "kind": "parallel-hierarchy",
                "reason": (
                    "Дві паралельні моделі lot-ів: `stock-lots/*` (parts/assemblies) і "
                    "`material-stock-lots/*` (raw materials). UI має дві подібні таблиці; "
                    "query/mutation wrapper-и подвоєні. Можна об'єднати під discriminator-полем "
                    "`item_kind` (або лишити явний поділ, якщо domain-correctness важливіша)."
                ),
                "risk": "high",
                "endpoints": [
                    {"method": "GET", "path": "/api/projects/{project_id}/stock-lots"},
                    {
                        "method": "GET",
                        "path": "/api/projects/{project_id}/material-stock-lots",
                    },
                ],
            }
        )

    return out


# ---------------------------------------------------------------------------
# HTML rendering — pure string concatenation, no innerHTML on the client
# ---------------------------------------------------------------------------


def esc(s: Any) -> str:
    return html.escape(str(s or ""), quote=True)


def render_treemap(endpoints: list[dict]) -> str:
    groups: dict[str, dict[str, int]] = {}
    for e in endpoints:
        info = groups.setdefault(e["group"], {"count": 0, "used": 0, "orphan": 0, "dup": 0})
        info["count"] += 1
        if e["status"] == "active":
            info["used"] += 1
        elif e["status"] == "orphan":
            info["orphan"] += 1
        elif e["status"] == "dup":
            info["dup"] += 1
    if not groups:
        return ""
    max_count = max(g["count"] for g in groups.values()) or 1
    tiles = []
    # Пропорційне sizing: flex-basis пропорційно count (мінімум 140px, максимум 360px).
    for g, info in sorted(groups.items(), key=lambda kv: -kv[1]["count"]):
        ratio = info["count"] / max_count
        basis = round(140 + ratio * 220)  # 140..360 px
        font = round(20 + ratio * 12)  # 20..32 px
        sub_parts = [f'<span>{info["used"]} used</span>']
        if info["orphan"]:
            sub_parts.append(f'<span class="o">{info["orphan"]} orphan</span>')
        if info["dup"]:
            sub_parts.append(f'<span class="d">{info["dup"]} dup</span>')
        tiles.append(
            f'<div class="tm-tile" data-group="{esc(g)}" '
            f'style="flex: 1 1 {basis}px; max-width: 400px;">'
            f'<div class="g">{esc(g)}</div>'
            f'<div><span class="n" style="font-size:{font}px;">{info["count"]}</span></div>'
            f'<div class="sub">{" · ".join(sub_parts)}</div>'
            "</div>"
        )
    return '<div class="treemap" id="treemap">' + "".join(tiles) + "</div>"


def _copy_chip(value: str, label: str | None = None, cls: str = "") -> str:
    """Маленька chip-кнопка з click-to-copy. Текст всередині — `label` або `value`.
    `data-copy` тримає реальний content; візуально chip має icon ⧉.
    """
    display = label if label is not None else value
    return (
        f'<button type="button" class="copy-chip {cls}" data-copy="{esc(value)}" '
        f'title="Copy: {esc(value)}">'
        f'<span class="copy-label mono">{esc(display)}</span>'
        f'<span class="copy-icon" aria-hidden="true">⧉</span>'
        "</button>"
    )


def _features_pills(features: list[str], limit: int = 3) -> str:
    if not features:
        return '<span class="feature-pill empty">—</span>'
    shown = features[:limit]
    overflow = len(features) - len(shown)
    out = "".join(f'<span class="feature-pill">{esc(f)}</span>' for f in shown)
    if overflow > 0:
        out += f'<span class="feature-pill overflow" title="{esc(", ".join(features[limit:]))}">+{overflow}</span>'
    return out


def render_table(endpoints: list[dict]) -> str:
    rows: list[str] = []
    last_subgroup = None
    # Aggregate per (group, subgroup) for richer group-row label.
    group_agg: dict[tuple[str, str], dict[str, int]] = defaultdict(
        lambda: {"total": 0, "used": 0, "orphan": 0, "dup": 0}
    )
    for e in endpoints:
        a = group_agg[(e["group"], e["subgroup"])]
        a["total"] += 1
        if e["status"] == "active":
            a["used"] += 1
        elif e["status"] == "orphan":
            a["orphan"] += 1
        elif e["status"] == "dup":
            a["dup"] += 1

    for e in endpoints:
        key = (e["group"], e["subgroup"])
        if key != last_subgroup:
            a = group_agg[key]
            stats: list[str] = [f'{a["total"]} total']
            if a["used"]:
                stats.append(f'<span class="g-used">{a["used"]} used</span>')
            if a["orphan"]:
                stats.append(f'<span class="g-orphan">{a["orphan"]} orphan</span>')
            if a["dup"]:
                stats.append(f'<span class="g-dup">{a["dup"]} dup</span>')
            rows.append(
                f'<tr class="group-row" data-group="{esc(e["group"])}">'
                f'<td colspan="8">'
                f'<span class="g-name">{esc(e["group"])}</span>'
                f'<span class="g-sep">·</span>'
                f'<span class="g-sub">{esc(e["subgroup"])}</span>'
                f'<span class="g-stats">{" · ".join(stats)}</span>'
                "</td></tr>"
            )
            last_subgroup = key

        usage_cls = "zero" if e["usage_count"] == 0 else ("many" if e["usage_count"] >= 3 else "")
        pill_label = {
            "active": "● used",
            "dup": "◆ duplicate",
            "orphan": "✕ orphan",
            "system": "○ system",
        }[e["status"]]
        # search text — додаю features + summary + grep_pattern + file для повного покриття
        search_text = " ".join(
            [
                e["path"],
                e["hook"],
                e["handler"],
                e["summary"],
                e["op_id"],
                e["file"],
                " ".join(e.get("features", [])),
            ]
        ).lower()
        summary_short = e["summary"][:80] if e["summary"] else ""
        rows.append(
            f'<tr class="ep" id="{esc(e["anchor"])}" data-op="{esc(e["op_id"])}" '
            f'data-method="{e["method"]}" '
            f'data-group="{esc(e["group"])}" data-status="{e["status"]}" '
            f'data-features="{esc(" ".join(e.get("features", [])))}" '
            f'data-search="{esc(search_text)}">'
            f'<td class="method method-{e["method"]}">{e["method"]}</td>'
            f'<td class="path mono"><span class="path-text">{esc(e["path"])}</span></td>'
            f'<td class="summary">{esc(summary_short)}</td>'
            f'<td class="features">{_features_pills(e.get("features", []))}</td>'
            f'<td class="mono backend">{esc(e["file"].replace("backend/apps/", ""))}:{e["line"]}</td>'
            f'<td class="mono hook">{esc(e["hook"]) if e["hook"] else "—"}</td>'
            f'<td class="usage {usage_cls}">{e["usage_count"]}</td>'
            f'<td><span class="status-pill {e["status"]}">{pill_label}</span></td>'
            "</tr>"
        )
        rows.append(render_detail_row(e))
    return "".join(rows)


def render_detail_row(e: dict) -> str:
    partners = "".join(
        f'<span class="partner">{esc(p["kind"])}: {esc(p["path"])}</span>'
        for p in e["duplicate_partners"]
    )
    files_by_feature: dict[str, list[str]] = defaultdict(list)
    for f in e["usage_files"]:
        files_by_feature[derive_feature(f)].append(f)

    if files_by_feature:
        files_html_parts: list[str] = []
        for feat in sorted(files_by_feature):
            file_chips = "".join(
                f'<span class="file">{esc(f)}</span>' for f in files_by_feature[feat]
            )
            files_html_parts.append(
                f'<div class="feature-group">'
                f'<span class="feature-pill">{esc(feat)}</span>'
                f'<div class="feature-files">{file_chips}</div>'
                "</div>"
            )
        files_html = "".join(files_html_parts)
    else:
        files_html = '<span class="file orphan">no frontend usage detected</span>'

    routes = "".join(f'<span class="file">{esc(r)}</span>' for r in e["routes"])
    if not routes:
        routes = '<span class="file orphan">(no route reaches this endpoint)</span>'

    # Section 1: identity + copy-chips
    path_chip = _copy_chip(e["path"], cls="primary")
    op_id_chip = _copy_chip(e["op_id"]) if e["op_id"] else ""
    hook_chip = _copy_chip(e["hook"]) if e["hook"] else ""
    raw_fn_chip = _copy_chip(e["raw_fn"]) if e["raw_fn"] and e["raw_fn"] != e["hook"] else ""
    backend_chip = (
        _copy_chip(f'{e["file"]}:{e["line"]}', label=f'{e["file"].replace("backend/apps/", "")}:{e["line"]}')
        if e["file"]
        else ""
    )
    grep_chip = _copy_chip(e["grep_pattern"], cls="grep") if e.get("grep_pattern") else ""

    chip_rows: list[str] = []
    chip_rows.append(f'<div class="chip-row"><span class="chip-label">Path</span>{path_chip}</div>')
    if op_id_chip:
        chip_rows.append(
            f'<div class="chip-row"><span class="chip-label">operationId</span>{op_id_chip}</div>'
        )
    if hook_chip:
        chip_rows.append(
            f'<div class="chip-row"><span class="chip-label">Hook</span>{hook_chip}{raw_fn_chip}</div>'
        )
    if backend_chip:
        chip_rows.append(
            f'<div class="chip-row"><span class="chip-label">Backend</span>{backend_chip}'
            f'<span class="chip-meta mono">{esc(e["handler"])}() · auth: {esc(e["auth"])}</span></div>'
        )
    if grep_chip:
        chip_rows.append(
            f'<div class="chip-row"><span class="chip-label">Grep pattern</span>{grep_chip}'
            f'<span class="chip-meta">→ скопіюй і пошукай у frontend/src/</span></div>'
        )
    chips_html = "".join(chip_rows)

    # Section 2: schemas (compact)
    schemas_html = (
        '<div class="kv">'
        f'<div class="k">Request</div><div class="mono">{esc(e["request_schema"] or "—")}</div>'
        f'<div class="k">Response</div><div class="mono">{esc(e["response_schema"] or "—")}</div>'
        f'<div class="k">Tag</div><div><span class="tag">{esc(e["tag"])}</span></div>'
        + (
            f'<div class="k">Summary</div><div>{esc(e["summary"])}</div>' if e["summary"] else ""
        )
        + (
            f'<div class="k">Partners</div><div>{partners}</div>' if partners else ""
        )
        + "</div>"
    )

    return (
        f'<tr class="detail" data-op="{esc(e["op_id"])}" hidden>'
        '<td colspan="8">'
        '<div class="detail-grid">'
        f'<div class="detail-sec detail-sec-chips"><h4>Identity / copy markers</h4>{chips_html}</div>'
        f'<div class="detail-sec detail-sec-schemas"><h4>Schemas</h4>{schemas_html}</div>'
        f'<div class="detail-sec detail-sec-usage"><h4>Used in '
        f'<span class="badge-count">{e["usage_count"]}</span></h4>{files_html}</div>'
        f'<div class="detail-sec detail-sec-routes"><h4>Reached from routes '
        f'<span class="badge-count">{len(e["routes"])}</span></h4>{routes}</div>'
        "</div></td></tr>"
    )


def render_flow(endpoints: list[dict]) -> str:
    route_map: dict[str, dict[str, int]] = {}
    for e in endpoints:
        for r in e["routes"]:
            route_map.setdefault(r, {}).setdefault(e["group"], 0)
            route_map[r][e["group"]] += 1
    if not route_map:
        return '<div class="flow"><em style="color:var(--fg-dim);">No frontend routes detected (frontend/src missing?)</em></div>'

    routes = sorted(route_map.keys())
    groups = sorted({e["group"] for e in endpoints})
    row_h = 28
    n_rows = max(len(routes), len(groups))
    h = n_rows * row_h + 30
    w = 920
    lcol, lrcol, rcol, rrcol = 20, 380, 540, 900
    parts: list[str] = [f'<svg viewBox="0 0 {w} {h}" width="{w}" height="{h}">']

    # edges
    for i, r in enumerate(routes):
        ry = 20 + i * row_h + (row_h - 6) / 2
        for g in groups:
            n = route_map[r].get(g, 0)
            if not n:
                continue
            gi = groups.index(g)
            gy = 20 + gi * row_h + (row_h - 6) / 2
            sw = min(4.0, max(0.5, n / 4))
            parts.append(
                f'<path class="edge" data-route="{esc(r)}" data-group="{esc(g)}" '
                f'd="M {lrcol} {ry} C {(lrcol + rcol) / 2} {ry}, '
                f'{(lrcol + rcol) / 2} {gy}, {rcol} {gy}" '
                f'stroke-width="{sw}"></path>'
            )

    # route boxes
    for i, r in enumerate(routes):
        y = 20 + i * row_h
        parts.append(
            f'<rect class="route-rect" data-route="{esc(r)}" '
            f'x="{lcol}" y="{y}" width="{lrcol - lcol - 10}" height="{row_h - 6}" rx="4"></rect>'
            f'<text class="route" x="{lcol + 8}" y="{y + (row_h - 6) / 2 + 4}">{esc(r)}</text>'
        )

    for i, g in enumerate(groups):
        y = 20 + i * row_h
        n = sum(1 for e in endpoints if e["group"] == g)
        parts.append(
            f'<rect class="ep-rect" data-group="{esc(g)}" '
            f'x="{rcol}" y="{y}" width="{rrcol - rcol - 10}" height="{row_h - 6}" rx="4"></rect>'
            f'<text x="{rcol + 8}" y="{y + (row_h - 6) / 2 + 4}">'
            f'{esc(g)} <tspan fill="#aeea00">[{n}]</tspan></text>'
        )
    parts.append("</svg>")
    return '<div class="flow" id="flow">' + "".join(parts) + "</div>"


def _lc_chip(o: dict) -> str:
    """Single operation chip — click-to-jump до endpoint у таблиці."""
    method = o["method"]
    suffix = o["suffix"] or "/"
    anchor = o.get("anchor", "")
    href = f'#{esc(anchor)}' if anchor else "#"
    return (
        f'<a class="lc-chip lc-m-{method}" href="{href}" title="{esc(o["op_id"])}">'
        f'<span class="lc-chip-m">{method}</span>'
        f'<span class="lc-chip-s">{esc(suffix)}</span>'
        f"</a>"
    )


def _lc_coverage_cell(label: str, present: bool, hint: str) -> str:
    cls = "has" if present else "miss"
    mark = "✓" if present else "—"
    return (
        f'<span class="lc-cov-cell {cls}" title="{esc(hint)}">'
        f'<span class="lc-cov-mark">{mark}</span>'
        f'<span class="lc-cov-label">{esc(label)}</span>'
        f"</span>"
    )


# Маппінг kind → іконка + accent
_KIND_META = {
    "consume": ("↘", "склад → цех", "consume"),
    "produce": ("↗", "цех/external → склад", "produce"),
    "log": ("•", "work-log", "log"),
    "lock": ("🔒", "validate + lock", "lock"),
}


def render_lifecycle(lifecycles: list[dict]) -> str:
    cards = []
    for doc in lifecycles:
        kind_icon, _kind_hint, kind_cls = _KIND_META.get(doc["kind"], ("•", "", "log"))

        # Coverage matrix — quick scan усієї моделі.
        coverage = "".join(
            _lc_coverage_cell(label, present, hint)
            for label, present, hint in [
                ("GET", doc["has_read"], "GET (list/detail)"),
                ("POST", doc["has_create"], "POST create (draft)"),
                ("PATCH", doc["has_update"], "PATCH update draft"),
                ("DEL", doc["has_delete"], "DELETE draft"),
                ("post", doc["has_post"], "Transition: DRAFT → POSTED"),
                ("unpost", doc["has_unpost"], "Transition: POSTED → DRAFT"),
            ]
        )

        # Стрілки переходів: показуємо verb-label + ops що його реалізують.
        def _trans_chips(ops: list[dict]) -> str:
            return "".join(_lc_chip(o) for o in ops) if ops else ""

        post_chips = _trans_chips(doc["transition_post"])
        unpost_chips = _trans_chips(doc["transition_unpost"])
        post_arrow_cls = "lc-arrow lc-arrow-post" + ("" if doc["has_post"] else " lc-arrow-missing")
        unpost_arrow_cls = "lc-arrow lc-arrow-unpost" + (
            "" if doc["has_unpost"] else " lc-arrow-missing"
        )

        # Per-state ops chips.
        draft_chips_html = "".join(_lc_chip(o) for o in doc["draft_ops"]) or (
            '<span class="lc-empty">— no DRAFT-only ops —</span>'
        )
        posted_chips_html = "".join(_lc_chip(o) for o in doc["posted_ops"]) or (
            '<span class="lc-empty">— no POSTED-only ops —</span>'
        )
        other_chips_html = (
            f'<div class="lc-other"><span class="lc-other-label">other</span>'
            + "".join(_lc_chip(o) for o in doc["other_ops"])
            + "</div>"
            if doc["other_ops"]
            else ""
        )

        # Footer status badges.
        badges: list[str] = []
        if doc["reversible"]:
            badges.append('<span class="lc-badge ok">↻ reversible</span>')
        if doc["asymmetric"]:
            badges.append('<span class="lc-badge warn">⚠ asymmetric (post w/o unpost)</span>')
        if not doc["has_post"] and not doc["has_unpost"]:
            badges.append('<span class="lc-badge muted">read-only / non-stateful</span>')
        if doc["has_post"] and not doc["has_delete"]:
            badges.append('<span class="lc-badge muted">no DELETE for draft</span>')
        badges_html = (
            f'<div class="lc-badges">{"".join(badges)}</div>' if badges else ""
        )

        cards.append(
            f'<div class="lc-card lc-kind-{kind_cls}">'
            # Header
            f'<div class="lc-head">'
            f'<div class="lc-title">'
            f'<span class="lc-kind-ic" aria-hidden="true">{kind_icon}</span>'
            f'<span class="lc-name">{esc(doc["name"])}</span>'
            f'<span class="lc-count">{len(doc["ops"])} ops</span>'
            f"</div>"
            f'<div class="lc-base"><code>{esc(doc["base"])}</code></div>'
            f'<div class="lc-effect">{esc(doc["side_effect"])}</div>'
            f"</div>"
            # Coverage matrix
            f'<div class="lc-coverage">{coverage}</div>'
            # State machine diagram
            f'<div class="lc-diagram">'
            f'  <div class="lc-state lc-state-draft" data-active="{str(doc["has_create"] or doc["has_update"]).lower()}">'
            f'    <div class="lc-state-name">DRAFT</div>'
            f'    <div class="lc-state-hint">editable · POST · PATCH · DELETE</div>'
            f'    <div class="lc-state-count">{len(doc["draft_ops"])} ops</div>'
            f"  </div>"
            f'  <div class="lc-arrows">'
            f'    <div class="{post_arrow_cls}">'
            f'      <span class="lc-arrow-label">post →</span>'
            f'      <div class="lc-arrow-chips">{post_chips or "<em>missing</em>"}</div>'
            f"    </div>"
            f'    <div class="{unpost_arrow_cls}">'
            f'      <span class="lc-arrow-label">← unpost</span>'
            f'      <div class="lc-arrow-chips">{unpost_chips or "<em>missing</em>"}</div>'
            f"    </div>"
            f"  </div>"
            f'  <div class="lc-state lc-state-posted" data-active="{str(doc["has_post"]).lower()}">'
            f'    <div class="lc-state-name">POSTED</div>'
            f'    <div class="lc-state-hint">locked · GET only · ← unpost</div>'
            f'    <div class="lc-state-count">{len(doc["posted_ops"])} ops</div>'
            f"  </div>"
            f"</div>"
            # Per-state ops
            f'<div class="lc-ops-grid">'
            f'  <div class="lc-ops">'
            f'    <h4 class="lc-ops-h draft">DRAFT state · ops</h4>'
            f'    <div class="lc-chips">{draft_chips_html}</div>'
            f"  </div>"
            f'  <div class="lc-ops">'
            f'    <h4 class="lc-ops-h posted">POSTED state · ops</h4>'
            f'    <div class="lc-chips">{posted_chips_html}</div>'
            f"  </div>"
            f"</div>"
            f"{other_chips_html}"
            # Status badges
            f"{badges_html}"
            "</div>"
        )
    legend = (
        '<div class="lc-legend">'
        '<strong>Легенда:</strong> '
        '<span class="lc-leg lc-leg-consume">↘ consume</span>'
        '<span class="lc-leg lc-leg-produce">↗ produce</span>'
        '<span class="lc-leg lc-leg-log">• log</span>'
        '<span class="lc-leg lc-leg-lock">🔒 lock</span>'
        '<span class="lc-leg-sep">·</span>'
        '<span class="lc-leg-mini lc-m-GET">GET</span>'
        '<span class="lc-leg-mini lc-m-POST">POST</span>'
        '<span class="lc-leg-mini lc-m-PATCH">PATCH</span>'
        '<span class="lc-leg-mini lc-m-DELETE">DELETE</span>'
        '<span class="lc-leg-sep">·</span>'
        '<span class="lc-leg-note">клік на chip → перехід до endpoint у таблиці</span>'
        "</div>"
    )
    return legend + '<div class="lc-grid">' + "".join(cards) + "</div>"


def render_consolidations(consolidations: list[dict]) -> str:
    cards = []
    for c in consolidations:
        pair = '<span class="arr">vs</span>'.join(
            f'<span class="ep">{o["method"]} {esc(o["path"])}</span>'
            for o in c["endpoints"]
        )
        cards.append(
            f'<div class="cons-card risk-{c["risk"]}">'
            f'<h3>{esc(c["title"])} <span class="tag">{esc(c["kind"])}</span></h3>'
            f'<div class="reason">{esc(c["reason"])}</div>'
            f'<div class="pair">{pair}</div>'
            "</div>"
        )
    return '<div class="cons-grid">' + "".join(cards) + "</div>"


def render_orphans(endpoints: list[dict]) -> str:
    rows = []
    for e in endpoints:
        if e["status"] != "orphan":
            continue
        rows.append(
            "<tr>"
            f'<td class="method method-{e["method"]}">{e["method"]}</td>'
            f'<td class="mono">{esc(e["path"])}</td>'
            f'<td class="mono">{esc(e["hook"])}</td>'
            f'<td class="mono backend">{esc(e["file"])}:{e["line"]}</td>'
            "</tr>"
        )
    if not rows:
        return '<div style="color:var(--fg-dim);padding:12px;">No orphans 🎉</div>'
    return (
        '<div class="tbl-wrap"><table class="endpoints"><thead><tr>'
        "<th>Method</th><th>Path</th><th>Hook</th><th>Backend file:line</th>"
        "</tr></thead><tbody>" + "".join(rows) + "</tbody></table></div>"
    )


def render_facet_groups(endpoints: list[dict]) -> str:
    groups: dict[str, int] = defaultdict(int)
    for e in endpoints:
        groups[e["group"]] += 1
    parts = []
    for g, n in sorted(groups.items()):
        parts.append(
            f'<label><input type="checkbox" data-facet="group" data-value="{esc(g)}" checked>'
            f'<span>{esc(g)}</span><span class="count">{n}</span></label>'
        )
    return "".join(parts)


def render_facet_methods(endpoints: list[dict]) -> str:
    counts: dict[str, int] = defaultdict(int)
    for e in endpoints:
        counts[e["method"]] += 1
    parts = []
    for m in ("GET", "POST", "PUT", "PATCH", "DELETE"):
        parts.append(
            f'<label><input type="checkbox" data-facet="method" data-value="{m}" checked>'
            f'<code class="method-{m}">{m}</code><span class="count">{counts.get(m, 0)}</span></label>'
        )
    return "".join(parts)


def render_facet_status(endpoints: list[dict]) -> str:
    counts: dict[str, int] = defaultdict(int)
    for e in endpoints:
        counts[e["status"]] += 1
    rows = [
        ("active", "Used", "active"),
        ("dup", "Duplicate", "dup"),
        ("orphan", "Orphan", "orphan"),
        ("system", "System", "system"),
    ]
    parts = []
    for key, label, cls in rows:
        parts.append(
            f'<label><input type="checkbox" data-facet="status" data-value="{key}" checked>'
            f'<span class="dot {cls}"></span>{label}<span class="count">{counts.get(key, 0)}</span></label>'
        )
    return "".join(parts)


HTML_TEMPLATE = """<!doctype html>
<html lang="uk">
<head>
<meta charset="utf-8">
<title>MES API map · {total} endpoints</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>
:root {{
  --bg: #0d0f12;
  --bg-elev: #14171c;
  --bg-elev2: #1b2027;
  --fg: #e6edf3;
  --fg-dim: #9ba6b3;
  --fg-faint: #5e6873;
  --accent: #aeea00;
  --accent-dim: #6f9300;
  --line: #232930;
  --line-strong: #2f3640;
  --green: #4fb87a;
  --yellow: #d8b75e;
  --red: #e07070;
  --blue: #6aa7e0;
  --orange: #e09c5b;
  --purple: #b08be0;
}}
* {{ box-sizing: border-box; }}
html, body {{ margin: 0; padding: 0; background: var(--bg); color: var(--fg);
  font-family: Inter, system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
  font-size: 14px; line-height: 1.45; }}
code, .mono {{ font-family: "JetBrains Mono", ui-monospace, Menlo, Consolas, monospace;
  font-size: 12.5px; }}
a {{ color: var(--accent); text-decoration: none; }}
.app {{ display: grid; grid-template-columns: 280px 1fr; min-height: 100vh; }}
aside {{
  background: var(--bg-elev); border-right: 1px solid var(--line);
  padding: 20px 18px;
  position: sticky; top: 0; align-self: start;
  max-height: 100vh; overflow-y: auto;
}}
aside .brand {{
  display: flex; align-items: center; gap: 8px;
  font-size: 16px; font-weight: 600; margin-bottom: 4px;
}}
aside .brand .dot {{
  width: 10px; height: 10px; border-radius: 50%; background: var(--accent);
  box-shadow: 0 0 6px var(--accent);
}}
.summary-grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 6px;
  margin: 14px 0 18px; }}
.summary-grid .cell {{ background: var(--bg-elev2); padding: 8px 10px; border-radius: 6px; }}
.summary-grid .cell .v {{
  font-family: "JetBrains Mono", monospace; font-size: 18px;
  font-weight: 600; color: var(--accent);
}}
.summary-grid .cell .l {{ font-size: 11px; color: var(--fg-dim); }}
.section-title {{
  font-size: 11px; font-weight: 600; letter-spacing: 1px;
  text-transform: uppercase; color: var(--fg-dim); margin: 16px 0 8px;
}}
.filter-input {{
  width: 100%; background: var(--bg-elev2);
  border: 1px solid var(--line-strong); color: var(--fg);
  padding: 8px 10px; border-radius: 6px; font-size: 13px; font-family: inherit;
}}
.filter-input:focus {{ outline: none; border-color: var(--accent); }}
.facet label {{
  display: flex; align-items: center; gap: 6px; cursor: pointer;
  padding: 4px 6px; border-radius: 4px; font-size: 12.5px; color: var(--fg-dim);
}}
.facet label:hover {{ background: var(--bg-elev2); color: var(--fg); }}
.facet label .count {{
  margin-left: auto; font-family: monospace; font-size: 11px; color: var(--fg-faint);
}}
main {{ padding: 24px 36px 80px; max-width: 1500px; }}
.page-h {{ display: flex; align-items: baseline; gap: 16px; flex-wrap: wrap; margin-bottom: 24px; }}
.page-h h1 {{ font-size: 24px; margin: 0; font-weight: 600; }}
.page-h .meta {{ color: var(--fg-dim); font-size: 13px; }}
.page-h .legend {{ margin-left: auto; display: flex; gap: 12px; font-size: 12px; color: var(--fg-dim); }}
.dot {{ display: inline-block; width: 8px; height: 8px; border-radius: 50%; }}
.dot.active {{ background: var(--green); }}
.dot.dup {{ background: var(--yellow); }}
.dot.orphan {{ background: var(--red); }}
.dot.system {{ background: var(--blue); }}

section {{ margin-bottom: 36px; }}
section h2 {{ font-size: 16px; font-weight: 600; margin: 0 0 6px;
  display: flex; align-items: center; gap: 10px; }}
section h2 .badge {{
  background: var(--bg-elev2); color: var(--fg-dim);
  font-size: 11px; padding: 2px 8px; border-radius: 10px;
  font-family: monospace; font-weight: 500;
}}
section .help {{ color: var(--fg-dim); font-size: 13px; margin: 0 0 14px; }}

.treemap {{
  display: flex; flex-wrap: wrap; gap: 6px;
  background: var(--bg-elev); padding: 12px; border-radius: 8px;
  border: 1px solid var(--line);
}}
.tm-tile {{
  background: var(--bg-elev2); border-radius: 6px; padding: 12px 14px;
  cursor: pointer; transition: background 0.12s, border-color 0.12s, transform 0.08s;
  display: flex; flex-direction: column; justify-content: space-between;
  min-height: 76px; border: 1px solid transparent;
  position: relative;
}}
.tm-tile:hover {{ background: #232a33; border-color: var(--accent); transform: translateY(-1px); }}
.tm-tile.solo {{ background: #1a2510; border-color: var(--accent); box-shadow: 0 0 0 1px var(--accent); }}
.tm-tile .g {{ font-size: 12.5px; font-weight: 600; color: var(--fg); }}
.tm-tile .n {{
  font-family: "JetBrains Mono", monospace; font-size: 26px;
  font-weight: 600; color: var(--accent); line-height: 1;
}}
.tm-tile .sub {{ color: var(--fg-dim); font-size: 11px; margin-top: 4px; }}
.tm-tile .sub .o {{ color: var(--red); }}
.tm-tile .sub .d {{ color: var(--yellow); }}

.tbl-wrap {{ background: var(--bg-elev); border: 1px solid var(--line);
  border-radius: 8px; overflow: hidden; }}
table.endpoints {{ width: 100%; border-collapse: collapse; }}
table.endpoints th, table.endpoints td {{
  padding: 6px 10px; text-align: left; vertical-align: top;
  border-bottom: 1px solid var(--line); font-size: 12.5px;
}}
table.endpoints thead th {{
  background: var(--bg-elev2); color: var(--fg-dim);
  font-size: 11px; font-weight: 600; letter-spacing: 0.6px;
  text-transform: uppercase; position: sticky; top: 0; z-index: 2;
}}
table.endpoints tr.group-row td {{
  background: var(--bg-elev2); padding: 8px 12px;
  font-weight: 600; color: var(--fg);
}}
table.endpoints tr.group-row td .count {{
  color: var(--fg-dim); font-weight: 400; font-size: 12px; margin-left: 6px;
}}
table.endpoints tr.ep {{ cursor: pointer; }}
table.endpoints tr.ep:hover {{ background: var(--bg-elev2); }}
table.endpoints tr.ep.expanded {{ background: #19200f; }}
table.endpoints tr.ep td.method {{
  font-family: monospace; font-size: 11.5px; font-weight: 600; width: 56px;
}}
.method-GET {{ color: var(--green); }}
.method-POST {{ color: var(--accent); }}
.method-PUT {{ color: var(--blue); }}
.method-PATCH {{ color: var(--orange); }}
.method-DELETE {{ color: var(--red); }}
table.endpoints tr.ep td.path {{
  font-size: 12.5px; white-space: nowrap; max-width: 540px;
  overflow: hidden; text-overflow: ellipsis;
}}
table.endpoints tr.ep td.usage {{
  font-family: monospace; font-size: 12px; text-align: right; width: 60px;
}}
table.endpoints tr.ep td.usage.zero {{ color: var(--red); font-weight: 600; }}
table.endpoints tr.ep td.usage.many {{ color: var(--accent); }}
table.endpoints td.backend {{ color: var(--fg-faint); font-size: 11px; }}
table.endpoints tr.detail td {{
  background: #11141a; padding: 14px 24px 18px;
  border-bottom: 1px solid var(--line-strong);
}}
table.endpoints tr.detail .kv {{ display: grid;
  grid-template-columns: 140px 1fr; gap: 4px 16px; font-size: 12.5px;
}}
table.endpoints tr.detail .kv .k {{ color: var(--fg-dim); }}
table.endpoints tr.detail .files {{ margin-top: 8px; }}
table.endpoints tr.detail .files .label {{
  font-size: 11.5px; margin: 8px 0 4px; color: var(--fg-dim);
}}
table.endpoints tr.detail .files .file {{
  display: inline-block; background: var(--bg-elev2);
  padding: 2px 6px; margin: 2px 4px 2px 0; border-radius: 4px;
  font-family: monospace; font-size: 11.5px; color: var(--fg-dim);
}}
table.endpoints tr.detail .files .file.orphan {{ color: var(--red); }}
table.endpoints tr.detail .partner {{
  display: inline-block; background: #2e2200; color: var(--yellow);
  padding: 1px 6px; border-radius: 4px; font-family: monospace;
  font-size: 11.5px; margin-right: 4px;
}}
.status-pill {{
  display: inline-block; padding: 1px 8px; border-radius: 999px;
  font-size: 10.5px; font-weight: 600; letter-spacing: 0.4px; text-transform: uppercase;
}}
.status-pill.active {{ background: rgba(79,184,122,0.16); color: var(--green); }}
.status-pill.dup {{ background: rgba(216,183,94,0.16); color: var(--yellow); }}
.status-pill.orphan {{ background: rgba(224,112,112,0.16); color: var(--red); }}
.status-pill.system {{ background: rgba(106,167,224,0.16); color: var(--blue); }}

.flow {{ background: var(--bg-elev); border: 1px solid var(--line);
  border-radius: 8px; padding: 16px; overflow-x: auto; }}
.flow svg {{ display: block; }}
.flow text {{ font-family: "JetBrains Mono", monospace; font-size: 11.5px;
  fill: var(--fg-dim); }}
.flow text.route {{ fill: var(--fg); font-weight: 600; }}
.flow .edge {{ stroke: var(--line-strong); fill: none; }}
.flow .edge.hi {{ stroke: var(--accent); }}
.flow .ep-rect {{ fill: var(--bg-elev2); stroke: var(--line-strong); }}
.flow .route-rect {{ fill: var(--bg-elev2); stroke: var(--accent-dim); }}
.flow .ep-rect.hi, .flow .route-rect.hi {{ stroke: var(--accent); stroke-width: 2; }}

/* ============ Document lifecycle map (D) ============ */
.lc-legend {{
  display: flex; flex-wrap: wrap; align-items: center; gap: 10px;
  background: var(--bg-elev); border: 1px solid var(--line);
  border-radius: 6px; padding: 8px 12px;
  margin-bottom: 16px; font-size: 11.5px; color: var(--fg-dim);
}}
.lc-legend strong {{ color: var(--fg); font-weight: 600; }}
.lc-legend .lc-leg {{ display: inline-flex; align-items: center; gap: 4px;
  padding: 2px 8px; border-radius: 10px; background: var(--bg-elev2);
  border: 1px solid var(--line-strong);
}}
.lc-legend .lc-leg-consume {{ color: var(--blue); border-color: rgba(106,167,224,0.4); }}
.lc-legend .lc-leg-produce {{ color: var(--green); border-color: rgba(79,184,122,0.4); }}
.lc-legend .lc-leg-log     {{ color: var(--fg-dim); }}
.lc-legend .lc-leg-lock    {{ color: var(--yellow); border-color: rgba(216,183,94,0.4); }}
.lc-legend .lc-leg-sep {{ color: var(--fg-faint); margin: 0 2px; }}
.lc-legend .lc-leg-mini {{ font-family: "JetBrains Mono", monospace;
  font-weight: 700; font-size: 10.5px; padding: 1px 6px; border-radius: 3px;
  background: var(--bg-elev2); border: 1px solid var(--line-strong); }}
.lc-legend .lc-leg-note {{ font-style: italic; }}

.lc-grid {{ display: grid;
  grid-template-columns: repeat(auto-fit, minmax(520px, 1fr));
  gap: 16px;
}}

.lc-card {{
  background: var(--bg-elev); border: 1px solid var(--line);
  border-left: 4px solid var(--line-strong);
  border-radius: 8px; padding: 16px;
  display: flex; flex-direction: column; gap: 14px;
}}
.lc-card.lc-kind-consume {{ border-left-color: var(--blue); }}
.lc-card.lc-kind-produce {{ border-left-color: var(--green); }}
.lc-card.lc-kind-log     {{ border-left-color: var(--fg-faint); }}
.lc-card.lc-kind-lock    {{ border-left-color: var(--yellow); }}

/* Header */
.lc-head {{ display: flex; flex-direction: column; gap: 3px; }}
.lc-title {{ display: flex; align-items: baseline; gap: 8px; }}
.lc-kind-ic {{ font-size: 16px; line-height: 1; }}
.lc-card.lc-kind-consume .lc-kind-ic {{ color: var(--blue); }}
.lc-card.lc-kind-produce .lc-kind-ic {{ color: var(--green); }}
.lc-card.lc-kind-log     .lc-kind-ic {{ color: var(--fg-faint); }}
.lc-card.lc-kind-lock    .lc-kind-ic {{ color: var(--yellow); }}
.lc-name {{ font-size: 15px; font-weight: 600; color: var(--fg); }}
.lc-count {{ font-size: 11px; color: var(--fg-faint); margin-left: auto;
  font-family: "JetBrains Mono", monospace; }}
.lc-base {{ font-size: 11.5px; color: var(--fg-dim); }}
.lc-base code {{ background: var(--bg-elev2); padding: 1px 6px; border-radius: 3px;
  font-size: 11px; }}
.lc-effect {{ font-size: 12px; color: var(--fg-dim); font-style: italic;
  padding: 6px 10px; background: var(--bg-elev2); border-radius: 4px;
  border-left: 2px solid var(--line-strong); margin-top: 4px; }}
.lc-card.lc-kind-consume .lc-effect {{ border-left-color: var(--blue); }}
.lc-card.lc-kind-produce .lc-effect {{ border-left-color: var(--green); }}
.lc-card.lc-kind-lock    .lc-effect {{ border-left-color: var(--yellow); }}

/* Coverage matrix */
.lc-coverage {{ display: flex; flex-wrap: wrap; gap: 6px; }}
.lc-cov-cell {{
  display: inline-flex; align-items: center; gap: 5px;
  padding: 3px 8px; border-radius: 4px; font-size: 11px;
  border: 1px solid var(--line-strong); background: var(--bg-elev2);
  font-family: "JetBrains Mono", monospace;
}}
.lc-cov-cell.has  {{ color: var(--accent); border-color: var(--accent-dim);
  background: rgba(174,234,0,0.08); }}
.lc-cov-cell.miss {{ color: var(--fg-faint); }}
.lc-cov-mark {{ font-weight: 700; }}
.lc-cov-cell.has  .lc-cov-mark {{ color: var(--accent); }}
.lc-cov-cell.miss .lc-cov-mark {{ color: var(--fg-faint); }}
.lc-cov-label {{ font-weight: 600; }}

/* State machine diagram */
.lc-diagram {{
  display: grid;
  grid-template-columns: 1fr auto 1fr;
  align-items: stretch;
  gap: 10px;
  background: rgba(255,255,255,0.015);
  border: 1px dashed var(--line-strong);
  border-radius: 6px;
  padding: 12px;
}}
.lc-state {{
  display: flex; flex-direction: column; justify-content: center;
  text-align: center; gap: 4px;
  padding: 12px 14px; border-radius: 8px;
  border: 1.5px solid var(--line-strong);
  background: var(--bg-elev2);
  transition: border-color 0.12s, background 0.12s;
}}
.lc-state-name {{ font-size: 13px; font-weight: 700; letter-spacing: 0.4px; }}
.lc-state-hint {{ font-size: 10.5px; color: var(--fg-dim); }}
.lc-state-count {{ font-size: 10.5px; color: var(--fg-faint);
  font-family: "JetBrains Mono", monospace; }}
.lc-state-draft[data-active="true"] {{
  border-color: var(--yellow); background: rgba(216,183,94,0.10);
}}
.lc-state-draft[data-active="true"] .lc-state-name {{ color: var(--yellow); }}
.lc-state-posted[data-active="true"] {{
  border-color: var(--green); background: rgba(79,184,122,0.10);
}}
.lc-state-posted[data-active="true"] .lc-state-name {{ color: var(--green); }}

.lc-arrows {{
  display: flex; flex-direction: column; justify-content: center; gap: 10px;
  min-width: 140px;
}}
.lc-arrow {{
  display: flex; flex-direction: column; align-items: center; gap: 4px;
  position: relative; padding: 4px 8px;
  border-radius: 6px; background: var(--bg-elev);
  border: 1px solid var(--line);
}}
.lc-arrow-label {{
  font-size: 11px; font-weight: 700; color: var(--accent);
  font-family: "JetBrains Mono", monospace;
}}
.lc-arrow-unpost .lc-arrow-label {{ color: var(--blue); }}
.lc-arrow-chips {{ display: flex; flex-wrap: wrap; gap: 4px; justify-content: center; }}
.lc-arrow-chips em {{ color: var(--fg-faint); font-size: 10.5px; }}
.lc-arrow.lc-arrow-missing {{
  border-style: dashed; border-color: var(--line);
}}
.lc-arrow.lc-arrow-missing .lc-arrow-label {{ color: var(--fg-faint); }}

/* Per-state ops chips */
.lc-ops-grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }}
.lc-ops {{ display: flex; flex-direction: column; gap: 6px; }}
.lc-ops-h {{ margin: 0; font-size: 11px; font-weight: 700;
  letter-spacing: 0.5px; text-transform: uppercase; color: var(--fg-dim); }}
.lc-ops-h.draft  {{ color: var(--yellow); }}
.lc-ops-h.posted {{ color: var(--green); }}
.lc-chips {{ display: flex; flex-wrap: wrap; gap: 5px; }}
.lc-empty {{ color: var(--fg-faint); font-size: 11px; font-style: italic; }}

.lc-other {{ display: flex; flex-wrap: wrap; gap: 5px; align-items: center;
  padding-top: 8px; border-top: 1px dashed var(--line); margin-top: -4px; }}
.lc-other-label {{ font-size: 10.5px; text-transform: uppercase; color: var(--fg-faint);
  letter-spacing: 0.5px; font-weight: 700; }}

/* Operation chip — colored by method */
.lc-chip {{
  display: inline-flex; align-items: center; gap: 6px;
  padding: 2px 8px 2px 6px; border-radius: 4px;
  background: var(--bg-elev2); border: 1px solid var(--line-strong);
  font-family: "JetBrains Mono", monospace; font-size: 11px;
  text-decoration: none; color: var(--fg);
  transition: border-color 0.12s, background 0.12s, transform 0.12s;
}}
.lc-chip:hover {{ border-color: var(--accent); transform: translateY(-1px); }}
.lc-chip-m {{ font-weight: 700; font-size: 10px; padding: 1px 5px; border-radius: 3px;
  background: var(--bg-elev); }}
.lc-chip-s {{ color: var(--fg-dim); }}
.lc-chip.lc-m-GET    .lc-chip-m {{ color: var(--blue); }}
.lc-chip.lc-m-POST   .lc-chip-m {{ color: var(--green); }}
.lc-chip.lc-m-PATCH  .lc-chip-m {{ color: var(--yellow); }}
.lc-chip.lc-m-PUT    .lc-chip-m {{ color: var(--yellow); }}
.lc-chip.lc-m-DELETE .lc-chip-m {{ color: var(--red); }}
.lc-leg-mini.lc-m-GET    {{ color: var(--blue); }}
.lc-leg-mini.lc-m-POST   {{ color: var(--green); }}
.lc-leg-mini.lc-m-PATCH  {{ color: var(--yellow); }}
.lc-leg-mini.lc-m-DELETE {{ color: var(--red); }}

/* Status badges */
.lc-badges {{ display: flex; flex-wrap: wrap; gap: 6px;
  padding-top: 8px; border-top: 1px solid var(--line); }}
.lc-badge {{ display: inline-flex; align-items: center; padding: 2px 8px;
  border-radius: 10px; font-size: 11px; font-weight: 600;
  border: 1px solid var(--line-strong); background: var(--bg-elev2); }}
.lc-badge.ok    {{ color: var(--green);  border-color: rgba(79,184,122,0.45); }}
.lc-badge.warn  {{ color: var(--yellow); border-color: rgba(216,183,94,0.45); }}
.lc-badge.muted {{ color: var(--fg-faint); }}

/* narrow viewport: stack diagram vertical */
@media (max-width: 720px) {{
  .lc-diagram {{ grid-template-columns: 1fr; }}
  .lc-arrows {{ flex-direction: row; flex-wrap: wrap; justify-content: center;
    min-width: 0; }}
  .lc-ops-grid {{ grid-template-columns: 1fr; }}
}}

.cons-grid {{ display: grid; grid-template-columns: 1fr; gap: 12px; }}
.cons-card {{ background: var(--bg-elev); border: 1px solid var(--line);
  border-radius: 8px; padding: 14px 16px; }}
.cons-card h3 {{ margin: 0 0 4px; font-size: 14px; font-weight: 600;
  display: flex; align-items: center; gap: 8px; }}
.cons-card .reason {{ color: var(--fg-dim); font-size: 12.5px; margin-bottom: 8px; }}
.cons-card .pair {{ display: flex; gap: 8px; flex-wrap: wrap; align-items: center;
  font-family: monospace; font-size: 12px; }}
.cons-card .pair .arr {{ color: var(--fg-faint); }}
.cons-card .pair .ep {{ background: var(--bg-elev2); padding: 2px 8px;
  border-radius: 4px; color: var(--fg); }}
.cons-card.risk-low {{ border-left: 3px solid var(--green); }}
.cons-card.risk-med {{ border-left: 3px solid var(--yellow); }}
.cons-card.risk-high {{ border-left: 3px solid var(--red); }}

.tag {{ display: inline-block; padding: 1px 6px; font-size: 10.5px;
  border-radius: 3px; background: var(--bg-elev2); color: var(--fg-dim);
  margin-right: 4px; font-family: monospace; }}

footer {{
  margin-top: 60px; padding: 16px 0; border-top: 1px solid var(--line);
  color: var(--fg-faint); font-size: 11.5px;
}}

/* Filter-driven hiding */
tr.ep.f-hidden, tr.detail.f-hidden, tr.group-row.f-hidden {{ display: none; }}

/* ============ Phase A — copy-chips ============ */
.copy-chip {{
  background: var(--bg-elev2); border: 1px solid var(--line-strong);
  color: var(--fg); padding: 3px 8px 3px 10px; border-radius: 6px;
  font-family: "JetBrains Mono", monospace; font-size: 11.5px;
  display: inline-flex; align-items: center; gap: 6px;
  cursor: pointer; transition: border-color 0.12s, background 0.12s, color 0.12s;
}}
.copy-chip:hover {{ border-color: var(--accent); background: #1a2510; }}
.copy-chip.copied {{ border-color: var(--green); background: rgba(79,184,122,0.18); color: var(--green); }}
.copy-chip.copied .copy-icon::before {{ content: "✓"; }}
.copy-chip .copy-icon {{ font-size: 11px; color: var(--fg-faint); }}
.copy-chip:hover .copy-icon {{ color: var(--accent); }}
.copy-chip.primary {{ border-color: var(--line-strong); background: var(--bg-elev); }}
.copy-chip.grep {{ background: #1a1a25; border-color: #2f2f4a; }}
.copy-chip.grep:hover {{ border-color: var(--purple); background: rgba(176,139,224,0.08); }}
.chip-row {{
  display: flex; align-items: center; gap: 10px;
  padding: 4px 0; flex-wrap: wrap;
}}
.chip-label {{
  font-size: 10.5px; text-transform: uppercase; letter-spacing: 0.6px;
  color: var(--fg-dim); width: 100px; flex-shrink: 0;
}}
.chip-meta {{ color: var(--fg-faint); font-size: 11.5px; }}

/* ============ Phase B — features + per-group stats + detail-grid ============ */
.feature-pill {{
  display: inline-block; background: rgba(106,167,224,0.16); color: var(--blue);
  padding: 1px 7px; border-radius: 8px; font-size: 10.5px; font-weight: 600;
  margin-right: 3px; letter-spacing: 0.3px;
}}
.feature-pill.empty {{ background: transparent; color: var(--fg-faint); font-weight: 400; }}
.feature-pill.overflow {{ background: var(--bg-elev2); color: var(--fg-dim); }}
table.endpoints tr.ep td.features {{ width: 160px; }}
table.endpoints tr.ep td.summary {{
  color: var(--fg-dim); font-size: 12px; max-width: 280px;
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}}
table.endpoints tr.ep td.hook {{ max-width: 220px; overflow: hidden; text-overflow: ellipsis; }}
table.endpoints tr.group-row .g-name {{ color: var(--fg); font-weight: 600; }}
table.endpoints tr.group-row .g-sep {{ color: var(--fg-faint); margin: 0 6px; }}
table.endpoints tr.group-row .g-sub {{ color: var(--fg-dim); font-weight: 500; }}
table.endpoints tr.group-row .g-stats {{
  margin-left: auto; float: right; font-family: monospace; font-size: 11px;
  color: var(--fg-dim);
}}
table.endpoints tr.group-row .g-stats .g-used {{ color: var(--green); }}
table.endpoints tr.group-row .g-stats .g-orphan {{ color: var(--red); }}
table.endpoints tr.group-row .g-stats .g-dup {{ color: var(--yellow); }}

.detail-grid {{
  display: grid; grid-template-columns: 1fr 1fr; gap: 18px 28px;
}}
.detail-sec {{}}
.detail-sec.detail-sec-chips, .detail-sec.detail-sec-usage {{ grid-column: 1 / 2; }}
.detail-sec.detail-sec-schemas, .detail-sec.detail-sec-routes {{ grid-column: 2 / 3; }}
.detail-sec h4 {{
  font-size: 11px; font-weight: 600; letter-spacing: 0.6px;
  text-transform: uppercase; color: var(--fg-dim); margin: 0 0 8px;
  display: flex; align-items: center; gap: 8px;
}}
.detail-sec .badge-count {{
  background: var(--bg-elev2); color: var(--fg-dim);
  padding: 1px 7px; border-radius: 8px; font-size: 10.5px; font-weight: 500;
  font-family: monospace;
}}
.feature-group {{ margin-bottom: 8px; }}
.feature-group .feature-pill {{ margin-bottom: 4px; }}
.feature-group .feature-files {{ display: block; margin-left: 2px; }}

/* Orphan emphasis */
table.endpoints tr.ep[data-status="orphan"] td.method {{ position: relative; }}
table.endpoints tr.ep[data-status="orphan"] td.method::before {{
  content: ""; position: absolute; left: 0; top: 0; bottom: 0; width: 3px;
  background: var(--red);
}}

/* ============ Phase C — sortable column headers ============ */
table.endpoints thead th.sortable {{
  cursor: pointer; user-select: none; position: relative;
}}
table.endpoints thead th.sortable:hover {{ color: var(--accent); }}
table.endpoints thead th.sortable::after {{
  content: " ⇅"; opacity: 0.4; font-size: 10px;
}}
table.endpoints thead th.sortable.sort-asc::after {{ content: " ▲"; opacity: 1; color: var(--accent); }}
table.endpoints thead th.sortable.sort-desc::after {{ content: " ▼"; opacity: 1; color: var(--accent); }}

/* Search hint */
.search-hint {{
  font-size: 10.5px; color: var(--fg-faint); margin-top: 4px; line-height: 1.4;
}}
.search-hint code {{
  background: var(--bg-elev2); padding: 1px 4px; border-radius: 3px;
  color: var(--fg-dim);
}}

/* Anchor flash on deep-link */
tr.ep:target {{ animation: flash 1.6s ease-out; }}
@keyframes flash {{
  0% {{ background: rgba(174,234,0,0.35); }}
  100% {{ background: transparent; }}
}}

/* Toast */
.toast {{
  position: fixed; bottom: 24px; left: 50%; transform: translateX(-50%);
  background: var(--bg-elev2); color: var(--fg);
  border: 1px solid var(--accent); border-radius: 6px;
  padding: 8px 14px; font-size: 13px; z-index: 100;
  box-shadow: 0 4px 18px rgba(0,0,0,0.4);
  opacity: 0; transition: opacity 0.18s;
  pointer-events: none;
}}
.toast.show {{ opacity: 1; }}

@media print {{
  aside {{ display: none; }}
  .app {{ grid-template-columns: 1fr; }}
  tr.detail {{ display: none !important; }}
  .dot, .status-pill {{ filter: grayscale(1); }}
}}
</style>
</head>
<body>
<div class="app">
<aside>
  <div class="brand"><span class="dot"></span><span>MES API map</span></div>
  <div style="color:var(--fg-faint);font-size:11.5px;margin-bottom:6px;">{generated_at}</div>

  <div class="summary-grid">
    <div class="cell"><div class="v">{total}</div><div class="l">endpoints</div></div>
    <div class="cell"><div class="v">{groups}</div><div class="l">groups</div></div>
    <div class="cell"><div class="v">{used}</div><div class="l">used</div></div>
    <div class="cell"><div class="v">{orphans}</div><div class="l">orphans</div></div>
    <div class="cell"><div class="v">{dup_pairs}</div><div class="l">dup pairs</div></div>
    <div class="cell"><div class="v">{routes_count}</div><div class="l">FE routes</div></div>
  </div>

  <input id="filter-search" class="filter-input" placeholder="Search path, hook, summary, feature..." autocomplete="off">
  <div class="search-hint">
    Підтримка: <code>method:GET</code> · <code>status:orphan</code> · <code>group:bom</code> · <code>feature:work-orders</code>
  </div>

  <div class="section-title">Status</div>
  <div class="facet" id="facet-status">{facet_status}</div>

  <div class="section-title">HTTP method</div>
  <div class="facet" id="facet-method">{facet_method}</div>

  <div class="section-title">Group</div>
  <div class="facet" id="facet-group">{facet_group}</div>

  <div class="section-title" style="margin-top:24px;">How to regenerate</div>
  <div style="font-size:11.5px;color:var(--fg-dim);line-height:1.55;">
    <code>./scripts/dev-up.sh -d</code><br>
    <code>python scripts/build_api_map.py</code>
  </div>
</aside>

<main>
<div class="page-h">
  <h1>MES API map</h1>
  <div class="meta">{total} endpoints · {groups} groups · {used} used · {orphans} orphans</div>
  <div class="legend">
    <span><span class="dot active"></span> used</span>
    <span><span class="dot dup"></span> duplicate</span>
    <span><span class="dot orphan"></span> orphan</span>
    <span><span class="dot system"></span> system</span>
  </div>
</div>

<section id="sec-treemap">
  <h2>Backend modules <span class="badge">A · treemap</span></h2>
  <p class="help">Кожна плитка — окремий домен. Велике число — кількість endpoint-ів. Клік "соло-режим": лишити тільки цю групу у таблиці; повторний клік — повернути все.</p>
  {treemap}
</section>

<section id="sec-table">
  <h2>Endpoint catalog <span class="badge" id="visible-count">B · table</span></h2>
  <p class="help">Клік на рядку — деталі (схеми, які файли фронту використовують, з яких роутів досяжний, дублікати-партнери).</p>
  <div class="tbl-wrap">
    <table class="endpoints">
      <thead>
        <tr>
          <th class="sortable" data-sort="method" style="width:56px;">Method</th>
          <th class="sortable" data-sort="path">Path</th>
          <th class="sortable" data-sort="summary" style="width:280px;">Summary</th>
          <th style="width:160px;">FE feature</th>
          <th class="sortable" data-sort="file" style="width:160px;">Backend</th>
          <th>Frontend hook</th>
          <th class="sortable" data-sort="usage" style="width:60px;text-align:right;">Used</th>
          <th class="sortable" data-sort="status" style="width:120px;">Status</th>
        </tr>
      </thead>
      <tbody id="endpoint-tbody">{table_rows}</tbody>
    </table>
  </div>
</section>

<section id="sec-flow">
  <h2>API ↔ Frontend route flow <span class="badge">C · graph</span></h2>
  <p class="help">Ліва колонка — фронт-маршрути (TanStack Router). Права — API-групи. Лінії — &laquo;який маршрут які групи смикає&raquo;. Hover route — підсвітка пов'язаних груп.</p>
  {flow}
</section>

<section id="sec-lifecycle">
  <h2>Document lifecycle map <span class="badge">D · state</span></h2>
  <p class="help">Дві коробки <strong>DRAFT</strong> / <strong>POSTED</strong> і дві стрілки переходу (<code>post →</code> / <code>← unpost</code>) для кожного типу документа. Coverage matrix показує що з 6 очікуваних operations реально є в API. Колір лівої смуги картки — side-effect kind: <span style="color:var(--blue);">↘ consume</span>, <span style="color:var(--green);">↗ produce</span>, <span style="color:var(--fg-faint);">• log</span>, <span style="color:var(--yellow);">🔒 lock</span>. Клік на chip → стрибок до endpoint у головній таблиці.</p>
  {lifecycle}
</section>

<section id="sec-cons">
  <h2>Consolidation candidates <span class="badge">E · merge ideas</span></h2>
  <p class="help">Автодетекція пар, де варто розглянути merge. Колір зліва — оцінений ризик: зелений (легке), жовтий (треба думати), червоний (зачіпає домен-модель).</p>
  {consolidations}
</section>

<section id="sec-orphans">
  <h2>Possibly dead endpoints <span class="badge">F · orphans</span></h2>
  <p class="help">Endpoint-и, для яких grep frontend/src не знайшов жодної згадки Orval-hook чи raw-fn. Можуть бути виставлені "на майбутнє" або реально мертві — варто перевірити вручну.</p>
  {orphans_section}
</section>

<footer>
  Generated by <code>scripts/build_api_map.py</code> · OpenAPI {openapi_version} ·
  source of truth: <code>{openapi_source}</code>
</footer>
</main>
</div>

<div class="toast" id="toast" role="status" aria-live="polite"></div>
<script>
(function() {{
  const state = {{
    searchTokens: [],
    searchFree: '',
    method: new Set(['GET','POST','PUT','PATCH','DELETE']),
    status: new Set(['active','dup','orphan','system']),
    group: new Set(Array.from(document.querySelectorAll('[data-facet="group"]')).map(el => el.dataset.value)),
    soloGroup: null,
    sortKey: null,
    sortDir: 'asc'
  }};

  function parseSearch(raw) {{
    const tokens = [];
    const free = [];
    (raw || '').toLowerCase().split(/\\s+/).forEach(part => {{
      if (!part) return;
      const m = part.match(/^(method|status|group|feature):(.+)$/);
      if (m) tokens.push({{ kind: m[1], value: m[2] }});
      else free.push(part);
    }});
    return {{ tokens: tokens, free: free.join(' ') }};
  }}

  function matchesSearch(tr) {{
    for (const t of state.searchTokens) {{
      if (t.kind === 'method' && tr.dataset.method.toLowerCase() !== t.value) return false;
      if (t.kind === 'status' && tr.dataset.status !== t.value) return false;
      if (t.kind === 'group' && tr.dataset.group.toLowerCase().indexOf(t.value) === -1) return false;
      if (t.kind === 'feature') {{
        const feats = (tr.dataset.features || '').split(' ');
        if (!feats.some(f => f.indexOf(t.value) !== -1)) return false;
      }}
    }}
    if (state.searchFree && tr.dataset.search.indexOf(state.searchFree) === -1) return false;
    return true;
  }}

  function applyFilters() {{
    const tbody = document.getElementById('endpoint-tbody');
    let visibleCount = 0;
    const groupVisibleCount = {{}};
    const eps = tbody.querySelectorAll('tr.ep');
    eps.forEach(tr => {{
      const ok = state.method.has(tr.dataset.method)
        && state.status.has(tr.dataset.status)
        && state.group.has(tr.dataset.group)
        && (!state.soloGroup || tr.dataset.group === state.soloGroup)
        && matchesSearch(tr);
      tr.classList.toggle('f-hidden', !ok);
      const detail = tr.nextElementSibling;
      if (detail && detail.classList.contains('detail')) {{
        detail.classList.toggle('f-hidden', !ok || !tr.classList.contains('expanded'));
      }}
      if (ok) {{
        visibleCount++;
        const g = tr.dataset.group;
        groupVisibleCount[g] = (groupVisibleCount[g] || 0) + 1;
      }}
    }});
    tbody.querySelectorAll('tr.group-row').forEach(tr => {{
      const g = tr.dataset.group;
      tr.classList.toggle('f-hidden', !groupVisibleCount[g]);
    }});
    const badge = document.getElementById('visible-count');
    if (badge) badge.textContent = 'B · table · ' + visibleCount + ' visible';
  }}

  document.querySelectorAll('[data-facet]').forEach(el => {{
    el.addEventListener('change', () => {{
      const f = el.dataset.facet;
      const v = el.dataset.value;
      const set = state[f];
      if (!set) return;
      if (el.checked) set.add(v); else set.delete(v);
      applyFilters();
    }});
  }});

  const search = document.getElementById('filter-search');
  search.addEventListener('input', () => {{
    const parsed = parseSearch(search.value);
    state.searchTokens = parsed.tokens;
    state.searchFree = parsed.free;
    applyFilters();
  }});

  document.querySelectorAll('.tm-tile').forEach(tile => {{
    tile.addEventListener('click', () => {{
      const g = tile.dataset.group;
      if (state.soloGroup === g) {{
        state.soloGroup = null;
        document.querySelectorAll('.tm-tile').forEach(t => t.classList.remove('solo'));
      }} else {{
        state.soloGroup = g;
        document.querySelectorAll('.tm-tile').forEach(t => t.classList.toggle('solo', t.dataset.group === g));
      }}
      applyFilters();
    }});
  }});

  // Phase A — copy-to-clipboard
  const toast = document.getElementById('toast');
  let toastTimer = null;
  function showToast(msg) {{
    toast.textContent = msg;
    toast.classList.add('show');
    if (toastTimer) clearTimeout(toastTimer);
    toastTimer = setTimeout(() => toast.classList.remove('show'), 1500);
  }}
  document.addEventListener('click', e => {{
    const chip = e.target.closest('.copy-chip');
    if (!chip) return;
    e.stopPropagation();
    const val = chip.dataset.copy || '';
    navigator.clipboard.writeText(val).then(() => {{
      chip.classList.add('copied');
      showToast('Скопійовано: ' + (val.length > 60 ? val.slice(0, 60) + '…' : val));
      setTimeout(() => chip.classList.remove('copied'), 1200);
    }}).catch(() => showToast('Clipboard error'));
  }});

  document.querySelectorAll('tr.ep').forEach(tr => {{
    tr.addEventListener('click', e => {{
      if (e.target.closest('.copy-chip')) return;
      const detail = tr.nextElementSibling;
      if (!detail || !detail.classList.contains('detail')) return;
      const expanded = tr.classList.toggle('expanded');
      detail.hidden = !expanded;
      detail.classList.toggle('f-hidden', !expanded);
    }});
  }});

  // Phase C — sortable columns
  function sortRows(key, dir) {{
    const tbody = document.getElementById('endpoint-tbody');
    const groups = [];
    let current = null;
    Array.from(tbody.children).forEach(tr => {{
      if (tr.classList.contains('group-row')) {{
        current = {{ header: tr, rows: [] }};
        groups.push(current);
      }} else if (tr.classList.contains('ep') && current) {{
        const detail = tr.nextElementSibling;
        current.rows.push({{ ep: tr, detail: detail && detail.classList.contains('detail') ? detail : null }});
      }}
    }});
    const sign = dir === 'desc' ? -1 : 1;
    const valueOf = (tr) => {{
      if (key === 'method') return tr.dataset.method;
      if (key === 'path') return tr.querySelector('td.path').textContent;
      if (key === 'summary') return tr.querySelector('td.summary').textContent;
      if (key === 'file') return tr.querySelector('td.backend').textContent;
      if (key === 'usage') return parseInt(tr.querySelector('td.usage').textContent, 10);
      if (key === 'status') return tr.dataset.status;
      return '';
    }};
    const frag = document.createDocumentFragment();
    groups.forEach(grp => {{
      grp.rows.sort((a, b) => {{
        const va = valueOf(a.ep), vb = valueOf(b.ep);
        if (typeof va === 'number') return sign * (va - vb);
        return sign * String(va).localeCompare(String(vb));
      }});
      frag.appendChild(grp.header);
      grp.rows.forEach(r => {{
        frag.appendChild(r.ep);
        if (r.detail) frag.appendChild(r.detail);
      }});
    }});
    tbody.replaceChildren(frag);
  }}
  document.querySelectorAll('th.sortable').forEach(th => {{
    th.addEventListener('click', () => {{
      const key = th.dataset.sort;
      if (state.sortKey === key) {{
        state.sortDir = state.sortDir === 'asc' ? 'desc' : 'asc';
      }} else {{
        state.sortKey = key;
        state.sortDir = 'asc';
      }}
      document.querySelectorAll('th.sortable').forEach(t => {{
        t.classList.remove('sort-asc', 'sort-desc');
      }});
      th.classList.add(state.sortDir === 'asc' ? 'sort-asc' : 'sort-desc');
      sortRows(key, state.sortDir);
      applyFilters();
    }});
  }});

  const flow = document.getElementById('flow');
  if (flow) {{
    flow.addEventListener('mouseover', e => {{
      const r = e.target.dataset && e.target.dataset.route;
      const g = e.target.dataset && e.target.dataset.group;
      flow.querySelectorAll('.edge').forEach(p => {{
        const m = (r && p.dataset.route === r) || (g && p.dataset.group === g);
        p.classList.toggle('hi', !!m);
      }});
      flow.querySelectorAll('.route-rect').forEach(p => p.classList.toggle('hi', !!(r && p.dataset.route === r)));
      flow.querySelectorAll('.ep-rect').forEach(p => p.classList.toggle('hi', !!(g && p.dataset.group === g)));
    }});
    flow.addEventListener('mouseout', () => {{
      flow.querySelectorAll('.hi').forEach(p => p.classList.remove('hi'));
    }});
  }}

  // Auto-expand if URL anchor matches endpoint row
  if (location.hash) {{
    const target = document.querySelector(location.hash);
    if (target && target.classList.contains('ep')) {{
      target.classList.add('expanded');
      const detail = target.nextElementSibling;
      if (detail && detail.classList.contains('detail')) detail.hidden = false;
    }}
  }}

  applyFilters();
}})();
</script>
</body>
</html>
"""


def render_html(
    spec: dict,
    endpoints: list[dict],
    trailing_pairs: list[tuple[str, str]],
    scoped_pairs: list[tuple[str, str, str]],
    output: Path,
    openapi_source: str,
) -> None:
    annotate_duplicates(endpoints, trailing_pairs, scoped_pairs)
    annotate_status(endpoints)
    lifecycles = build_lifecycles(endpoints)
    consolidations = build_consolidations(endpoints, trailing_pairs, scoped_pairs)

    used = sum(1 for e in endpoints if e["status"] == "active")
    orphans_count = sum(1 for e in endpoints if e["status"] == "orphan")
    all_routes = {r for e in endpoints for r in e["routes"]}
    groups = {e["group"] for e in endpoints}

    html_text = HTML_TEMPLATE.format(
        total=len(endpoints),
        groups=len(groups),
        used=used,
        orphans=orphans_count,
        dup_pairs=len(trailing_pairs) + len(scoped_pairs),
        routes_count=len(all_routes),
        generated_at=datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        openapi_version=spec.get("openapi", "?"),
        openapi_source=esc(openapi_source),
        treemap=render_treemap(endpoints),
        table_rows=render_table(endpoints),
        flow=render_flow(endpoints),
        lifecycle=render_lifecycle(lifecycles),
        consolidations=render_consolidations(consolidations),
        orphans_section=render_orphans(endpoints),
        facet_status=render_facet_status(endpoints),
        facet_method=render_facet_methods(endpoints),
        facet_group=render_facet_groups(endpoints),
    )

    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(html_text)
    print(
        f"Wrote {output} ({output.stat().st_size // 1024} KB) — "
        f"{len(endpoints)} endpoints, {orphans_count} orphans, "
        f"{len(trailing_pairs) + len(scoped_pairs)} duplicate pairs."
    )


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--openapi-url", default=DEFAULT_OPENAPI_URL)
    parser.add_argument("--openapi-file", type=Path)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()

    spec = load_openapi(args.openapi_url, args.openapi_file)
    backend_idx = scan_backend()
    files, hook_to_files = scan_frontend()
    endpoints = build_endpoints(spec, backend_idx)
    link_usage(endpoints, hook_to_files, files)
    trailing_pairs = detect_trailing_slash_dups(endpoints)
    scoped_pairs = detect_scoped_global_pairs(endpoints)
    src = args.openapi_file.as_posix() if args.openapi_file else args.openapi_url
    render_html(spec, endpoints, trailing_pairs, scoped_pairs, args.output, src)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
