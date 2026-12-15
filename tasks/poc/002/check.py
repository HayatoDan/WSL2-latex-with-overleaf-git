"""Run the PoC with python3 and an already populated local Docker Engine."""
import argparse
import base64
from collections import defaultdict
import gzip
import math
import ntpath
import os
from pathlib import Path
import re
import shutil
import signal
import statistics
import subprocess
import tempfile
import time

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
PROJECTS = REPO / "projects" / "astex-next-task002"
DOCKER = ["docker", "--host", "unix:///var/run/docker.sock"]
ENGINES = {"pdflatex": "pdfTeX", "lualatex": "Lua", "platex": "pTeX", "uplatex": "upTeX"}


def run(argv, *, expected=0):
    start = time.monotonic()
    proc = subprocess.run(argv, capture_output=True, text=True, errors="replace", timeout=120)
    elapsed = time.monotonic() - start
    if proc.returncode != expected:
        output = (proc.stdout + proc.stderr).replace(str(REPO), "<worktree>")
        distro = os.getenv("WSL_DISTRO_NAME")
        if distro:
            output = output.replace(distro, "<distro>")
        output = re.sub(r"\b[0-9a-f]{64}\b", "<digest-or-id>", output)
        raise AssertionError(f"expected exit {expected}, got {proc.returncode}\n{output[-4500:]}")
    return proc, elapsed


def fixture(path, engine):
    shutil.copytree(HERE / "fixture", path)
    shutil.copyfile(REPO / "templates" / "latexmkrc" / engine, path / "latexmkrc")
    (path / "build").mkdir()
    return path / "main.tex"


def build_command(image, root, *args):
    return ["bash", str(HERE / "build.sh"), image, str(root), *args]


def pdf_text(image, root):
    proc, _ = run(build_command(image, root, "pdf-text"))
    return " ".join(proc.stdout.split())


def latex_times(proc):
    return tuple(float(re.search(rf"poc_{part}_seconds=([0-9.]+)", proc.stderr)[1])
                 for part in ("docker", "latexmk"))


def check_content(image, root, child_text):
    text = pdf_text(image, root)
    # Ghostscript may omit inter-word spaces, and plain.bst folds title case.
    normalized = "".join(text.casefold().split())
    for marker in (child_text, "Beta child content.", "A printed citation [1]",
                   "Portable Sample Reference", "Example Journal", "Sample index entry"):
        assert "".join(marker.casefold().split()) in normalized, f"missing PDF text: {marker}\n{text}"


def check_engines(image, base):
    for engine, banner in ENGINES.items():
        root = fixture(base / f"{engine} 日本語 (sample)", engine)
        out = root.parent / "build"
        first, elapsed = run(build_command(image, root))
        check_content(image, root, "Alpha child content.")
        log = (out / "main.log").read_text(errors="replace")
        assert banner in log.splitlines()[0], "unexpected TeX engine"
        assert "undefined citations" not in log
        assert (out / "main.bbl").stat().st_size and (out / "main.ind").stat().st_size
        pdf = out / "main.pdf"
        stamp = pdf.stat().st_mtime_ns
        proc, unchanged = run(build_command(image, root))
        assert "Nothing to do" in proc.stdout and pdf.stat().st_mtime_ns == stamp
        child = root.parent / "parts" / "detail.tex"
        child.write_text(child.read_text().replace("Alpha", "Updated"))
        changed, rebuild = run(build_command(image, root))
        check_content(image, root, "Updated child content.")
        assert "Alpha child content." not in pdf_text(image, root)
        assert all((p.stat().st_uid, p.stat().st_gid) == (os.getuid(), os.getgid())
                   for p in out.rglob("*"))
        # Publish only fixture-relative examples and fixed container paths.
        inputs = gzip.decompress((out / "main.synctex.gz").read_bytes()).decode(errors="replace")
        input_paths = [l.split(":", 2)[2] for l in inputs.splitlines() if l.startswith("Input:")]
        fls = (out / "main.fls").read_text(errors="replace").splitlines()
        for child_path in ("parts/detail.tex", "parts/other/detail.tex"):
            assert any(p.endswith(child_path) for p in input_paths)
        source_logs = [l.strip() for l in log.splitlines() if "parts/" in l]
        print(f"PASS {engine}: PDF content, citation, index, ownership, no-change and one-line rebuild "
              f"(first {elapsed:.3f}s)", flush=True)
        print(f"  single-cycle wrapper seconds (first/unchanged/one-line): "
              f"{elapsed:.3f}/{unchanged:.3f}/{rebuild:.3f}")
        print(f"  single-cycle latexmk seconds: "
              f"{latex_times(first)[1]:.3f}/{latex_times(proc)[1]:.3f}/{latex_times(changed)[1]:.3f}")
        print("  SyncTeX:", [p for p in input_paths if p.lstrip("./").startswith(("work/", "parts/"))
                             or p.endswith("/main.tex")])
        print("  FLS:", list(dict.fromkeys(l for l in fls if l.startswith("PWD ") or "parts/" in l)))
        print("  LOG:", source_logs[:4], flush=True)


def check_safety(image, base):
    root = fixture(base / "safety", "pdflatex")
    rc = root.with_name("latexmkrc")
    original = rc.read_text()
    outside = base / "outside.txt"
    outside.write_text("Synthetic sibling")
    # Execute assertions at rc load, under the same mount and user as latexmk.
    rc.write_text(original + r'''
open(my $bad, '>', 'forbidden.txt') and die "project writable";
-f '../outside.txt' and die "sibling file exposed";
-S '/var/run/docker.sock' and die "Docker socket exposed";
my @interfaces = glob('/sys/class/net/*');
scalar(@interfaces) == 1 && $interfaces[0] eq '/sys/class/net/lo' or die "unexpected network";
$ENV{HOME} eq '/tmp' or die "unexpected HOME";
-d $ENV{XDG_CACHE_HOME} or mkdir($ENV{XDG_CACHE_HOME}) or die "cache unavailable";
open(my $cache, '>', "$ENV{XDG_CACHE_HOME}/probe") or die "cache not writable";
close($cache);
open(my $ok, '>', 'build/probe') or die "build not writable";
close($ok);
''')
    run(build_command(image, root))
    assert not root.with_name("forbidden.txt").exists()
    assert root.with_name("build").joinpath("probe").is_file()
    missing, _ = run(build_command("texlive/texlive@sha256:" + "0" * 64, root), expected=2)
    assert "no pull attempted" in missing.stderr
    run(build_command(image, root, "ignored-argument"), expected=2)

    # Both an out-of-tree entry and a linked output path are refused.
    link = root.with_name("foreign.tex")
    link.symlink_to(HERE / "fixture" / "main.tex")
    denied, _ = run(build_command(image, link), expected=2)
    assert "inside a Task 002 fixture" in denied.stderr
    out = root.with_name("build")
    out.rename(root.with_name("output-held"))
    out.symlink_to(base, target_is_directory=True)
    run(build_command(image, root), expected=2)
    out.unlink()
    root.with_name("output-held").rename(out)
    assert outside.read_text() == "Synthetic sibling"
    print("PASS fixed-image absence, project read-only, writable build and ephemeral cache, mount boundary, loopback only", flush=True)

    # Make an actual TeX error propagate through docker run.
    rc.write_text(original)
    root.write_text("\\documentclass{article}\n\\begin{document}\n\\UndefinedPocControl\n\\end{document}\n")
    broken = subprocess.run(build_command(image, root), capture_output=True, text=True, timeout=120)
    assert broken.returncode != 0 and "Undefined control sequence" in broken.stdout
    print(f"PASS LaTeX failure exit={broken.returncode}, diagnostic propagated", flush=True)
    return root, broken.returncode


def check_interrupt(image, base):
    root = fixture(base / "interrupt", "pdflatex")
    rc = root.with_name("latexmkrc")
    rc.write_text(rc.read_text() + "\nprint qq(POC waiting\\n); sleep(30);\n")
    # Locate only this fixture's container. Inspect fields without printing host data.
    def containers():
        listing, _ = run(DOCKER + ["ps", "-aq", "--filter", "label=org.astex-next.task=002"])
        matches = []
        for cid in listing.stdout.split():
            result = subprocess.run(
                DOCKER + ["inspect", "--format", "{{range .Mounts}}{{println .Source}}{{end}}", cid],
                capture_output=True, text=True, timeout=10,
            )
            if str(root.parent) in result.stdout.splitlines():
                matches.append(cid)
        return matches

    for sig in (signal.SIGINT, signal.SIGTERM):
        with subprocess.Popen(build_command(image, root), start_new_session=True,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE) as proc:
            try:
                deadline = time.monotonic() + 10
                while not containers() and time.monotonic() < deadline and proc.poll() is None:
                    time.sleep(0.1)
                assert containers(), "test container did not start"
            finally:
                if proc.poll() is None:
                    proc.send_signal(sig)
                proc.communicate(timeout=40)
            assert proc.returncode == 128 + sig and not containers()
            print(f"PASS {sig.name}: exit {proc.returncode}, no matching container", flush=True)


def check_windows(image, base, broken, error_code):
    distro = os.environ["WSL_DISTRO_NAME"]
    launcher = ["wsl.exe", "--distribution", distro, "--exec"]
    root = fixture(base / "日本語 (Windows sample)", "pdflatex")
    for authority in ("wsl.localhost", "wsl$"):
        unc = "//" + authority + "/" + distro + str(root)
        proc, _ = run(launcher + build_command(image, unc.replace("/", "\\")))
        assert "Latexmk" in proc.stdout and "poc_latexmk_seconds=" in proc.stderr
        check_content(image, root, "Alpha child content.")
    fresh_failure = fixture(base / "Windows failure", "pdflatex")
    shutil.copyfile(broken, fresh_failure)
    proc, _ = run(launcher + build_command(image, fresh_failure), expected=error_code)
    assert "Undefined control sequence" in proc.stdout and "poc_latexmk_seconds=" in proc.stderr
    run(launcher + build_command(image, r"\\wsl.localhost\other-task002-distro\main.tex"), expected=2)
    windows, _ = run(["wslpath", "-w", str(root)])
    roundtrip, _ = run(["wslpath", "-u", windows.stdout.strip()])
    assert Path(roundtrip.stdout.strip()).resolve() == root
    # Verify the Windows process can read the generated PDF via UNC without
    # starting an editor or touching any of its settings.
    pdf = ntpath.join(ntpath.dirname(windows.stdout.strip()), "build", "main.pdf")
    ps_path = pdf.replace("'", "''")
    ps = ("$ErrorActionPreference = 'Stop'\n"
          f"$pdf = [IO.File]::OpenRead('{ps_path}')\n"
          "try { if ($pdf.ReadByte() -ne 37) { exit 1 } } finally { $pdf.Dispose() }")
    encoded = base64.b64encode(ps.encode("utf-16-le")).decode("ascii")
    run(["powershell.exe", "-NoProfile", "-NonInteractive", "-EncodedCommand", encoded])
    # Actual system-drive conversion, with the wrapper declining to mount it.
    proc, _ = run(launcher + build_command(image, r"C:\Windows\System32\not-a-fixture.tex"), expected=2)
    assert "root document does not exist" in proc.stderr or "inside a Task 002 fixture" in proc.stderr
    print("PASS wsl.exe explicit distro, both UNC forms, Japanese/space/parentheses, streams and failure exit", flush=True)
    print("PASS WSL/UNC round trip, Windows PDF read and system-drive path rejection; no drive-backed compilation",
          flush=True)
    return launcher


def benchmark(image, base, samples, launcher):
    durations = defaultdict(list)
    root = fixture(base / "benchmark", "pdflatex")
    out = root.with_name("build")
    child = root.parent / "parts" / "detail.tex"
    for i in range(samples + 1):
        if launcher:
            _, elapsed = run(launcher + ["/bin/true"])
            if i:
                durations["wsl.exe to true"].append(elapsed)
        proc, elapsed = run(build_command(image, root, "noop"))
        if i:
            durations["WSL noop wrapper"].append(elapsed)
            durations["docker run noop"].append(float(re.search(r"poc_docker_seconds=([0-9.]+)", proc.stderr)[1]))
        shutil.rmtree(out)
        out.mkdir()
        for phase in ("clean", "unchanged", "one-line"):
            if phase == "one-line":
                child.write_text("Benchmark line " + str(i) + ".\n\\index{Sample index entry}\n")
            proc, elapsed = run(build_command(image, root))
            if phase == "unchanged":
                assert "Nothing to do" in proc.stdout
            else:
                assert "applying rule 'pdflatex'" in proc.stdout
            if i:
                docker, latexmk = latex_times(proc)
                durations[f"{phase}: wrapper"].append(elapsed)
                durations[f"{phase}: docker run"].append(docker)
                durations[f"{phase}: latexmk"].append(latexmk)
    print("metric | n | median seconds | p95 seconds (nearest rank)")
    for metric, times in durations.items():
        p95 = sorted(times)[math.ceil(0.95 * len(times)) - 1]
        print(f"{metric} | {len(times)} | {statistics.median(times):.3f} | {p95:.3f}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image", help="locally available texlive/texlive@sha256 reference")
    parser.add_argument("--samples", type=int, default=20, help="measured cycles after a warmup")
    parser.add_argument("--windows", action="store_true", help="also exercise Windows WSL interop")
    options = parser.parse_args()
    if options.samples < 0:
        parser.error("--samples must be nonnegative")
    image = options.image
    if image is None:
        proc, _ = run(DOCKER + ["image", "inspect", "texlive/texlive:latest", "--format",
                               "{{range .RepoDigests}}{{println .}}{{end}}"])
        candidates = [s for s in proc.stdout.split() if s.startswith("texlive/texlive@sha256:")]
        assert len(candidates) == 1, "select a specific available digest with --image"
        image = candidates[0]
    assert PROJECTS.resolve() == PROJECTS
    PROJECTS.mkdir(parents=True, exist_ok=True)
    run(["git", "-C", str(REPO), "check-ignore", "--quiet", str(PROJECTS / "probe")])
    with tempfile.TemporaryDirectory(prefix="sample-", dir=PROJECTS) as temporary:
        base = Path(temporary)
        check_engines(image, base)
        broken, error_code = check_safety(image, base)
        check_interrupt(image, base)
        launcher = check_windows(image, base, broken, error_code) if options.windows else None
        if options.samples:
            benchmark(image, base, options.samples, launcher)


if __name__ == "__main__":
    main()
