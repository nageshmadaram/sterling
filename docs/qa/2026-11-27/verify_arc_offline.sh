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
[[ $py = /* && -x $py && $out = /* && ! -e $out && ! -L $out ]] || die "absolute executable Python and unused evidence path required"
root=$(git rev-parse --show-toplevel)
cd "$root"
root=$(pwd -P)
out=$(realpath -m -- "$out")
case "$out/" in "$root/"*) die "evidence must be outside the checkout";; esac
[[ ! -e $out && ! -L $out ]] || die "resolved evidence path already exists"
[[ $(git rev-parse HEAD) = "$expected" ]] || die "wrong checkout"
[[ -z $(git status --porcelain --untracked-files=all) ]] || die "tracked or untracked checkout changes"
# Vite, pydantic and local launch helpers can load mode-specific dotenv files.
# Refuse all runtime variants, including dangling symlinks; allow only regular
# documentation templates. Do not read, move, or delete any such file.
shopt -s nullglob
for dir in . backend frontend; do
    for f in "$dir"/.env "$dir"/.env.* "$dir"/.envrc; do
        [[ -e $f || -L $f ]] || continue
        case "$f" in
            *.example|*.sample|*.template|*.dist)
                [[ -f $f && ! -L $f ]] || die "unsafe dotenv template: $f"
                ;;
            *) die "runtime dotenv present: $f" ;;
        esac
    done
done
shopt -u nullglob
[[ -d frontend/node_modules ]] || die "install frontend lock dependencies in this disposable checkout first"
node=$(command -v node) || die "Node unavailable"
npm=$(command -v npm) || die "npm unavailable"
ns=$(command -v unshare) || die "network isolation unavailable"
ip_bin=$(command -v ip) || die "ip command unavailable"
bash_bin=$(command -v bash) || die "bash unavailable"
env_bin=$(command -v env) || die "env unavailable"
"$ns" -Urn -- "$bash_bin" -c '"$1" link set lo up' _ "$ip_bin" || die "offline network namespace unavailable; do not run against a live environment"
mkdir -m 700 -- "$out"
mkdir -m 700 -- "$out/home" "$out/tmp"
export PATH="$(dirname "$py"):$(dirname "$node"):$(dirname "$npm"):/usr/bin:/bin"
offline() {
    "$ns" -Urn -- "$bash_bin" -c 'set -e; "$1" link set lo up; shift; exec "$@"' _ "$ip_bin" \
        "$env_bin" -i PATH="$PATH" HOME="$out/home" TMPDIR="$out/tmp" \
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
assert sys.prefix != sys.base_prefix, "dedicated virtualenv required"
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
run backend_tests offline "$bash_bin" -c 'cd backend && "$1" -m pytest tests/ -q --tb=short --junitxml="$2/backend.xml"' _ "$py" "$out"
run datalake_tests offline "$bash_bin" -c 'PYTHONPATH=.:backend "$1" -m pytest kitelake/tests -q --tb=short --junitxml="$2/datalake.xml"' _ "$py" "$out"
run release_compatibility offline "$bash_bin" -c 'PYTHONPATH=.:backend "$1" -m pytest scripts/tests/test_frontend_only_promotion.py -q --tb=short' _ "$py"
# npm ls alone checks declared semver ranges, not every lockfile version.
# Missing Tailwind CLI bytes can also survive an apparently installed tree.
run frontend_dependencies offline "$bash_bin" -c 'cd frontend && "$1" ls --all && "$2" -e '"'"'
const fs = require("node:fs");
const path = require("node:path");
const lock = JSON.parse(fs.readFileSync("package-lock.json", "utf8"));
if (!lock.packages || lock.lockfileVersion < 2) throw Error("Unsupported lockfile");
const root = lock.packages[""];
for (const name of Object.keys({...root.dependencies, ...root.devDependencies})) {
  const key = "node_modules/" + name;
  const expected = lock.packages[key];
  const installed = JSON.parse(fs.readFileSync(path.join(key, "package.json"), "utf8"));
  if (!expected || installed.version !== expected.version) throw Error("Direct lock mismatch: " + name);
}
const cli = "node_modules/@tailwindcss/cli/dist/index.mjs";
if (!fs.statSync(cli).isFile()) throw Error("Tailwind CLI entry missing");
console.log("Direct locked versions and Tailwind CLI entry verified");
'"'"'' _ "$npm" "$node"
run frontend_typecheck offline "$bash_bin" -c 'cd frontend && ./node_modules/.bin/tsc --noEmit'
run frontend_tests offline "$bash_bin" -c 'cd frontend && "$1" test -- --run --coverage=false' _ "$npm"
run frontend_build offline "$bash_bin" -c 'cd frontend && "$1" run build' _ "$npm"
for xml in backend.xml datalake.xml; do
    if [[ ! -s $out/$xml ]]; then
        printf 'missing_receipt_%s\t1\n' "$xml" | tee -a "$out/results.tsv"
        status=1
    fi
done
(
    cd "$out"
    shopt -s nullglob
    sha256sum -- source-sha.txt results.tsv ./*.log ./*.xml
) > "$out/SHA256SUMS" || die "evidence checksum creation failed"
(cd "$out" && sha256sum -c -- SHA256SUMS) || die "evidence checksum verification failed"
printf 'Evidence: %s\n' "$out"
exit "$status"
