import csv
import gzip
import importlib.util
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
