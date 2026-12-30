#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
repo=$PWD
compiler=${1:-clang}
work=$(mktemp -d)
cleanup() {
    for dir in "$work/re2" "$work/consumer"; do
        if [[ -d $dir/buck-out ]]; then
            (cd "$dir" && ./buck2 kill) || true
        fi
    done
    rm -rf "$work"
}
trap cleanup EXIT

copier copy --trust --defaults --vcs-ref v0.7.2 gh:buckmod/buck2-cpp-starter "$work/consumer"

# Resolve both roots against the same package identity and relative path.
# The application must confirm the local source requested by RE2.
mkdir -p "$work/re2/vendor/abseil"
cp -R .buckconfig .buckconfig.d BUCK ./*.bzl "$work/re2/vendor/abseil/"
cp .buckconfig buck2 "$work/re2/"
cp tests/re2.BUCK "$work/re2/BUCK"
cd "$work/re2"
cat > MODULE.bzl <<'MODULE'
module(
    "re2",
    deps = {"abseil": local("vendor/abseil", package = "buckmod/abseil")},
)
MODULE
./buck2 mod resolve
./buck2 mod check

cd "$work/consumer"
mkdir -p vendor/re2 tests
cp -R "$work/re2"/{BUCK,MODULE.bzl,.buckconfig,.buckconfig.d} vendor/re2/
cp -R "$work/re2/vendor/abseil" vendor/
./buckmod add buckmod/abseil --path vendor/abseil --yes
./buckmod add buckmod/re2 --path vendor/re2 --yes
./buck2 mod check
cp "$repo/tests/consumer.BUCK" tests/BUCK
cp "$repo/tests/consumer.cc" tests/
./buck2 uquery 'deps(//tests:consumer-static)' > "$work/graph"
test "$(grep -c '//:strings$' "$work/graph")" = 1
if grep -Eq '//:(googletest|gtest|gmock|.*_test)$' "$work/graph"; then
    echo "Consumer unexpectedly requires a test target" >&2
    exit 1
fi
./buck2 test //tests: -c "cxx.compiler=$compiler" -m no_symbols -j "${JOBS:-8}"
