#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["libclang==18.1.1"]
# ///
"""Generate a named-module interface unit that re-exports the public names of header files.

The headers are included in the global module fragment, and every public namespace-scope name is
exported with a using-declaration. A declaration that the module purview does not reach is discarded
from the global module fragment ([module.global.frag]), so free operators and swap overloads, which
importers find only by name or ADL, are listed as well, and the purview names each template outside
the exported namespaces that the headers specialize (e.g. std::tuple_size), which keeps those
specializations.
"""

import argparse
import difflib
import os
import shutil
import subprocess
import sys
from collections.abc import Iterator, Sequence
from pathlib import Path
from typing import NamedTuple

import clang.cindex as ci

DEFAULT_SKIPPED_NAMESPACES = ("detail", "bits", "impl")

EXPORTED_KINDS = frozenset(
    {
        ci.CursorKind.STRUCT_DECL,
        ci.CursorKind.CLASS_DECL,
        ci.CursorKind.UNION_DECL,
        ci.CursorKind.ENUM_DECL,
        ci.CursorKind.CLASS_TEMPLATE,
        ci.CursorKind.FUNCTION_DECL,
        ci.CursorKind.FUNCTION_TEMPLATE,
        ci.CursorKind.VAR_DECL,
        ci.CursorKind.TYPEDEF_DECL,
        ci.CursorKind.TYPE_ALIAS_DECL,
        ci.CursorKind.TYPE_ALIAS_TEMPLATE_DECL,
        ci.CursorKind.CONCEPT_DECL,
        # variable templates
        ci.CursorKind.UNEXPOSED_DECL,
        # names made public from elsewhere, e.g. `using detail::thing;`
        ci.CursorKind.USING_DECLARATION,
    }
)

DECLARATION_KINDS = EXPORTED_KINDS | {
    ci.CursorKind.CLASS_TEMPLATE_PARTIAL_SPECIALIZATION
}


def system_include_dirs(clang: str, std: str) -> list[str]:
    """Returns the include search directories that `clang` uses for C++ at `std`."""
    result = subprocess.run(
        [clang, "-x", "c++", f"-std={std}", "-E", "-v", os.devnull],
        capture_output=True,
        text=True,
        check=True,
    )
    lines = result.stderr.splitlines()
    begin = lines.index("#include <...> search starts here:") + 1
    end = lines.index("End of search list.")
    return [
        line.strip().removesuffix(" (framework directory)") for line in lines[begin:end]
    ]


def use_matching_libclang(clang: str) -> None:
    """Loads the libclang installed with `clang`, if any, instead of the one bundled with the libclang package.

    An older libclang may fail to parse the newer standard library headers that `clang` uses.
    """
    resource_dir = subprocess.run(
        [clang, "-print-resource-dir"], capture_output=True, text=True, check=True
    ).stdout.strip()
    lib_dir = Path(resource_dir).parents[1]
    candidates = sorted(
        p
        for pattern in ("libclang.so*", "libclang-*.so*", "libclang.dylib")
        for p in lib_dir.glob(pattern)
        if "libclang-cpp" not in p.name
    )
    if candidates:
        ci.Config.set_library_file(str(candidates[0]))


def is_under(path: Path, directory: Path) -> bool:
    return path.resolve().is_relative_to(directory.resolve())


def declared_names(
    cursor: ci.Cursor, include_dir: Path
) -> Iterator[tuple[tuple[str, ...], str, ci.CursorKind]]:
    """Yields (namespace, name, kind) for each declaration of a namespace member under `cursor` in a header of `include_dir`.

    The namespace is the semantic one, so `struct std::tuple_size<...>` declared at global scope yields (("std",), "tuple_size").
    """
    for child in cursor.get_children():
        location = child.location.file
        if location is None or not is_under(Path(location.name), include_dir):
            continue
        if child.kind == ci.CursorKind.NAMESPACE:
            yield from declared_names(child, include_dir)
        elif (
            child.kind in DECLARATION_KINDS
            and child.spelling
            and not child.spelling.startswith("<")
        ):
            scope = namespace_of(child)
            if scope is not None:
                yield scope, child.spelling, child.kind


def namespace_of(cursor: ci.Cursor) -> tuple[str, ...] | None:
    """Returns the namespace that `cursor` is a member of, or None for a class member defined at namespace scope."""
    scope: list[str] = []
    parent = cursor.semantic_parent
    while parent is not None and parent.kind != ci.CursorKind.TRANSLATION_UNIT:
        if parent.kind != ci.CursorKind.NAMESPACE:
            return None
        scope.append(parent.spelling)
        parent = parent.semantic_parent
    return tuple(reversed(scope))


class Names(NamedTuple):
    exported: dict[tuple[str, ...], list[str]]
    """Public names by namespace."""
    specialized: list[str]
    """Qualified names of the templates outside the exported namespaces that the headers specialize."""


def collect_names(
    headers: Sequence[str],
    include_dir: Path,
    std: str,
    clang: str,
    roots: Sequence[tuple[str, ...]],
    skipped: frozenset[str],
) -> Names:
    source = "".join(f"#include <{header}>\n" for header in headers)
    args = ["-x", "c++", f"-std={std}", f"-I{include_dir}"]
    args += [f"-isystem{directory}" for directory in system_include_dirs(clang, std)]
    tu = ci.Index.create().parse(
        "module_headers.cpp", args=args, unsaved_files=[("module_headers.cpp", source)]
    )
    errors = [d for d in tu.diagnostics if d.severity >= ci.Diagnostic.Error]
    if errors:
        raise SystemExit(
            "failed to parse the headers:\n" + "\n".join(str(d) for d in errors)
        )

    exported: dict[tuple[str, ...], set[str]] = {}
    specialized: set[str] = set()
    for scope, name, kind in declared_names(tu.cursor, include_dir):
        root = next((root for root in roots if scope[: len(root)] == root), None)
        if root is None:
            # The headers declare new names only in the exported namespaces, so this specializes a template of another library,
            # unless it is a using-declaration, which declares no entity for the purview to reach.
            if kind != ci.CursorKind.USING_DECLARATION:
                specialized.add("::".join((*scope, name)))
        elif not skipped.intersection(scope[len(root) :]):
            exported.setdefault(scope, set()).add(name)
    return Names(
        {scope: sorted(exported[scope]) for scope in sorted(exported)},
        sorted(specialized),
    )


def render(
    module: str, headers: Sequence[str], names: Names, reach_namespace: str
) -> str:
    lines = ["// Generated by tools/gen_module.py: do not edit by hand.", "module;", ""]
    lines += [f"#include <{header}>" for header in headers]
    lines += ["", f"export module {module};"]
    for scope, scope_names in names.exported.items():
        namespace = "::".join(scope)
        lines += ["", f"export namespace {namespace} {{"]
        lines += [f"using {namespace}::{name};" for name in scope_names]
        lines += [f"}}  // namespace {namespace}"]
    if names.specialized:
        lines += [
            "",
            "// Reaches the specializations of these templates in the headers, which are otherwise discarded.",
        ]
        lines += [f"namespace {reach_namespace} {{"]
        lines += [f"using {name};" for name in names.specialized]
        lines += [f"}}  // namespace {reach_namespace}"]
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "headers", nargs="+", help="headers to include, relative to --include-dir"
    )
    parser.add_argument("--module", required=True, help="module name, e.g. yk.polyfill")
    parser.add_argument("--include-dir", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument(
        "--std",
        default="c++20",
        help="language standard to parse the headers at (default: c++20)",
    )
    parser.add_argument(
        "--clang",
        default=os.environ.get("CLANG", "clang++"),
        help="compiler that provides the system include directories",
    )
    parser.add_argument(
        "--namespace",
        action="append",
        required=True,
        help="namespace whose public names are exported, e.g. yk::polyfill (repeatable)",
    )
    parser.add_argument(
        "--skip-namespace",
        action="append",
        default=[],
        help="namespace nested in a --namespace whose names are not exported (repeatable)",
    )
    parser.add_argument(
        "--reach-namespace",
        help="non-exported namespace for the declarations that reach specializations (default: <first --namespace>::detail::module_reach)",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="fail if --output differs from the generated text instead of writing it",
    )
    args = parser.parse_args()

    if shutil.which(args.clang) is None:
        parser.error(f"{args.clang} not found; set --clang or CLANG")

    use_matching_libclang(args.clang)
    skipped = frozenset((*DEFAULT_SKIPPED_NAMESPACES, *args.skip_namespace))
    roots = [tuple(namespace.split("::")) for namespace in args.namespace]
    names = collect_names(
        args.headers, args.include_dir, args.std, args.clang, roots, skipped
    )
    reach_namespace = (
        args.reach_namespace or f"{args.namespace[0]}::detail::module_reach"
    )
    text = render(args.module, args.headers, names, reach_namespace)

    if not args.check:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text)
        return 0

    current = args.output.read_text() if args.output.exists() else ""
    if current == text:
        return 0
    sys.stdout.writelines(
        difflib.unified_diff(
            current.splitlines(keepends=True),
            text.splitlines(keepends=True),
            str(args.output),
            "generated",
        )
    )
    print(
        f"{args.output} is out of date; rerun tools/gen_module.py without --check",
        file=sys.stderr,
    )
    return 1


if __name__ == "__main__":
    sys.exit(main())
