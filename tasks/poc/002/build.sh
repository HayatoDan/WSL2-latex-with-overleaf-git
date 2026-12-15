#!/usr/bin/env bash
# Task 002 only. The synthetic projects live under the ignored projects tree.
set -euo pipefail

die() {
    printf 'Task 002: %s\n' "$*" >&2
    exit 2
}

[[ $# -ge 2 && $# -le 3 ]] || die 'usage: bash build.sh IMAGE@sha256:DIGEST ROOT.tex [noop|pdf-text]'
image=$1
source_path=$2
mode=${3:-build}
[[ $image =~ ^texlive/texlive@sha256:[[:xdigit:]]{64}$ ]] || die 'select a fixed texlive/texlive digest'
if [[ $source_path == *\\* || $source_path == [a-zA-Z]:/* ]]; then
    source_path=${source_path//\\//}
fi
if [[ $source_path =~ ^//(wsl\$|wsl\.localhost)/([^/]+)(/.*)$ ]]; then
    [[ ${BASH_REMATCH[2]} == "${WSL_DISTRO_NAME:-}" ]] || die 'UNC distribution differs from the running distribution'
    source_path=${BASH_REMATCH[3]}
elif [[ $source_path =~ ^[a-zA-Z]:/ ]]; then
    source_path=$(wslpath -u "$source_path") || die 'Windows drive path could not be translated'
elif [[ $source_path == //* || $source_path != /* ]]; then
    die 'use an absolute WSL path, Windows drive path or WSL UNC path'
fi

repo=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../../.." && pwd -P)
allowed="$repo/projects/astex-next-task002"
[[ $(realpath -e -- "$allowed") == "$allowed" ]] || die 'create a real Task 002 test directory first'
root=$(realpath -e -- "$source_path") || die 'root document does not exist'
[[ $root == "$allowed/"*/*.tex && -f $root && $root == "$(realpath -ms -- "$source_path")" ]] ||
    die 'root document must be a real .tex file inside a Task 002 fixture'
project=${root%/*}
entry=${root##*/}
build="$project/build"
[[ -d $build && $(realpath -e -- "$build") == "$build" ]] || die 'build must be an existing local directory'
case "$root" in
    *','*|*'"'*|*$'\n'*|*$'\r'*) die 'unsupported bind or document path character' ;;
esac

docker=(docker --host unix:///var/run/docker.sock)
volumes=$("${docker[@]}" image inspect --format '{{json .Config.Volumes}}' "$image" 2>/dev/null) ||
    die 'fixed image unavailable in local Docker Engine (no pull attempted)'
[[ $volumes == null || $volumes == '{}' ]] || die 'the PoC requires an image without declared volumes'
uid=$(id -u)
gid=$(id -g)
[[ $uid != 0 ]] || die 'run as the regular WSL user'

case "$mode" in
    build)
        command=(/bin/bash -c '
            export LC_ALL=C.UTF-8
            TIMEFORMAT="poc_latexmk_seconds=%3R"
            time latexmk -synctex=1 -interaction=nonstopmode -file-line-error -outdir=build "./$1"
        ' bash "$entry")
        ;;
    noop) command=(/bin/true) ;;
    pdf-text)
        command=(/usr/bin/gs -q -dSAFER -dBATCH -dNOPAUSE -sDEVICE=txtwrite
                 -sOutputFile=- "./build/${entry%.tex}.pdf")
        ;;
    *) die 'unknown mode' ;;
esac

run_dir=$(mktemp -d /tmp/astex-next-dev-002-XXXXXXXX)
trap 'rm -f -- "$run_dir/cid"; rmdir -- "$run_dir"' EXIT

interrupt() {
    local result=$1 cid
    trap '' INT TERM HUP
    # docker run records the ID after create. Wait for that ID or client exit
    # so a signal during creation does not remove a different container.
    while [[ ! -s $run_dir/cid ]] && kill -0 "$runner" 2>/dev/null; do
        sleep 0.05
    done
    if [[ -s $run_dir/cid ]]; then
        cid=$(<"$run_dir/cid")
        if [[ $cid =~ ^[0-9a-f]{64}$ ]] && "${docker[@]}" container inspect "$cid" >/dev/null 2>&1; then
            "${docker[@]}" container rm --force -- "$cid" >/dev/null ||
                printf 'Task 002: could not remove interrupted container\n' >&2
        fi
    fi
    wait "$runner" || :
    exit "$result"
}

(
    TIMEFORMAT='poc_docker_seconds=%3R'
    time "${docker[@]}" run --rm --pull=never --network none --read-only \
        --cap-drop ALL --security-opt no-new-privileges --user "$uid:$gid" \
        --name "${run_dir##*/}" --label org.astex-next.task=002 --cidfile "$run_dir/cid" \
        --tmpfs /tmp:rw,nosuid,nodev,mode=1777 \
        --env HOME=/tmp --env XDG_CACHE_HOME=/tmp/cache --env TEXMFVAR=/tmp/texmf-var \
        --mount "type=bind,source=$project,target=/work,readonly,bind-recursive=disabled" \
        --mount "type=bind,source=$build,target=/work/build,bind-recursive=disabled" \
        --workdir /work --entrypoint "${command[0]}" "$image" "${command[@]:1}"
) &
runner=$!
trap 'interrupt 130' INT
trap 'interrupt 143' TERM
trap 'interrupt 129' HUP
wait "$runner"
