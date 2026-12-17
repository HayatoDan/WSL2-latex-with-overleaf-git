"""Build the active LaTeX project in a local, network-disabled TeX Live container."""
import csv
import fcntl
import gzip
import hashlib
import io
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import tempfile
import uuid
import zlib

DOCKER = ["docker", "--host", "unix:///var/run/docker.sock"]
CONTAINER_PROJECT = Path("/work")
RC_NAMES = ("latexmkrc", ".latexmkrc")


def local_path(value):
    if re.match(r"^[A-Za-z]:[\\/]", value):
        value = subprocess.check_output(
            ["wslpath", "-u", value.replace("\\", "/")], text=True
        ).removesuffix("\n")
    path = Path(value)
    if not path.is_absolute() or value.startswith("//") or any(c in value for c in "\r\n"):
        raise ValueError("expected an absolute Windows drive or WSL path")
    return path.resolve(strict=True)


def bind_mount(source, target, *, readonly=False):
    # Docker parses --mount as CSV, including commas in Windows folder names.
    fields = ["type=bind", f"source={source}", f"target={target}", "bind-recursive=disabled"]
    if readonly:
        fields.append("readonly")
    spec = io.StringIO()
    csv.writer(spec).writerow(fields)
    return spec.getvalue().removesuffix("\r\n")


def cache_directory(folder, image_id):
    base = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache"))
    if not base.is_absolute():
        raise ValueError("XDG_CACHE_HOME must be an absolute Linux path")
    base = base.resolve()
    mounts = []
    for line in Path("/proc/self/mountinfo").read_text().splitlines():
        fields, details = line.split(" - ", 1)
        mount = re.sub(r"\\([0-7]{3})", lambda m: chr(int(m[1], 8)), fields.split()[4])
        if base.is_relative_to(mount):
            mounts.append((len(mount), details.split()[0]))
    filesystem = max(mounts, default=(0, ""))[1]
    if filesystem not in {"ext2", "ext3", "ext4", "btrfs", "xfs", "f2fs", "zfs"}:
        raise ValueError("TeX Live cache must be on a persistent Linux filesystem")
    key = hashlib.sha256(os.fsencode(folder)).hexdigest()
    cache = base / "astex" / "texlive-v1" / image_id.removeprefix("sha256:") / key
    if cache.is_relative_to(folder) or cache.resolve() != cache:
        raise ValueError("TeX Live cache must be outside the project and use real directories")
    cache.mkdir(parents=True, exist_ok=True, mode=0o700)
    return cache


def rewrite_synctex(sync, pdf_dir):
    if not sync.is_file():
        return
    source = gzip.decompress(sync.read_bytes())
    content = bytearray()
    anchor = 0
    prefix = os.fsencode(CONTAINER_PROJECT) + b"/"
    base = os.fsencode(pdf_dir)
    for line in source.splitlines(keepends=True):
        if re.fullmatch(rb"![0-9]+\n", line):
            offset = len(content) - anchor
            anchor = len(content)
            line = f"!{offset}\n".encode("ascii")
        elif line.startswith(b"Input:") and line.endswith(b"\n"):
            _, tag, filename = line[:-1].split(b":", 2)
            if filename.startswith(prefix):
                path = os.path.normpath(filename)
                if path.startswith(prefix):
                    # pLaTeX can encode the filename differently from pdfLaTeX.
                    line = b"Input:" + tag + b":" + os.path.relpath(path, base) + b"\n"
        content.extend(line)
    if content != source:
        with tempfile.TemporaryDirectory(dir=sync.parent) as tmp:
            updated = Path(tmp) / sync.name
            updated.write_bytes(gzip.compress(content))
            updated.replace(sync)


def run_container(command):
    interrupted = None

    def cancel(sig, _frame):
        nonlocal interrupted
        interrupted = sig

    for sig in (signal.SIGHUP, signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, cancel)

    with tempfile.TemporaryDirectory(prefix="astex-latex-") as tmp:
        cidfile = Path(tmp) / "cid"
        name = "astex-latex-" + uuid.uuid4().hex
        if interrupted:
            return 128 + interrupted
        with subprocess.Popen(
            DOCKER + ["run", "--name", name, "--cidfile", cidfile] + command,
            stdin=subprocess.DEVNULL, start_new_session=True,
        ) as process:
            while True:
                try:
                    result = process.wait(timeout=0.1)
                    break
                except subprocess.TimeoutExpired:
                    # Wait until Docker has created the container before removing it.
                    if interrupted and cidfile.exists():
                        cid = cidfile.read_text().strip()
                        if re.fullmatch(r"[a-f0-9]{64}", cid):
                            subprocess.run(DOCKER + ["rm", "--force", cid],
                                           stdout=subprocess.DEVNULL, check=False)
            return 128 + interrupted if interrupted else result


def build(image, folder, root):
    if os.getuid() == 0:
        raise ValueError("run the recipe as a regular WSL user")
    if not re.fullmatch(r"(?:[a-z0-9][a-z0-9._/:\-]*@)?sha256:[a-f0-9]{64}", image):
        raise ValueError("specify a repository digest or full local image ID")
    if not folder.is_dir() or root.suffix.lower() != ".tex" or not root.is_file() or not root.is_relative_to(folder):
        raise ValueError("the root TeX file must be inside the open project folder")

    # Lock the directory inode. Different projects can build independently, and
    # opening the same folder using another path spelling shares the lock.
    descriptor = os.open(folder, os.O_RDONLY | os.O_DIRECTORY)
    try:
        try:
            fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print("LaTeX build: project already building", file=sys.stderr)
            return 75
        return compile_project(image, folder, root)
    finally:
        os.close(descriptor)


def compile_project(image, folder, root):
    try:
        info = subprocess.run(DOCKER + ["image", "inspect", "--format", "{{json .}}", image],
                              capture_output=True, text=True, timeout=15)
    except subprocess.TimeoutExpired as error:
        raise ValueError("local Docker Engine did not respond") from error
    if info.returncode:
        try:
            engine = subprocess.run(DOCKER + ["info", "--format", "{{.ServerVersion}}"],
                                    capture_output=True, text=True, timeout=5)
        except subprocess.TimeoutExpired as error:
            raise ValueError("local Docker Engine did not respond") from error
        if engine.returncode:
            raise ValueError("local Docker Engine is unavailable; check the service and socket access")
        raise ValueError("pinned image is unavailable locally; restore it before rebuilding")
    metadata = json.loads(info.stdout)
    if metadata["Config"].get("Volumes"):
        raise ValueError("the pinned image declares Docker volumes")
    image_id = metadata["Id"]
    if not re.fullmatch(r"sha256:[a-f0-9]{64}", image_id):
        raise ValueError("local Docker Engine returned an invalid image ID")
    cache = cache_directory(folder, image_id)

    output = root.parent / "build"
    if output.is_symlink() or (output.exists() and not output.is_dir()):
        raise ValueError("build must be a real directory next to the root TeX file")
    output.mkdir(exist_ok=True)
    cwd = CONTAINER_PROJECT / root.parent.relative_to(folder)
    sync = output / (root.stem + ".synctex.gz")
    if (output / (root.stem + ".pdf")).is_file() and not sync.is_file():
        # Do not reuse a dependency graph from a build that lost its SyncTeX.
        (output / (root.stem + ".fdb_latexmk")).unlink(missing_ok=True)

    args = []
    if not any((root.parent / rc).is_file() for rc in RC_NAMES):
        project_rc = next((rc for rc in RC_NAMES if (folder / rc).is_file()), None)
        args = ["-r", str(CONTAINER_PROJECT / project_rc)] if project_rc else ["-pdf"]
    args += ["-synctex=1", "-interaction=nonstopmode", "-halt-on-error", "-file-line-error",
             "-outdir=build", "./" + root.name]

    result = run_container([
        "--rm", "--pull=never", "--network", "none", "--read-only",
        "--label", "org.astex-next.role=latex-build",
        "--user", f"{os.getuid()}:{os.getgid()}",
        "--security-opt", "no-new-privileges", "--cap-drop", "ALL",
        "--tmpfs", "/tmp:rw,nosuid,nodev,mode=1777",
        "-e", "HOME=/tmp", "-e", "XDG_CACHE_HOME=/tmp/cache",
        "-e", "TEXMFVAR=/texlive-cache", "-e", "TEXMFCACHE=/texlive-cache",
        "-e", "LC_ALL=C.UTF-8",
        "--mount", bind_mount(folder, CONTAINER_PROJECT, readonly=True),
        "--mount", bind_mount(output, cwd / "build"),
        "--mount", bind_mount(cache, Path("/texlive-cache")),
        "-w", str(cwd), "--entrypoint", "latexmk", image_id, *args,
    ])
    if result:
        sync.unlink(missing_ok=True)
        print("LaTeX build: build did not complete. Any existing PDF may be stale.", file=sys.stderr)
    else:
        if sync.is_symlink():
            raise ValueError("SyncTeX output must be a regular file")
        try:
            rewrite_synctex(sync, cwd / "build")
        except (OSError, ValueError, EOFError, zlib.error):
            sync.unlink(missing_ok=True)
            raise
    return result


def main():
    if len(sys.argv) != 4:
        print("Usage: latex-build.py IMAGE@DIGEST_OR_IMAGE_ID PROJECT_FOLDER ROOT_TEX", file=sys.stderr)
        return 2
    try:
        image, project, document = sys.argv[1:]
        return build(image, local_path(project), local_path(document))
    except (OSError, ValueError, EOFError, zlib.error, subprocess.SubprocessError) as error:
        print(f"LaTeX build: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
