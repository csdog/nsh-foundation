"""Receipt guards for the isolated CLI binary and unchanged stock runtime."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from prepare_cli import ARCHIVE_SHA, PATCH_SHA, REVISION, binary_digest, verified_environment


class PrivateCLI(unittest.TestCase):
    def test_checks_both_binaries_and_original_runtime(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            stock = root / "distribution" / "bin" / "nsh"
            cli = root / "candidate" / "nsh"
            runtime = stock.parent.parent / "runtime"
            for path in (stock.parent, cli.parent, runtime):
                path.mkdir(parents=True, exist_ok=True)
            stock.write_bytes(b"stock CLI")
            cli.write_bytes(b"separate CLI")
            receipt = root / "direct-cli-build.json"
            proof = dict(source_revision=REVISION, archive_sha256=ARCHIVE_SHA, patch_sha256=PATCH_SHA,
                         exit=0, timed_out=False, cli=str(cli), cli_sha256=binary_digest(cli),
                         stock_cli=str(stock), stock_cli_sha256=binary_digest(stock), stock_runtime=str(runtime))
            receipt.write_text(json.dumps(proof))
            with patch("prepare_cli.stock_distribution", return_value=(stock, runtime)):
                self.assertEqual(verified_environment(receipt), (cli.parent, runtime))
                for change in (dict(cli=str(stock), cli_sha256=binary_digest(stock)),
                               dict(stock_runtime=str(root / "foreign")), dict(patch_sha256="incorrect"),
                               dict(timed_out=True)):
                    receipt.write_text(json.dumps(dict(proof, **change)))
                    with self.subTest(change=change), self.assertRaises(ValueError):
                        verified_environment(receipt)
                receipt.write_text(json.dumps(proof))
                cli.write_bytes(b"replaced CLI")
                with self.assertRaises(ValueError):
                    verified_environment(receipt)
