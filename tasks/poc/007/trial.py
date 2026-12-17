"""Prepare migrated synthetic projects and exercise the Windows writing workflow."""
import base64
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
sys.path.insert(0, str(REPO / "tests"))
from check_standalone import docker_containers, lab

LOCAL_ENV = os.environ | {"GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1",
                          "GIT_TERMINAL_PROMPT": "0", "GCM_INTERACTIVE": "never"}
WINDOWS_ENV = {key: value for key, value in LOCAL_ENV.items()
               if key not in {"ELECTRON_RUN_AS_NODE", "VSCODE_IPC_HOOK_CLI"}}
WINDOWS_ENV["GIT_CONFIG_GLOBAL"] = "NUL"
WINDOWS_ENV["WSLENV"] = ":".join(
    [part for part in WINDOWS_ENV.get("WSLENV", "").split(":") if part.split("/")[0] in WINDOWS_ENV]
    + ["GIT_CONFIG_GLOBAL", "GIT_CONFIG_NOSYSTEM", "GIT_TERMINAL_PROMPT", "GCM_INTERACTIVE"]
)


def git(folder, *args, windows=False):
    return subprocess.check_output([
        "git.exe" if windows else "git", "-C", lab.win(folder) if windows else folder,
        "-c", "user.name=Task 007 Fixture", "-c", "user.email=fixture@example.invalid", *args,
    ], env=WINDOWS_ENV if windows else LOCAL_ENV, timeout=20)


def prepare(windows):
    with tempfile.TemporaryDirectory(prefix="astex-task007-source-") as source:
        source = Path(source)
        shutil.copytree(HERE / "fixture", source, dirs_exist_ok=True)
        for template, name in [("latexmkrc/uplatex", "latexmkrc"), ("AGENTS.md", "AGENTS.md"),
                               ("gitignore/latex.gitignore", ".gitignore")]:
            shutil.copyfile(REPO / "templates" / template, source / name)
        dev = source / ".devcontainer"
        dev.mkdir()
        (dev / "devcontainer.json").write_text('{"name":"Synthetic legacy project"}\n')
        vscode = source / ".vscode"
        vscode.mkdir()
        settings = vscode / "settings.json"
        legacy = {"editor.tabSize": 3, "latex-workshop.latex.recipes": [{"name": "legacy", "tools": ["legacy"]}],
                  "latex-workshop.latex.tools": [{"name": "legacy", "command": "latexmk"}]}
        settings.write_text(json.dumps(legacy))
        git(source, "init", "-q", "--template=", "--initial-branch=trial")
        git(source, "add", ".")
        git(source, "commit", "-qm", "Synthetic legacy project")
        projects = [windows / "Task 007 Automated", windows / "Task 007 Codex 試験"]
        for project in projects:
            subprocess.run(["cp", "-R", "--preserve=timestamps", "--", source, project], check=True)
            git(project, "config", "--local", "core.filemode", "false", windows=True)
            git(project, "config", "--local", "core.ignoreCase", "true", windows=True)
            assert git(project, "rev-parse", "HEAD", windows=True) == git(source, "rev-parse", "HEAD")
            assert git(project, "status", "--porcelain", windows=True) == b""
            (project / ".vscode/settings.json").write_text('{"editor.tabSize": 3}\n')
        return projects


def code_args(windows, image, version):
    profile = Path(lab.read("wslpath", "-u", lab.powershell("$env:USERPROFILE")))
    source, = [p for p in (profile / ".vscode/extensions").glob("james-yu.latex-workshop-*")
               if json.loads((p / "package.json").read_text(encoding="utf-8"))["version"] == version]
    extensions = windows / "extensions"
    extensions.mkdir()
    source_path, destination = (lab.win(path).replace("'", "''") for path in (source, extensions))
    copy = (f"$ErrorActionPreference='Stop'; $ProgressPreference='SilentlyContinue'; "
            f"Copy-Item -LiteralPath '{source_path}' -Destination '{destination}' -Recurse")
    subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-EncodedCommand",
                    base64.b64encode(copy.encode("utf-16-le")).decode()], check=True, timeout=55)
    data = windows / "data"
    user = data / "User"
    user.mkdir(parents=True)
    settings = json.loads((REPO / "templates/vscode/latex-workshop.json").read_text())
    settings.update({"update.mode": "none", "extensions.autoCheckUpdates": False, "extensions.autoUpdate": "off",
                     "telemetry.telemetryLevel": "off", "git.autofetch": False, "window.restoreWindows": "none"})
    tool = settings["latex-workshop.latex.tools"][0]["args"]
    tool[1], tool[4], tool[5] = lab.DISTRO, str(REPO / "bin/latex-build.py"), image
    (user / "settings.json").write_text(json.dumps(settings, indent=4) + "\n")
    code = Path(lab.read("wslpath", "-u", lab.powershell("$env:LOCALAPPDATA"))) / "Programs/Microsoft VS Code/Code.exe"
    return [code, "--new-window", "--skip-welcome", "--skip-release-notes",
            "--user-data-dir", lab.win(data), "--extensions-dir", lab.win(extensions)], extensions / source.name


def verify(windows, args, extension, image, project):
    shutil.copyfile(REPO / "tests/standalone_vscode.js", windows / "standalone_vscode.js")
    runner = windows / "integration.js"
    runner.write_text("exports.run = () => require('./standalone_vscode').run({ checkStop: false })\n")
    with (windows / "launch.log").open("wb") as log:
        process = subprocess.run(args + ["--extensionDevelopmentPath=" + lab.win(extension),
                                         "--extensionTestsPath=" + lab.win(runner), lab.win(project)],
                                 env=WINDOWS_ENV, cwd=windows, stdout=log, stderr=log, timeout=180)
    report = windows / (project.name + ".json")
    if report.is_file():
        print(json.loads(report.read_text()), flush=True)
    process.check_returncode()
    assert report.is_file()
    output = project / "doc/build"
    log = (output / "main.log").read_text(errors="replace")
    assert "(preloaded format=uplatex" in log.splitlines()[0].lower()
    text = subprocess.check_output([
        *lab.DOCKER, "run", "--rm", "--pull=never", "--network", "none",
        "--mount", f"type=bind,source={output},target=/pdf,readonly",
        "--entrypoint", "gs", image, "-q", "-dSAFER", "-dBATCH", "-dNOPAUSE",
        "-sDEVICE=txtwrite", "-sOutputFile=-", "/pdf/main.pdf",
    ]).decode(errors="replace")
    assert "Latesteditmarker." in "".join(text.split())
    status = git(project, "status", "--porcelain", windows=True)
    assert b"doc/parts/detail.tex" in status and b"build/" not in status
    git(project, "add", "--", ".vscode/settings.json", "doc/parts/detail.tex", windows=True)
    git(project, "commit", "-qm", "Verify migrated writing workflow", windows=True)
    assert git(project, "status", "--porcelain", windows=True) == b""
    assert not docker_containers(project)
    print("upLaTeX PDF text, Windows Git change and local commit confirmed", flush=True)


def main():
    version = sys.argv[1] if len(sys.argv) > 1 else "10.20.1"
    image = next(ref for ref in lab.read(*lab.DOCKER, "image", "inspect", "texlive/texlive:latest",
                                       "--format", "{{range .RepoDigests}}{{println .}}{{end}}").splitlines()
                 if ref.startswith("texlive/texlive@sha256:"))
    windows = Path(tempfile.mkdtemp(prefix="astex-next-dev-007-", dir=lab.temp_root()))
    automated, manual = prepare(windows)
    args, extension = code_args(windows, image, version)
    print("Manual project:", lab.win(manual), flush=True)
    print("Isolated user settings:", lab.win(windows / "data/User/settings.json"), flush=True)
    try:
        verify(windows, args, extension, image, automated)
    finally:
        with (windows / "manual.log").open("wb") as log:
            subprocess.Popen(args + [lab.win(manual)], env=WINDOWS_ENV, cwd=windows,
                             stdout=log, stderr=log, start_new_session=True)


if __name__ == "__main__":
    main()
