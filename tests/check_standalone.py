"""Exercise the standalone recipe on isolated Windows NTFS fixtures under WSL2."""
import gzip
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile
import time

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "tasks/poc/003"))
import lab

WRAPPER = REPO / "bin/latex-build.py"
LABEL = "label=org.astex-next.role=latex-build"
PAUSE_RC = r"""
if (-f 'stop-test') {
    opendir(my $net, '/sys/class/net') or die "network probe";
    my @ifaces = grep { $_ ne '.' && $_ ne '..' } readdir($net);
    die "unexpected network interfaces" unless "@ifaces" eq "lo";
    die "source mount is writable" if open(my $outside, '>', 'outside-probe');
    open(my $ready, '>', 'build/stop-ready') or die "cannot write build directory";
    close($ready);
    sleep 45;
    open(my $done, '>', 'build/stop-done') or die "cannot finish stop probe";
    close($done);
}
"""


def invoke(image, project, root=None):
    root = root or project / "doc/main.tex"
    return ["wsl.exe", "--distribution", lab.DISTRO, "--exec", "/usr/bin/python3",
            WRAPPER, image, lab.win(project), lab.win(root)]


def docker_containers(folder):
    matches = []
    for cid in lab.read(*lab.DOCKER, "ps", "-aq", "--filter", LABEL).split():
        proc = subprocess.run([*lab.DOCKER, "inspect", "--format", "{{json .Mounts}}", cid],
                              capture_output=True, text=True, timeout=10)
        if proc.returncode == 0 and any(Path(m["Source"]).is_relative_to(folder)
                                        for m in json.loads(proc.stdout)):
            matches.append(cid)
    return matches


def wait_for(condition, seconds=10):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if condition():
            return
        time.sleep(.1)
    raise AssertionError("Timed out waiting for the isolated test resource")


def verify_pdf(image, project, engine, gui=False):
    output = project / "doc/build"
    assert (output / "main.pdf").read_bytes().startswith(b"%PDF-")
    log = (output / "main.log").read_text(errors="replace")
    expected = {"pdflatex": "pdftex", "lualatex": "luahbtex", "platex": "(preloaded format=platex",
                "uplatex": "(preloaded format=uplatex"}
    assert expected[engine] in log.splitlines()[0].lower()
    assert "plot.png" in log and (output / "main.bbl").is_file() and (output / "main.ind").is_file()
    data = gzip.decompress((output / "main.synctex.gz").read_bytes())
    assert b"../parts/other/detail.tex\n" in data and b":/work/" not in data
    sample = "日本語 (sample).tex"
    assert any(b"../parts/" + sample.encode(encoding) in data for encoding in ("utf-8", "euc_jp"))
    if gui:
        text = subprocess.check_output([
            *lab.DOCKER, "run", "--rm", "--pull=never", "--network", "none",
            "--mount", f"type=bind,source={output},target=/pdf,readonly",
            "--entrypoint", "gs", image, "-q", "-dSAFER", "-dBATCH", "-dNOPAUSE",
            "-sDEVICE=txtwrite", "-sOutputFile=-", "/pdf/rapid-save.pdf",
        ]).decode(errors="replace")
        assert "Latest edit marker." in text
    print(engine, "PDF, image, bibliography, index and SyncTeX paths OK", flush=True)


def interruption_and_parallel_build(image, projects):
    slow, other = projects["pdflatex"], projects["lualatex"]
    ready = slow / "doc/build/stop-ready"
    done = slow / "doc/build/stop-done"
    pause = slow / "doc/stop-test"
    pause.touch()
    try:
        with subprocess.Popen([sys.executable, "-B", WRAPPER, image, slow, slow / "doc/main.tex"],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) as proc:
            try:
                wait_for(ready.is_file)
                assert docker_containers(slow)
                conflict = subprocess.run(invoke(image, slow), capture_output=True, timeout=15)
                assert conflict.returncode == 75
                subprocess.run(invoke(image, other), check=True, stdout=subprocess.DEVNULL, timeout=75)
                assert proc.poll() is None and docker_containers(slow)
            finally:
                if proc.poll() is None:
                    proc.send_signal(signal.SIGTERM)
                assert proc.wait(timeout=15) == 128 + signal.SIGTERM
        assert not done.exists() and not docker_containers(slow)
        print("Network and write isolation, project lock, concurrent project, SIGTERM cleanup OK", flush=True)
    finally:
        pause.unlink(missing_ok=True)
        ready.unlink(missing_ok=True)


def launch_gui(windows, extension, image, project):
    code = Path(lab.read("wslpath", "-u", lab.powershell("$env:LOCALAPPDATA"))) / "Programs/Microsoft VS Code/Code.exe"
    data = windows / (project.name + "-profile")
    user = data / "User"
    user.mkdir(parents=True)
    settings = json.loads((REPO / "templates/vscode/latex-workshop.json").read_text())
    settings.update({"update.mode": "none", "extensions.autoCheckUpdates": False, "extensions.autoUpdate": False,
                     "telemetry.telemetryLevel": "off", "git.enabled": False, "window.restoreWindows": "none"})
    args = settings["latex-workshop.latex.tools"][0]["args"]
    args[1], args[4], args[5] = lab.DISTRO, str(WRAPPER), image
    (user / "settings.json").write_text(json.dumps(settings))
    env = {k: v for k, v in os.environ.items() if k not in {"ELECTRON_RUN_AS_NODE", "VSCODE_IPC_HOOK_CLI"}}
    env["WSLENV"] = ":".join(part for part in env.get("WSLENV", "").split(":")
                             if part.split("/")[0] in env)
    with (windows / (project.name + ".log")).open("wb") as log:
        proc = subprocess.run([
            code, "--new-window", "--skip-welcome", "--skip-release-notes", "--user-data-dir", lab.win(data),
            "--extensions-dir", lab.win(extension.parent), "--extensionDevelopmentPath=" + lab.win(extension),
            "--extensionTestsPath=" + lab.win(windows / "standalone_vscode.js"), lab.win(project),
        ], cwd=windows, env=env, stdin=subprocess.DEVNULL, stdout=log, stderr=log, timeout=220)
    report = windows / (project.name + ".json")
    if report.is_file():
        print(project.name, json.loads(report.read_text()), flush=True)
    proc.check_returncode()
    assert report.is_file()
    wait_for(lambda: not docker_containers(project))
    assert not (project / "doc/build/stop-done").exists()
    subprocess.run(invoke(image, project), check=True, stdout=subprocess.DEVNULL, timeout=75)
    print(project.name, "LaTeX Workshop stop left no container", flush=True)


def main(extension_version):
    images = lab.read(*lab.DOCKER, "image", "inspect", "texlive/texlive:latest",
                      "--format", "{{range .RepoDigests}}{{println .}}{{end}}").splitlines()
    image = next(ref for ref in images if ref.startswith("texlive/texlive@sha256:"))
    profile = Path(lab.read("wslpath", "-u", lab.powershell("$env:USERPROFILE")))
    source, = [p for p in (profile / ".vscode/extensions").glob("james-yu.latex-workshop-*")
               if json.loads((p / "package.json").read_text(encoding="utf-8"))["version"] == extension_version]
    assert not any(p.is_symlink() for p in source.rglob("*"))
    windows = Path(tempfile.mkdtemp(prefix="astex-next-dev-004-", dir=lab.temp_root()))
    try:
        projects = {engine: windows / (engine + " 文書") for engine in lab.ENGINES}
        for engine, project in projects.items():
            lab.fixture(project, engine, gui=True)
            with (project / "latexmkrc").open("a") as rc:
                rc.write("\n" + PAUSE_RC)
        interruption_and_parallel_build(image, projects)
        missing = subprocess.run(invoke("texlive/texlive@sha256:" + "0" * 64, projects["platex"]),
                                 capture_output=True, timeout=20)
        assert missing.returncode == 2 and b"local Docker Engine or pinned image is unavailable" in missing.stderr
        for engine in ("platex", "lualatex"):
            project = projects[engine]
            subprocess.run(invoke(image, project), check=True, stdout=subprocess.DEVNULL, timeout=75)
            verify_pdf(image, project, engine)
        extension = windows / "extensions" / source.name
        shutil.copytree(source, extension)
        shutil.copyfile(Path(__file__).with_name("standalone_vscode.js"), windows / "standalone_vscode.js")
        for engine in ("pdflatex", "uplatex"):
            launch_gui(windows, extension, image, projects[engine])
            verify_pdf(image, projects[engine], engine, gui=True)
    except BaseException:
        print("Private trial directory retained for diagnosis:", windows, file=sys.stderr)
        raise
    else:
        assert not docker_containers(windows)
        shutil.rmtree(windows)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) == 2 else "10.20.1")
