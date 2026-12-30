# Abseil for Buckmod

The `buckmod/abseil` package maps [Abseil 20260817.0](https://github.com/abseil/abseil-cpp/releases/tag/20260817.0)
to individual Buck2 libraries on Linux. Buck2 downloads the pinned upstream
archive and builds the components selected by the consuming targets.
Use one Abseil revision throughout the dependency graph.

## Use the package

Add Abseil from the official Registry in a
[Buck2 C++ Starter](https://github.com/buckmod/buck2-cpp-starter) project.
The package version uses three fields for the upstream release, padding
the date and patch number with a zero. The fourth field identifies the
revision of the Buck2 rules.

```sh
./buckmod add buckmod/abseil@20260817.0.0.1 --yes
./buck2 mod check
```

To try a local checkout in `vendor/abseil`, use
`./buckmod add buckmod/abseil --path vendor/abseil --yes` instead.

Use the flat target names from [the public list](components.bzl). For
example, a target using `absl::StrCat`, `absl::StatusOr` and
`absl::flat_hash_map` declares these dependencies.

```python
cxx_binary(
    name = "app",
    srcs = ["main.cc"],
    deps = [
        "abseil//:flat_hash_map",
        "abseil//:statusor",
        "abseil//:strings",
    ],
)
```

The application selects the toolchain, standard library and link style.
Use the same package identity and configuration for direct and transitive
uses of Abseil. Enable POSIX threads in the consuming toolchain, as the
Starter does by default. The shared include path exposes the upstream
`absl/` tree. Declare each component you use directly so that its link
dependencies follow it.

## Run the tests

Use Linux with DotSlash, Python 3, GNU ar, LLD, and the system time zone
database. The standalone test toolchain uses C++23 with Clang and libc++ or
GCC and libstdc++. Install the corresponding development headers and libraries.
Run the upstream suite with either compiler, or request a single target.

```sh
tests/upstream.sh clang
tests/upstream.sh gcc
./buck2 test //:statusor_test -c cxx.compiler=clang
```

Set `JOBS` to limit concurrent actions. Each compiler has a separate Buck2
output directory. The script also builds compiled libraries outside the
test dependency graph. GoogleTest and GoogleMock are pinned test inputs.
Only the root workspace declares them and the upstream tests.

The consumer test needs Git and Copier 9.19.3. It creates a Starter project
and an independent RE2 package, pins both paths through the dependency graph
to the same Abseil cell and runs the application with static and shared links.

```sh
tests/consumer.sh clang
tests/consumer.sh gcc
```

## Refresh the graph

The package version `20260817.0.0.1` uses the upstream date, patch number,
a zero padding field and a Buck2 packaging revision. To update it, change
the archive pins in [rules.bzl](rules.bzl), update [MODULE.bzl](MODULE.bzl)
and run `./buck2 mod resolve`. Review the resulting lock and generated files.

The generator requires Python 3.10+, CMake and a C++23 compiler. Use the
same source trees that Buck2 fetched. Remove `--check` to write the files.

```sh
abseil=$(./buck2 build //:source --show-full-simple-output)
googletest=$(./buck2 build //:googletest --show-full-simple-output)
python3 tools/generate.py --check "$abseil" "$googletest"
```

CMake supplies the source lists, flat names and dependency edges. The
generator adds components that Bazel exposes publicly and maps their
directory-local names onto the same targets. Randen selects its hardware
implementation flags per target CPU. The rest of the application keeps
its own instruction set baseline.

The test list follows the upstream CMake suite. It also covers the
Linux unit tests for unique names, Cord buffers and the CCTZ time zone
library from Bazel. The two logging macro families use their respective
upstream sources. Benchmarks and Windows-specific tests are outside
this suite. CMake and Bazel are not required for ordinary Buck2 builds.
