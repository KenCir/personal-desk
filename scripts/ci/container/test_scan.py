import datetime as dt
import json
from pathlib import Path
import re
import unittest

from scan import VERSION, evaluate, validate_db


class AuditTests(unittest.TestCase):
    def setUp(self):
        self.report = {
            "SchemaVersion": 2,
            "Trivy": {"Version": VERSION},
            "Metadata": {
                "ImageID": "config",
                "ImageConfig": {"architecture": "arm64", "os": "linux"},
                "OS": {"Family": "debian"},
            },
            "Results": [
                {"Type": "debian", "Class": "os-pkgs", "Packages": [{"Name": "libc6"}]}
            ],
        }

    def evaluate(self, exceptions=()):
        return evaluate(self.report, "web", "arm64", "config", exceptions)

    def test_empty_inventory_or_wrong_platform_cannot_pass(self):
        self.assertEqual(self.evaluate(), [])
        self.report["Results"][0]["Vulnerabilities"] = {}
        with self.assertRaises(ValueError):
            self.evaluate()
        self.report["Results"][0]["Vulnerabilities"] = []
        self.report["Metadata"]["ImageConfig"]["architecture"] = "amd64"
        with self.assertRaises(ValueError):
            self.evaluate()
        self.report["Metadata"]["ImageConfig"]["architecture"] = "arm64"
        self.report["Results"][0]["Packages"] = []
        with self.assertRaises(ValueError):
            self.evaluate()

    def test_release_blocks_critical_and_fixable_high_with_exact_scoping(self):
        finding = {
            "VulnerabilityID": "CVE-2026-12345",
            "PkgName": "libc6",
            "InstalledVersion": "1",
            "Severity": "HIGH",
            "Status": "affected",
        }
        self.report["Results"][0]["Vulnerabilities"] = [finding]
        self.assertEqual(self.evaluate(), [])
        finding.update(Status="fixed", FixedVersion="2")
        self.assertTrue(self.evaluate())
        exception = {
            "cve": finding["VulnerabilityID"],
            "role": "worker",
            "installed": "1",
            "package": "libc6",
        }
        self.assertTrue(self.evaluate([exception]))
        self.assertEqual(self.evaluate([{**exception, "role": "web"}]), [])
        finding.update(Severity="CRITICAL", Status="affected", FixedVersion="")
        self.assertTrue(self.evaluate())

    def test_db_freshness(self):
        now = dt.datetime.now(dt.timezone.utc)
        validate_db({"Version": 2, "UpdatedAt": now.isoformat()}, now)
        for hours in (-49, 1):
            with self.assertRaises(ValueError):
                validate_db(
                    {
                        "Version": 2,
                        "UpdatedAt": (now + dt.timedelta(hours=hours)).isoformat(),
                    },
                    now,
                )

    def test_runtime_pins_match(self):
        node = Path(".node-version").read_text().strip()
        images = [
            Path(f"apps/{role}/Dockerfile").read_text().splitlines()[0]
            for role in ("web", "worker")
        ]
        self.assertEqual(images[0], images[1])
        self.assertRegex(
            images[0],
            rf"^FROM node:{re.escape(node)}-[\w-]+@sha256:[0-9a-f]{{64}} AS os-base$",
        )
        types = json.loads(Path("package.json").read_text())["devDependencies"][
            "@types/node"
        ]
        self.assertEqual(types.lstrip("^").split(".")[0], node.split(".")[0])
        postgres = Path("docker/postgres/Dockerfile").read_text().splitlines()[0]
        self.assertRegex(
            postgres, r"^FROM postgres:18\.\d+-alpine[\d.]+@sha256:[0-9a-f]{64} AS os-base$"
        )
        self.assertIn("build: ./docker/postgres", Path("compose.yaml").read_text())
        self.assertIn(
            "docker build -t desk-postgres:ci docker/postgres",
            Path(".github/workflows/ci.yml").read_text(),
        )
        self.assertIn(
            "ghcr.io/kencir/personal-desk-postgres:${RELEASE_TAG:?"
            "Set an immutable release identifier}@${POSTGRES_DIGEST:?Run release verification}",
            Path("compose.prod.yaml").read_text(),
        )
