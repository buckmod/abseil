"""Refresh the Linux targets using pinned Abseil and GoogleTest source trees."""

import argparse
import ast
import json
import subprocess
import tempfile
from graphlib import TopologicalSorter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
KEYS = {
    "NAME",
    "SRCS",
    "HDRS",
    "COPTS",
    "LINKOPTS",
    "DEFINES",
    "DEPS",
    "PUBLIC",
    "TESTONLY",
    "DISABLE_INSTALL",
}
GTEST = {"gtest", "gmock", "gtest_main", "gmock_main"}


def configure(source, googletest, build):
    trace = build / "trace.jsonl"
    subprocess.run(
        [
            "cmake",
            "-S",
            source,
            "-B",
            build,
            "-Wno-author",
            "-DABSL_ENABLE_INSTALL=OFF",
            "-DABSL_BUILD_TESTING=ON",
            "-DABSL_USE_GOOGLETEST_HEAD=OFF",
            f"-DABSL_LOCAL_GOOGLETEST_DIR={googletest}",
            "-DCMAKE_CXX_STANDARD=23",
            "--trace-expand",
            "--trace-format=json-v1",
            f"--trace-redirect={trace}",
        ],
        check=True,
    )
    return trace


def bazel_public(source, folders):
    # Some public libraries such as flags and btree omit PUBLIC in CMake.
    # Read literal cc_library attributes without evaluating the BUILD files.
    for path in sorted((source / "absl").rglob("BUILD.bazel")):
        group = path.relative_to(source).parts[1]
        for stmt in ast.parse(path.read_text()).body:
            if not isinstance(stmt, ast.Expr) or not isinstance(stmt.value, ast.Call):
                continue
            if getattr(stmt.value.func, "id", None) != "cc_library":
                continue
            attrs = {arg.arg: arg.value for arg in stmt.value.keywords}
            if "testonly" in attrs and ast.literal_eval(attrs["testonly"]):
                continue
            if "visibility" not in attrs or not any(
                isinstance(item, ast.Constant) and item.value == "//visibility:public"
                for item in ast.walk(attrs["visibility"])
            ):
                continue
            name = ast.literal_eval(attrs["name"])
            # Bazel uses directory-local names. The Buck2 API uses flat CMake names.
            names = {name, f"{group}_{name}", f"internal_{name}"}
            if group == "flags" and name == "flag":
                names = {"flags"}
            matches = [
                key
                for key in names
                if key in folders and path.is_relative_to(folders[key])
            ]
            if len(matches) != 1:
                raise ValueError(
                    f"Map {path}:{name} to one CMake target, got {matches}"
                )
            yield matches[0]


def extract(source, trace):
    libraries, helpers, tests, folders = {}, {}, {}, {}
    public = set()
    with trace.open() as lines:
        for line in lines:
            call = json.loads(line)
            kind = call.get("cmd")
            if kind not in ("absl_cc_library", "absl_cc_test"):
                continue
            fields = {}
            for arg in call["args"]:
                if arg.upper() in KEYS:
                    values = fields[arg.upper()] = []
                else:
                    values.extend(arg.split(";"))
            (name,) = fields["NAME"]
            folder = Path(call["file"]).parent
            srcs = []
            # CMake also compiles sources in HDRS, including internal/escaping.cc.
            for item in fields.get("SRCS", []) + fields.get("HDRS", []):
                if item.startswith("$<$<PLATFORM_ID:Windows>:"):
                    continue
                if item.endswith((".h", ".inc")):
                    continue
                if not item.endswith(".cc"):
                    raise ValueError(f"{name}: unsupported source {item}")
                srcs.append(str((folder / item).relative_to(source)))
            deps = []
            for dep in fields.get("DEPS", []):
                if dep.startswith(("absl::", "GTest::")):
                    deps.append(dep.split("::")[1])
                elif dep != "Threads::Threads" and not dep.startswith(
                    "$<$<PLATFORM_ID:Darwin,"
                ):
                    raise ValueError(f"{name}: unsupported dependency {dep}")
            if kind == "absl_cc_test":
                graph = tests
            elif "TESTONLY" in fields:
                graph = helpers
            else:
                graph = libraries
                folders[name] = folder
                if "PUBLIC" in fields:
                    public.add(name)
            if name in graph:
                raise ValueError(f"duplicate target {name}")
            graph[name] = (srcs, list(dict.fromkeys(deps)))
    public.update(bazel_public(source, folders))
    return libraries, helpers, tests, sorted(public)


def supplement_tests(tests):
    # In 20260817.0 CMake selects log_basic_test.cc for both logging APIs.
    tests["absl_log_basic_test"][0][:] = ["absl/log/absl_log_basic_test.cc"]
    # Linux unit tests listed only in BUILD.bazel.
    tests["unique_small_name_test"] = (
        ["absl/base/internal/unique_small_name_test.cc"],
        ["core_headers", "strings", "gtest_main"],
    )
    tests["cord_buffer_test"] = (
        ["absl/strings/cord_buffer_test.cc"],
        [
            "cord",
            "cord_internal",
            "cord_rep_test_util",
            "string_view",
            "config",
            "hardening",
            "span",
            "gmock_main",
        ],
    )
    for test in [
        "civil_time",
        "time_zone_format",
        "time_zone_lookup",
        "time_zone_posix",
    ]:
        deps = ["civil_time", "config", "gmock_main"]
        if test != "civil_time":
            deps.append("time_zone")
        srcs = [f"absl/time/internal/cctz/src/{test}_test.cc"]
        if test == "time_zone_lookup":
            srcs.append("absl/time/internal/cctz/src/test_time_zone_names.cc")
        tests[f"cctz_{test}_test"] = (srcs, deps)


def validate(source, libraries, helpers, tests):
    graph = libraries | helpers | tests
    if len(graph) != sum(map(len, (libraries, helpers, tests))):
        raise ValueError("Abseil targets must have unique names")
    for name, (srcs, deps) in graph.items():
        if name in tests and not srcs:
            raise ValueError(f"empty test {name}")
        for src in srcs:
            if not (source / src).is_file():
                raise ValueError(f"{name}: missing {src}")
        allowed = (
            libraries.keys()
            if name in libraries
            else libraries.keys() | helpers.keys() | GTEST
        )
        if missing := set(deps) - allowed:
            raise ValueError(f"{name}: unexpected dependencies {missing}")
    tuple(TopologicalSorter({k: deps for k, (_, deps) in graph.items()}).static_order())


def render(**graphs):
    text = [
        '"""Generated by tools/generate.py. Each target lists sources and direct dependencies."""'
    ]
    for name, graph in graphs.items():
        text.append("")
        if isinstance(graph, list):
            text.append(name + " = [")
            text.extend(f'    "{v}",' for v in graph)
            text.append("]")
            continue
        text.append(name + " = {")
        for key, value in sorted(graph.items()):
            srcs, deps = map(json.dumps, value)
            text.append(f'    "{key}": ({srcs}, {deps}),')
        text.append("}")
    return "\n".join(text) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("abseil", type=Path)
    parser.add_argument("googletest", type=Path)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    source = args.abseil.resolve()
    with tempfile.TemporaryDirectory() as tmp:
        trace = configure(source, args.googletest.resolve(), Path(tmp))
        libraries, helpers, tests, public = extract(source, trace)
    supplement_tests(tests)
    validate(source, libraries, helpers, tests)
    for file, contents in {
        "components.bzl": render(PUBLIC=public, LIBRARIES=libraries),
        "test_components.bzl": render(HELPERS=helpers, TESTS=tests),
    }.items():
        if args.check:
            if (ROOT / file).read_text() != contents:
                raise SystemExit(f"stale file: {file}")
        else:
            (ROOT / file).write_text(contents)
    print(
        f"{len(public)} public targets, {len(libraries)} libraries, {len(helpers)} helpers, {len(tests)} tests"
    )


if __name__ == "__main__":
    main()
