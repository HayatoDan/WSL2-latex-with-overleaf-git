"""Compare disposable and reused TeX Live caches in isolated NTFS projects."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import statistics
import subprocess
import sys
import tempfile
import time

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "tasks/poc/003"))
import lab

SPEC = importlib.util.spec_from_file_location("latex_build", REPO / "bin/latex-build.py")
wrapper = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(wrapper)


def render_digest(image, pdf):
    command = lab.DOCKER + [
        "run", "--rm", "--pull=never", "--network", "none", "--read-only",
        "--user", f"{os.getuid()}:{os.getgid()}", "--tmpfs", "/tmp:rw,nosuid,nodev,mode=1777",
        "--mount", wrapper.bind_mount(pdf.parent, Path("/pdf"), readonly=True),
        "--entrypoint", "gs", image, "-q", "-dSAFER", "-dBATCH", "-dNOPAUSE",
        "-sDEVICE=ppmraw", "-r72", "-sOutputFile=-", "/pdf/" + pdf.name,
    ]
    digest = hashlib.sha256()
    with tempfile.TemporaryFile() as error_log:
        with subprocess.Popen(command, stdout=subprocess.PIPE, stderr=error_log) as proc:
            for chunk in iter(lambda: proc.stdout.read(1024 * 1024), b""):
                digest.update(chunk)
            code = proc.wait(timeout=20)
        error_log.seek(0)
        assert code == 0, error_log.read().decode(errors="replace")
    return digest.hexdigest()


def files_below(folder):
    return {str(p.relative_to(folder)): (p.stat().st_mtime_ns, hashlib.sha256(p.read_bytes()).hexdigest())
            for p in folder.rglob("*") if p.is_file()}


def measure(image, project, cache_base, private, label, iterations=3):
    root = project / "doc/main.tex"
    child = project / "doc/parts/detail.tex"
    original = child.read_bytes()
    output = root.parent / "build"
    records = []
    raster = []
    try:
        for mode in ("disposable", "persistent"):
            shutil.rmtree(output, ignore_errors=True)
            child.write_bytes(original)
            for revision in range(iterations + 1):
                if revision:
                    child.write_bytes(original + (f"\nCache revision {revision}.\\par\n").encode())
                cache_home = cache_base / mode
                if mode == "disposable":
                    cache_home = cache_home / str(revision)
                env = os.environ | {"XDG_CACHE_HOME": str(cache_home)}
                env["WSLENV"] = ":".join(
                    [part for part in env.get("WSLENV", "").split(":")
                     if part.split("/")[0] != "XDG_CACHE_HOME"] + ["XDG_CACHE_HOME/p"]
                )
                command = ["wsl.exe", "--distribution", lab.DISTRO, "--exec", "/usr/bin/python3",
                           str(REPO / "bin/latex-build.py"), image, lab.win(project), lab.win(root)]
                before = files_below(cache_home)
                started = time.monotonic()
                log_path = private / f"{label}-{mode}-{revision}.log"
                with log_path.open("wb") as log:
                    proc = subprocess.run(command, env=env, stdout=log, stderr=log, timeout=180)
                elapsed = round(time.monotonic() - started, 3)
                assert proc.returncode == 0, f"{label} {mode} {revision} failed"
                assert (output / "main.pdf").read_bytes().startswith(b"%PDF-")
                assert (output / "main.synctex.gz").is_file()
                after = files_below(cache_home)
                db_files = {p: stamp for p, stamp in after.items()
                            if "/names/" in p and "luaotfload-names" in p}
                old_db = {p: stamp for p, stamp in before.items()
                          if "/names/" in p and "luaotfload-names" in p}
                unchanged_db = bool(db_files) and old_db == db_files
                log_text = log_path.read_text(errors="replace")
                records.append({"mode": mode, "revision": revision, "seconds": elapsed,
                                "cacheFiles": len(after), "unchangedNamesDatabase": unchanged_db,
                                "databaseRegenerated": "Font names database not found" in log_text})
                raster.append(render_digest(image, output / "main.pdf"))
                print(label, mode, revision, elapsed, "seconds; cache files", len(after),
                      "unchanged DB", unchanged_db, flush=True)
        assert raster[:iterations + 1] == raster[iterations + 1:], f"{label}: rendered PDF differs"
        log = (output / "main.log").read_text(errors="replace")
        assert "Missing character:" not in log and "fontspec error" not in log.lower()
        if label == "lualatex":
            assert all(r["unchangedNamesDatabase"] for r in records
                       if r["mode"] == "persistent" and r["revision"]), "Font database was rewritten"
        print(label, "all rendered pages match for every revision", flush=True)
        return records
    finally:
        child.write_bytes(original)


def main():
    image = lab.read(*lab.DOCKER, "image", "inspect", "texlive/texlive:latest", "--format", "{{.Id}}")
    with tempfile.TemporaryDirectory(prefix="astex-cache-009-") as private_path:
        private = Path(private_path)
        windows = Path(tempfile.mkdtemp(prefix="astex-next-dev-cache-009-", dir=lab.temp_root()))
        try:
            all_results = {}
            for engine in lab.ENGINES:
                project = windows / engine
                lab.fixture(project, engine, gui=True)
                all_results[engine] = measure(image, project, private / "cache" / engine, private, engine)
            for engine, records in all_results.items():
                for mode in ("disposable", "persistent"):
                    series = [r for r in records if r["mode"] == mode]
                    print(engine, mode, "cold", series[0]["seconds"], "changed median",
                          statistics.median(r["seconds"] for r in series[1:]), flush=True)
            # Only anonymized measurements are emitted. Private trial files are temporary.
            print("RESULT_JSON=" + json.dumps(all_results), flush=True)
        finally:
            shutil.rmtree(windows)


if __name__ == "__main__":
    main()
