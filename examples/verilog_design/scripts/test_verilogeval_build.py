"""Check local ARCA configuration and artifact verification without network access."""

import hashlib
import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

import arca
import prepare_verilogeval_build as build


class BuildTest(unittest.TestCase):
    def test_unconfigured_template_stops_before_loading_credentials(self):
        config = Path(arca.__file__).resolve().parents[1] / "containers/arca-verilogeval.json"
        args = ["arca", "--config", str(config), "request", "GET", "/arca/status"]
        with (
            patch("sys.argv", args),
            redirect_stderr(io.StringIO()) as error,
            self.assertRaises(SystemExit),
        ):
            arca.main()
        self.assertIn("Missing tenant", error.getvalue())

    def test_cached_and_downloaded_artifacts_share_digest_check(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "context"
            mirror = "https://mirror.example/"
            digest = hashlib.sha256(b"expected").hexdigest()
            artifact = build.Artifact("sample", digest)
            args = ["prepare", "--output", str(target), "--cache", tmp, "--base-url", mirror]
            with (
                patch("sys.argv", args),
                patch.object(build, "ARTIFACTS", [artifact]),
                patch("urllib.request.build_opener") as opener,
                redirect_stdout(io.StringIO()),
            ):
                opener.return_value.open.return_value = io.BytesIO(b"expected")
                build.main()
                opener.return_value.open.assert_called_once_with(
                    mirror + artifact.name, timeout=180
                )
                self.assertEqual((target / "arca/sample").read_bytes(), b"expected")
                receipt = (target / "arca-inputs.json").read_text()
                self.assertEqual(json.loads(receipt)[0]["sha256"], digest)
                self.assertNotIn(mirror, receipt)

                (root / "sample").write_bytes(b"incorrect")
                args[2] = str(root / "another-context")
                with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
                    build.main()
                self.assertEqual(opener.return_value.open.call_count, 1)
