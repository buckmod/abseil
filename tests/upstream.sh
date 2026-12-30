#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
compiler=${1:-clang}
buck=(./buck2 --isolation-dir "${BUCK_ISOLATION_DIR:-$compiler}")
options=(-c "cxx.compiler=$compiler" -j "${JOBS:-8}" --keep-going)

"${buck[@]}" mod check
# A few libraries have no test binary in the upstream graph.
extra=$("${buck[@]}" uquery \
    'attrregexfilter("srcs", "source", kind("^cxx_library$", //:)) - deps(kind("^cxx_test$", //:))')
if [[ -n $extra ]]; then
    mapfile -t libraries <<< "$extra"
    "${buck[@]}" build "${options[@]}" "${libraries[@]}"
fi
targets=$("${buck[@]}" uquery 'kind("^cxx_test$", //:)')
[[ -n $targets ]]
mapfile -t tests <<< "$targets"
"${buck[@]}" test "${options[@]}" "${tests[@]}"
