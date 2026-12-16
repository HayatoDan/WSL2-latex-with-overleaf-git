"""Prepare, exercise and dispose only the two Task 003 fixture trees."""
import argparse
import json
import math
import os
from pathlib import Path
import shutil
import statistics
import struct
import subprocess
import sys
import time
import uuid
import zlib

from build import DOCKER, STATE

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
SESSION = STATE / "session.json"
DISTRO = os.environ["WSL_DISTRO_NAME"]
PAPER = "文書 (sample)"
ENGINES = {
    "pdflatex": (r"\documentclass{article}\usepackage{graphicx,CJKutf8}", r"\begin{CJK*}{UTF8}{min}", r"\end{CJK*}"),
    "lualatex": (r"\documentclass{article}\usepackage{graphicx,luatexja}", "", ""),
    "platex": (r"\documentclass{jarticle}\usepackage[dvipdfmx]{graphicx}", "", ""),
    "uplatex": (r"\documentclass{ujarticle}\usepackage[dvipdfmx]{graphicx}", "", ""),
}


def read(*args):
    return subprocess.check_output(args, text=True, timeout=30).strip()


def win(path):
    return read("wslpath", "-w", str(path))


def powershell(script):
    return read("powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
                "[Console]::OutputEncoding=[Text.UTF8Encoding]::new($false); " + script)


def temp_root():
    path = powershell("[IO.Path]::GetTempPath()")
    return Path(read("wslpath", "-u", path)).resolve()


def image_png():
    # A small raster chart generated without external drawing packages.
    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))
    rows = b"".join(b"\0" + bytes(0 if abs(x - y * 2) < 3 else 235 for x in range(160)) for y in range(80))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">2I5B", 160, 80, 8, 0, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))


def fixture(folder, engine, gui=False):
    folder.mkdir()
    shutil.copyfile(REPO / "templates/latexmkrc" / engine, folder / "latexmkrc")
    if folder.name == "minimal":
        shutil.copyfile(HERE / "minimal.tex", folder / "main.tex")
        return
    doc = folder / "doc"
    (doc / "parts/other").mkdir(parents=True)
    (folder / "plot.png").write_bytes(image_png())
    template = (HERE / "paper.tex").read_text()
    for key, value in zip(("%ENGINE%", "%BEGIN%", "%END%"), ENGINES[engine]):
        template = template.replace(key, value)
    if gui:
        template = template.replace("First source marker.\n", "First source marker.\n\n")
    (doc / "main.tex").write_text(template)
    for name, body in [("detail", "Alpha child marker."), ("other/detail", "Beta child marker."),
                       ("日本語 (sample)", "日本語の本文。 Gamma marker.")]:
        parent = "../../" if "/" in name else "../"
        if gui:
            body += r"\par"  # Give each reverse-SyncTeX target its own PDF line.
        (doc / "parts" / (name + ".tex")).write_text(f"% !TeX root = {parent}main.tex\n{body}\n")
    shutil.copyfile(HERE.parent / "002/fixture/refs.bib", doc / "refs.bib")
    paragraph = ("The experiment compares two layouts using identical local data. "
                 "The sample includes a figure, citations and nested input files. ")
    for i in range(12):
        (doc / f"chapter{i}.tex").write_text(
            rf"\section{{Experiment {i}}}" + "\n" + (paragraph * 5 + "\n\n") * 4
            + r"\includegraphics[width=.2\linewidth]{../plot.png}" + "\n")
    (doc / "chapters.tex").write_text("".join(rf"\input{{chapter{i}}}" + "\n" for i in range(12)))


def prepare(extension_version):
    if STATE.resolve() != STATE or STATE.exists():
        sys.exit("Unsafe or existing session. Inspect it before preparing again.")
    read("git", "-C", REPO, "check-ignore", "--quiet", STATE / "probe")
    refs = read(*DOCKER, "image", "inspect", "texlive/texlive:latest", "--format", "{{join .RepoDigests \" \"}}")
    image, = [ref for ref in refs.split() if ref.startswith("texlive/texlive@sha256:")]
    assert "WSL2" in read(*DOCKER, "info", "--format", "{{.KernelVersion}}")
    profile = Path(read("wslpath", "-u", powershell("$env:USERPROFILE")))
    extensions = profile / ".vscode/extensions"
    candidates = [p for p in extensions.glob("james-yu.latex-workshop-*") if p.is_dir()]
    if extension_version:
        candidates = [p for p in candidates
                      if json.loads((p / "package.json").read_text(encoding="utf-8"))["version"] == extension_version]
    if len(candidates) != 1:
        sys.exit("Select one installed LaTeX Workshop with --extension-version.")
    src, = candidates
    assert not any(p.is_symlink() for p in src.rglob("*"))
    key = uuid.uuid4().hex
    temp = temp_root()
    windows = temp / ("astex-next-dev-003-" + key)
    STATE.mkdir(parents=True, mode=0o700)
    windows.mkdir()
    (windows / "owner").write_text(key)
    SESSION.write_text(json.dumps(dict(id=key, temp=str(temp), image=image)))
    for base in [STATE / "A", windows / "B"]:
        base.mkdir()
        fixture(base / "minimal", "pdflatex")
        for engine in ENGINES:
            fixture(base / (PAPER if engine == "pdflatex" else engine), engine)
    settings = json.loads((HERE / "settings.json").read_text())
    args = settings["latex-workshop.latex.tools"][0]["args"]
    args[1], args[4] = DISTRO, str(HERE / "build.py")
    user = windows / "data/User"
    user.mkdir(parents=True)
    (user / "settings.json").write_text(json.dumps(settings))
    shutil.copytree(src, windows / "extensions" / src.name)
    print("Prepared isolated A/B projects and local extension copy.")


def session():
    data = json.loads(SESSION.read_text())
    assert STATE.resolve() == STATE and uuid.UUID(hex=data["id"]).hex == data["id"]
    windows = temp_root() / ("astex-next-dev-003-" + data["id"])
    assert windows.resolve() == windows and (windows / "owner").read_text() == data["id"]
    return windows, [STATE / "A", windows / "B"]


def launch(windows, folder, test=False):
    code = Path(read("wslpath", "-u", powershell("$env:LOCALAPPDATA"))) / "Programs/Microsoft VS Code/Code.exe"
    args = [code, "--new-window", "--skip-welcome", "--skip-release-notes",
            "--user-data-dir", win(windows / "data"), "--extensions-dir", win(windows / "extensions")]
    env = os.environ.copy()
    inherited = {"ELECTRON_RUN_AS_NODE", "VSCODE_IPC_HOOK_CLI"}
    for name in inherited:
        env.pop(name, None)
    env["WSLENV"] = ":".join(part for part in env.get("WSLENV", "").split(":")
                             if part.split("/")[0] not in inherited)
    if test:
        shutil.copyfile(HERE / "integration.js", windows / "integration.js")
        side = folder.parent.name
        (windows / "integration-config.json").write_text(json.dumps(dict(side=side)))
        (windows / f"integration-result-{side}.json").unlink(missing_ok=True)
        ext, = (windows / "extensions").glob("james-yu.latex-workshop-*")
        args.extend(["--extensionDevelopmentPath=" + win(ext),
                     "--extensionTestsPath=" + win(windows / "integration.js")])
    if test:
        with (windows / f"launch-{side}.log").open("wb") as log:
            result = subprocess.run([*args, win(folder)], cwd=windows, stdin=subprocess.DEVNULL,
                                    stdout=log, stderr=log, timeout=120, env=env)
        print("VS Code test exit:", result.returncode)
        report = windows / f"integration-result-{side}.json"
        if report.exists():
            print(report.read_text())
        else:
            sys.exit("VS Code test runner did not produce a report. Inspect the private launch log.")
        if result.returncode:
            sys.exit(result.returncode)
    else:
        subprocess.run([*args, win(folder)], cwd=windows, check=True, env=env)


def clean(windows):
    key = json.loads(SESSION.read_text())["id"]
    if read(*DOCKER, "ps", "-aq", "--filter", "label=org.astex-next.task=" + key):
        sys.exit("A Task 003 build is still running.")
    if powershell(f"@(Get-CimInstance Win32_Process -Filter \"Name='Code.exe'\" | Where-Object {{$_.CommandLine -like '*{key}*'}}).Count") != "0":
        sys.exit("Close the isolated VS Code windows first.")
    shutil.rmtree(windows)
    shutil.rmtree(STATE)


def invoke(folder, root):
    return ["wsl.exe", "--distribution", DISTRO, "--exec", "/usr/bin/python3",
            str(HERE / "build.py"), win(folder).replace("\\", "/"), win(root)]


def compile_case(cmd):
    start = time.monotonic()
    result = subprocess.run(cmd, capture_output=True, text=True, errors="replace", timeout=120)
    if result.returncode:
        for line in (result.stdout + result.stderr).splitlines():
            if line.startswith(("!", "./", "Task 003:", "Latexmk:", "docker:")):
                print(line[:180].replace(str(REPO), "<worktree>"))
        raise RuntimeError("build exit " + str(result.returncode))
    return time.monotonic() - start


def measure(bases, n, workload):
    for name in (("minimal", PAPER) if workload == "both" else ("minimal" if workload == "minimal" else PAPER,)):
        stats = {}
        for i in range(n + 1):
            for base in (bases if i % 2 == 0 else reversed(bases)):
                folder = base / name
                doc = folder if name == "minimal" else folder / "doc"
                root = doc / "main.tex"
                edited = root if name == "minimal" else doc / "parts/detail.tex"
                cmd = invoke(folder, root)
                out = doc / "build"
                if out.exists():
                    shutil.rmtree(out)
                for phase in ("clean", "unchanged", "one-line"):
                    pdf = out / "main.pdf"
                    if phase == "one-line":
                        lines = edited.read_text().splitlines()
                        lines[2 if name == "minimal" else 1] = f"Alpha child marker {i}."
                        edited.write_text("\n".join(lines) + "\n")
                    elapsed = compile_case(cmd)
                    assert pdf.read_bytes().startswith(b"%PDF-")
                    if phase != "clean":
                        assert (pdf.stat().st_mtime_ns == stamp) == (phase == "unchanged")
                    stamp = pdf.stat().st_mtime_ns
                    if i:
                        stats.setdefault((base.name, phase), []).append(elapsed)
            if i % 5 == 0:
                print(name, "cycle", i, flush=True)
        for key, values in stats.items():
            print(name, *key, len(values), round(statistics.median(values), 3),
                  round(sorted(values)[math.ceil(.95 * n) - 1], 3), flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["prepare", "open", "clean", "measure", "test"])
    parser.add_argument("--side", choices=["A", "B"], default="B")
    parser.add_argument("--samples", type=int, default=20)
    parser.add_argument("--workload", choices=["both", "minimal", "paper"], default="both")
    parser.add_argument("--extension-version", help="installed LaTeX Workshop version to copy during prepare")
    options = parser.parse_args()
    if options.action == "prepare":
        prepare(options.extension_version)
        return
    windows, bases = session()
    if options.action == "clean":
        clean(windows)
    elif options.action == "measure":
        if options.samples < 1:
            parser.error("--samples must be positive")
        measure(bases, options.samples, options.workload)
    else:
        folder = bases[options.side == "B"] / "Editor 日本語 (sample)"
        if not folder.exists():
            fixture(folder, "pdflatex", gui=True)
        launch(windows, folder, options.action == "test")


if __name__ == "__main__":
    main()
