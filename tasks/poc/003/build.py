"""Isolated Task 003 recipe. Arguments are the workspace folder and root TeX file."""
import fcntl
import gzip
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import tempfile
import time

STATE = Path(__file__).resolve().parents[3] / "projects/astex-next-task003"
DOCKER = ["docker", "--host", "unix:///var/run/docker.sock"]


def fail(message, code=2):
    print("Task 003:", message, file=sys.stderr)
    raise SystemExit(code)


def local(value):
    value = value.replace("\\", "/")
    if value.startswith("//"):
        pieces = value[2:].split("/", 2)
        if (len(pieces) != 3 or pieces[0].lower() not in ("wsl$", "wsl.localhost")
                or pieces[1].lower() != os.environ["WSL_DISTRO_NAME"].lower()):
            fail("unknown UNC share")
        value = "/" + pieces[2]
    elif re.match("^[A-Za-z]:/", value):
        value = subprocess.check_output(["wslpath", "-u", value], text=True).rstrip("\n")
    path = Path(value)
    if not path.is_absolute() or path.resolve() != path or any(c in value for c in ',"\r\n'):
        fail("unsafe path")
    return path


def publish_synctex(sync, cwd):
    if not sync.is_file():
        return
    pdf_dir = os.fsencode(cwd / "build")
    source = gzip.decompress(sync.read_bytes())
    content = bytearray()
    anchor = 0
    for line in source.splitlines(keepends=True):
        if re.fullmatch(rb"![0-9]+\n", line):
            offset = len(content) - anchor
            anchor = len(content)
            line = f"!{offset}\n".encode("ascii")
        else:
            match = re.fullmatch(rb"(Input:[0-9]+:)(/work/[^\n]+)\n", line)
            if match:
                path = os.path.normpath(match[2])
                if path.startswith(b"/work/"):
                    # Keep the engine's original filename encoding.
                    line = match[1] + os.path.relpath(path, pdf_dir) + b"\n"
        content.extend(line)
    if content != source:
        with tempfile.TemporaryDirectory(dir=sync.parent) as tmp:
            updated = Path(tmp) / sync.name
            updated.write_bytes(gzip.compress(content))
            updated.replace(sync)


def build(folder, root, pdf_text=False):
    config = json.loads((STATE / "session.json").read_text())
    if STATE.resolve() != STATE or not re.fullmatch("[a-f0-9]{32}", config["id"]):
        fail("invalid session")
    base = folder.parent
    if base not in (STATE / "A", Path(config["temp"]) / ("astex-next-dev-003-" + config["id"]) / "B"):
        fail("outside test areas")
    if not root.is_relative_to(folder) or root.suffix != ".tex" or not root.is_file():
        fail("invalid root")
    image = config["image"]
    if not re.fullmatch("texlive/texlive@sha256:[a-f0-9]{64}", image) or not os.getuid():
        fail("use a fixed image and regular WSL account")
    with (STATE / (base.name + "-" + folder.name + ".lock")).open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            fail("project already building", 75)
        output = root.parent / "build"
        if output.is_symlink() or output.resolve() != output:
            fail("unsafe build directory")
        output.mkdir(exist_ok=True)
        info = subprocess.run(DOCKER + ["image", "inspect", "--format", "{{json .Config.Volumes}}", image],
                              capture_output=True, text=True)
        if info.returncode or info.stdout.strip() not in ("null", "{}"):
            fail("local engine or fixed image unavailable, or image declares volumes")
        cwd = Path("/work") / root.parent.relative_to(folder)
        sync = output / (root.stem + ".synctex.gz")
        args = ["latexmk"]
        if root.parent != folder and not any((root.parent / rc).exists() for rc in ("latexmkrc", ".latexmkrc")):
            for rc in ("latexmkrc", ".latexmkrc"):
                if (folder / rc).is_file():
                    args += ["-r", "/work/" + rc]
                    break
        args += ["-synctex=1", "-interaction=nonstopmode", "-halt-on-error", "-file-line-error",
                 "-outdir=build", "./" + root.name]
        if pdf_text:
            args = ["gs", "-q", "-dSAFER", "-dBATCH", "-dNOPAUSE", "-sDEVICE=txtwrite",
                    "-sOutputFile=-", "./build/" + root.stem + ".pdf"]
        with tempfile.TemporaryDirectory(prefix="astex-next-dev-003-", dir=STATE) as tmp:
            cidfile = Path(tmp) / "cid"
            cmd = DOCKER + [
                "run", "--rm", "--network", "none", "--pull=never", "--read-only",
                "--name", Path(tmp).name, "--label", "org.astex-next.task=" + config["id"],
                "--cidfile", str(cidfile), "--user", f"{os.getuid()}:{os.getgid()}",
                "--security-opt", "no-new-privileges", "--cap-drop", "ALL",
                "--tmpfs", "/tmp:rw,nosuid,nodev,mode=1777",
                "-e", "HOME=/tmp", "-e", "XDG_CACHE_HOME=/tmp/cache", "-e", "TEXMFVAR=/tmp/texmf-var",
                "-e", "LC_ALL=C.UTF-8",
                "--mount", f"type=bind,source={folder},target=/work,readonly,bind-recursive=disabled",
                "--mount", f"type=bind,source={output},target={cwd}/build,bind-recursive=disabled",
                "-w", str(cwd), "--entrypoint", "/bin/bash", image, "-c",
                'TIMEFORMAT="latexmk_seconds=%3R"; time "$@"', "bash", *args,
            ]
            interrupted = []

            def cancel(sig, frame):
                interrupted.append(sig)

            for sig in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT):
                signal.signal(sig, cancel)
            proc = subprocess.Popen(cmd, start_new_session=True)
            while proc.poll() is None:
                if interrupted and cidfile.exists():
                    cid = cidfile.read_text().strip()
                    if re.fullmatch("[a-f0-9]{64}", cid):
                        subprocess.run(DOCKER + ["rm", "-f", cid], stdout=subprocess.DEVNULL)
                        break
                time.sleep(.02)
            result = proc.wait()
            if not pdf_text:
                if result or interrupted:
                    sync.unlink(missing_ok=True)
                else:
                    publish_synctex(sync, cwd)
            if interrupted:
                fail("interrupted", 128 + interrupted[0])
            if result:
                fail("build failed, previous PDF may be stale", result)


if __name__ == "__main__":
    if len(sys.argv) != 3 and (len(sys.argv) != 4 or sys.argv[3] != "--pdf-text"):
        fail("expected folder and document paths")
    build(local(sys.argv[1]), local(sys.argv[2]), pdf_text=len(sys.argv) == 4)
