import csv
import gzip
import importlib.util
import json
from pathlib import Path
import re
import subprocess
import tempfile
import unittest
from unittest.mock import patch

SPEC = importlib.util.spec_from_file_location(
    "latex_build", Path(__file__).resolve().parents[1] / "bin/latex-build.py"
)
wrapper = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(wrapper)


class LatexBuildTests(unittest.TestCase):
    def test_mount_escapes_commas(self):
        mount = wrapper.bind_mount(Path("/mnt/c/paper, second"), Path("/work"), readonly=True)
        self.assertEqual(next(csv.reader([mount])),
                         ["type=bind", "source=/mnt/c/paper, second", "target=/work",
                          "bind-recursive=disabled", "readonly"])

    def test_image_must_be_pinned_before_docker_is_called(self):
        with patch.object(wrapper.os, "getuid", return_value=1000), patch.object(wrapper, "compile_project") as compile:
            with self.assertRaisesRegex(ValueError, "repository digest"):
                wrapper.build("texlive/texlive:latest", Path("/some/project"), Path("/some/project/main.tex"))
        compile.assert_not_called()

    def test_docker_failure_distinguishes_engine_from_image(self):
        for engine_status, expected in ((1, "Docker Engine is unavailable"), (0, "pinned image is unavailable")):
            results = [subprocess.CompletedProcess([], 1), subprocess.CompletedProcess([], engine_status)]
            with self.subTest(engine_status=engine_status), patch.object(wrapper.subprocess, "run", side_effect=results):
                with self.assertRaisesRegex(ValueError, expected):
                    wrapper.compile_project("sha256:" + "0" * 64, Path("/project"), Path("/project/main.tex"))

    def test_document_must_be_inside_open_folder(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(wrapper.os, "getuid", return_value=1000):
            folder = Path(tmp) / "project"
            folder.mkdir()
            root = Path(tmp) / "outside.tex"
            root.touch()
            with self.assertRaisesRegex(ValueError, "inside"):
                wrapper.build("texlive/texlive@sha256:" + "0" * 64, folder, root)

    def test_cache_is_scoped_by_project_and_image(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(wrapper.os.environ, {"XDG_CACHE_HOME": tmp}):
            a = wrapper.cache_directory(Path("/project-a"), "sha256:" + "1" * 64)
            self.assertEqual(a, wrapper.cache_directory(Path("/project-a"), "sha256:" + "1" * 64))
            self.assertNotEqual(a, wrapper.cache_directory(Path("/project-b"), "sha256:" + "1" * 64))
            self.assertNotEqual(a, wrapper.cache_directory(Path("/project-a"), "sha256:" + "2" * 64))
            self.assertEqual(a.stat().st_mode & 0o777, 0o700)

    def test_reject_cache_on_windows_filesystem(self):
        mounts = "1 0 0:1 / / rw - ext4 device rw\n2 1 0:2 / /mnt/c rw - 9p drvfs rw\n"
        with patch.dict(wrapper.os.environ, {"XDG_CACHE_HOME": "/mnt/c/cache"}), \
                patch.object(Path, "read_text", return_value=mounts):
            with self.assertRaisesRegex(ValueError, "Linux filesystem"):
                wrapper.cache_directory(Path("/project"), "sha256:" + "1" * 64)

    def test_reject_cache_inside_project(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(wrapper.os.environ, {"XDG_CACHE_HOME": tmp}):
            with self.assertRaisesRegex(ValueError, "outside the project"):
                wrapper.cache_directory(Path(tmp), "sha256:" + "1" * 64)

    def test_run_uses_resolved_id_and_only_texlive_cache_is_persistent(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            root = folder / "main.tex"
            root.touch()
            image_id = "sha256:" + "a" * 64
            metadata = {"Id": image_id, "Config": {"Volumes": None}}
            inspected = subprocess.CompletedProcess([], 0, json.dumps(metadata))
            with patch.object(wrapper.subprocess, "run", return_value=inspected), \
                    patch.object(wrapper, "cache_directory", return_value=Path("/linux/cache")) as cache, \
                    patch.object(wrapper, "run_container", return_value=0) as run:
                self.assertEqual(wrapper.compile_project("repository@sha256:" + "1" * 64, folder, root), 0)
            cache.assert_called_once_with(folder, image_id)
            args = run.call_args.args[0]
            self.assertIn(image_id, args)
            self.assertIn("TEXMFVAR=/texlive-cache", args)
            self.assertIn("TEXMFCACHE=/texlive-cache", args)
            self.assertIn("HOME=/tmp", args)
            self.assertIn("--pull=never", args)
            self.assertEqual(args[args.index("--network") + 1], "none")
            self.assertIn(wrapper.bind_mount(folder, Path("/work"), readonly=True), args)
            self.assertIn(wrapper.bind_mount(Path("/linux/cache"), Path("/texlive-cache")), args)

    def test_synctex_preserves_native_filename_bytes_and_anchor_offsets(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "main.synctex.gz"
            for encoding in ("utf-8", "euc_jp"):
                with self.subTest(encoding=encoding):
                    name = "日本語 (sample).tex".encode(encoding)
                    first = (b"SyncTeX Version:1\nInput:1:/work/doc/./parts/" + name
                             + b"\nInput:2:/usr/local/texlive/style.sty\n")
                    second = b"!%d\n{1\nInput:3:/work/plot.png\n" % len(first)
                    target.write_bytes(gzip.compress(first + second + b"!%d\n}1\n" % len(second)))
                    wrapper.rewrite_synctex(target, Path("/work/doc/build"))
                    updated = gzip.decompress(target.read_bytes())
                    self.assertIn(b"Input:1:../parts/" + name + b"\n", updated)
                    self.assertIn(b"Input:2:/usr/local/texlive/style.sty\n", updated)
                    self.assertIn(b"Input:3:../../plot.png\n", updated)
                    previous = 0
                    for anchor in re.finditer(rb"(?m)^!(\d+)$", updated):
                        self.assertEqual(anchor.start() - previous, int(anchor[1]))
                        previous = anchor.start()
                    before = target.read_bytes()
                    wrapper.rewrite_synctex(target, Path("/work/doc/build"))
                    self.assertEqual(target.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
