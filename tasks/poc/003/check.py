"""Backend, namespace, and offline Git checks for an active Task 003 session."""
import gzip
import os
import signal
import subprocess
import tempfile
import time

import lab
from build import DOCKER


def compiled_samples(bases):
    for base in bases:
        for engine in lab.ENGINES:
            folder = base / (lab.PAPER if engine == "pdflatex" else engine)
            root = folder / "doc/main.tex"
            output = root.parent / "build"
            cmd = lab.invoke(folder, root)
            elapsed = lab.compile_case(cmd)
            text = "".join(lab.read(*cmd, "--pdf-text").casefold().split())
            for marker in ("beta child marker.", "gamma marker.", "citation [1]",
                           "portable sample reference", "sample index entry"):
                assert "".join(marker.split()) in text, f"{base.name} {engine}: missing {marker}"
            log = (output / "main.log").read_text(errors="replace")
            assert "plot.png" in log
            fls = (output / "main.fls").read_text(errors="replace")
            assert "PWD /work/doc" in fls and "../plot.png" in fls
            synctex = gzip.decompress((output / "main.synctex.gz").read_bytes())
            inputs = [line.split(b":", 2)[2] for line in synctex.splitlines() if line.startswith(b"Input:")]
            assert all(any(p.endswith(part) for p in inputs)
                       for part in (b"parts/detail.tex", b"parts/other/detail.tex"))
            sample = "parts/日本語 (sample).tex"
            encoding = next(e for e in ("utf-8", "euc_jp", "shift_jis", "iso2022_jp")
                            if any(p.endswith(sample.encode(e)) for p in inputs))
            assert all((p.stat().st_uid, p.stat().st_gid) == (os.getuid(), os.getgid())
                       for p in output.iterdir())
            assert not (folder / "build").exists()
            print(base.name, engine, "PASS PDF, image, index, reference, paths, owner",
                  "Japanese text extraction=" + str("日本語の本文" in text),
                  "SyncTeX path=" + encoding, round(elapsed, 3), flush=True)


def lock_and_interrupt(base):
    folder = base / "lock"
    if not folder.exists():
        lab.fixture(folder, "pdflatex")
    root = folder / "doc/main.tex"
    rc = folder / "latexmkrc"
    original = rc.read_bytes()
    key = lab.json.loads(lab.SESSION.read_text())["id"]
    label = "label=org.astex-next.task=" + key
    cmd = ["python3", "-B", lab.HERE / "build.py", folder, root]
    rc.write_bytes(original + b"""
opendir(my $net, '/sys/class/net') or die "cannot inspect network";
my @interfaces = grep { $_ ne '.' && $_ ne '..' } readdir($net);
die "unexpected network" unless @interfaces == 1 && $interfaces[0] eq 'lo';
die "writable source" if open(my $source, '>', '/work/outside-probe');
open(my $probe, '>', 'build/ready') or die "build unavailable";
close($probe);
sleep 45;
""")
    ready = root.parent / "build/ready"
    ready.unlink(missing_ok=True)
    try:
        if base.name == "B":
            # A process handle returned by Start-Process scopes Kill to the
            # newly started Windows client. The unique session label scopes cleanup.
            assert not lab.read(*DOCKER, "ps", "-aq", "--filter", label)
            args = subprocess.list2cmdline(lab.invoke(folder, root)[1:]).replace("'", "''")
            marker = lab.win(ready).replace("'", "''")
            script = (
                "$ErrorActionPreference='Stop'; "
                f"$p=Start-Process -FilePath wsl.exe -ArgumentList '{args}' -PassThru -WindowStyle Hidden; "
                f"try {{ for($i=0; $i -lt 100 -and !(Test-Path -LiteralPath '{marker}'); $i++) "
                "{ Start-Sleep -Milliseconds 100 }; "
                f"if (!(Test-Path -LiteralPath '{marker}')) {{ throw 'probe did not start' }} "
                "} finally { if (!$p.HasExited) { $p.Kill(); $p.WaitForExit() } }"
            )
            try:
                lab.powershell(script)
                time.sleep(2)
                left = lab.read(*DOCKER, "ps", "-aq", "--filter", label).split()
                print("Windows forced client exit: matching containers at +2s", len(left), flush=True)
            finally:
                left = lab.read(*DOCKER, "ps", "-aq", "--filter", label).split()
                for cid in left:
                    bound = lab.read(*DOCKER, "inspect", "--format", "{{range .Mounts}}{{println .Source}}{{end}}", cid)
                    assert str(folder) in bound.splitlines()
                    lab.read(*DOCKER, "rm", "-f", cid)
                assert not lab.read(*DOCKER, "ps", "-aq", "--filter", label)
            return
        with subprocess.Popen(cmd, start_new_session=True, stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL) as process:
            try:
                deadline = time.monotonic() + 10
                while not ready.exists() and time.monotonic() < deadline and process.poll() is None:
                    time.sleep(.05)
                assert ready.exists(), "container did not reach isolation probe"
                second = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
                assert second.returncode == 75 and "already building" in second.stderr
            finally:
                if process.poll() is None:
                    process.send_signal(signal.SIGTERM)
                assert process.wait(timeout=50) == 143
            assert not lab.read(*DOCKER, "ps", "-aq", "--filter", label)
        assert not (folder / "outside-probe").exists()
        print("PASS read-only, loopback only, same-project lock, SIGTERM cleanup", flush=True)
    finally:
        rc.write_bytes(original)


def git_check(base):
    env = os.environ.copy()
    env["GIT_CONFIG_GLOBAL"] = "NUL" if base.name == "B" else "/dev/null"
    env["GIT_CONFIG_NOSYSTEM"] = "1"
    env["GIT_TERMINAL_PROMPT"] = "0"
    env["WSLENV"] = ":".join(filter(None, (env.get("WSLENV"),
                                          "GIT_CONFIG_GLOBAL:GIT_CONFIG_NOSYSTEM:GIT_TERMINAL_PROMPT")))
    with tempfile.TemporaryDirectory(prefix="git-", dir=base) as name:
        folder = lab.Path(name)
        path = lab.win(folder) if base.name == "B" else folder
        args = ["git.exe" if base.name == "B" else "git", "-C", path, "-c", "core.autocrlf=false"]
        def git(*cmd):
            return subprocess.check_output(args + list(cmd), env=env, text=True, timeout=10).strip()
        git("init", "--quiet", "--template=")
        (folder / "sample.tex").write_bytes(b"first\nsecond\n")
        git("add", "--", "sample.tex")
        assert git("status", "--porcelain") == "A  sample.tex"
        assert git("cat-file", "-s", ":sample.tex") == "13"
        (folder / "sample.tex").write_text("edited\n")
        assert git("status", "--porcelain") == "AM sample.tex"
        assert not git("remote")
        print(base.name, "PASS local Git init/add/status, staged LF, no remote", flush=True)


def unavailable_image(base):
    folder = base / lab.PAPER
    root = folder / "doc/main.tex"
    pdf = root.parent / "build/main.pdf"
    previous = pdf.read_bytes()
    original = lab.SESSION.read_bytes()
    config = lab.json.loads(original)
    config["image"] = "texlive/texlive@sha256:" + "0" * 64
    try:
        lab.SESSION.write_text(lab.json.dumps(config))
        failure = subprocess.run(lab.invoke(folder, root), capture_output=True, text=True, timeout=15)
        assert failure.returncode == 2 and "local engine or fixed image unavailable" in failure.stderr
        assert previous == pdf.read_bytes()
        print("PASS missing image fails locally, existing PDF retained", flush=True)
    finally:
        lab.SESSION.write_bytes(original)


if __name__ == "__main__":
    windows, bases = lab.session()
    compiled_samples(bases)
    lock_and_interrupt(bases[0])
    lock_and_interrupt(bases[1])
    for base in bases:
        git_check(base)
    unavailable_image(bases[1])
