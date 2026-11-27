#!/usr/bin/env bash
# Run only in a disposable QA checkout, never the running production checkout.
set -Eeuo pipefail
umask 077

die() { printf 'BLOCKED: %s\n' "$*" >&2; exit 2; }
[[ $# -eq 3 ]] || die "usage: $0 EXPECTED_SHA /absolute/locked-venv/bin/python /absolute/new-evidence-dir"
expected=$1
py=$2
out=$3
[[ $expected =~ ^[0-9a-f]{40}$ ]] || die "exact SHA required"
[[ $py = /* && -x $py && $out = /* && ! -e $out ]] || die "absolute executable Python and unused evidence path required"
root=$(git rev-parse --show-toplevel)
cd "$root"
[[ $(git rev-parse HEAD) = "$expected" ]] || die "wrong checkout"
[[ -z $(git status --porcelain) ]] || die "tracked or untracked checkout changes"
[[ ! -e .env && ! -e backend/.env && ! -e frontend/.env && ! -e frontend/.env.local ]] || die "runtime dotenv present"
case "$out/" in "$root/"*) die "evidence must be outside the checkout";; esac
[[ -d frontend/node_modules ]] || die "install frontend lock dependencies in this disposable checkout first"
node=$(command -v node) || die "Node unavailable"
npm=$(command -v npm) || die "npm unavailable"
command -v unshare >/dev/null || die "network isolation unavailable"
command -v ip >/dev/null || die "ip command unavailable"
unshare -Urn -- bash -c 'ip link set lo up' || die "offline network namespace unavailable; do not run against a live environment"
mkdir -m 700 "$out"
mkdir -m 700 "$out/home" "$out/tmp"
export PATH="$(dirname "$py"):$(dirname "$node"):$(dirname "$npm"):/usr/bin:/bin"
offline() {
    unshare -Urn -- bash -c 'ip link set lo up; exec "$@"' _ \
        env -i PATH="$PATH" HOME="$out/home" TMPDIR="$out/tmp" \
        ENVIRONMENT=test PAPER_TRADING=true REAL_PUBLIC_DATA=false \
        DEFAULT_UNDERLYING=NIFTY LOG_LEVEL=WARNING \
        STERLING_UNDER_TEST=1 VITE_API_BASE_URL=http://localhost:8000 "$@"
}
offline "$py" - "$root" <<'PY'
import importlib.metadata as md
import pathlib, sys
from packaging.requirements import Requirement
root = pathlib.Path(sys.argv[1])
assert sys.version_info[:2] == (3, 12), "CPython 3.12 required"
for line in (root / "backend/requirements.lock.txt").read_text().splitlines():
    if not line.strip() or line.lstrip().startswith("#"):
        continue
    req = Requirement(line)
    assert req.specifier.contains(md.version(req.name)), f"lock mismatch: {req.name}"
print("Locked backend versions verified")
PY
[[ $(offline "$node" -p 'process.versions.node.split(".")[0]') = 22 ]] || die "Node 22 required"
printf '%s\n' "$expected" > "$out/source-sha.txt"
status=0
run() {
    local name=$1; shift
    local rc
    set +e
    "$@" > "$out/$name.log" 2>&1
    rc=$?
    set -e
    printf '%s\t%s\n' "$name" "$rc" | tee -a "$out/results.tsv"
    if (( rc != 0 )); then status=1; fi
}
run backend_compile offline "$py" -m compileall -q backend/app
run backend_tests offline bash -c 'cd backend && "$1" -m pytest tests/ -q --tb=short --junitxml="$2/backend.xml"' _ "$py" "$out"
run datalake_tests offline bash -c 'PYTHONPATH=.:backend "$1" -m pytest kitelake/tests -q --tb=short --junitxml="$2/datalake.xml"' _ "$py" "$out"
run release_compatibility offline bash -c 'PYTHONPATH=.:backend "$1" -m pytest scripts/tests/test_frontend_only_promotion.py -q --tb=short' _ "$py"
run frontend_tests offline bash -c 'cd frontend && npm test -- --run --coverage=false'
run frontend_build offline bash -c 'cd frontend && npm run build'
(
    cd "$out"
    sha256sum source-sha.txt results.tsv ./*.log ./*.xml 2>/dev/null || true
) > "$out/SHA256SUMS"
printf 'Evidence: %s\n' "$out"
exit "$status"
