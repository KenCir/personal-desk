"""Scan one architecture, using only the four images named by the lifecycle or release job."""

import argparse
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

ROLES = {"web", "worker", "maintenance", "postgres"}
DIGEST = r"sha256:[0-9a-f]{64}"
VERSION = "0.77.0"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def output(*args):
    return subprocess.check_output(args, text=True).strip()


def raw_manifest(ref):
    raw = subprocess.check_output(
        ["docker", "buildx", "imagetools", "inspect", "--raw", ref]
    )
    require(
        ref.endswith("@sha256:" + hashlib.sha256(raw).hexdigest()),
        "manifest digest mismatch",
    )
    return json.loads(raw)


def resolve_remote(ref, arch):
    require(
        re.fullmatch(DIGEST, ref.split("@")[-1]), "registry reference must be pinned"
    )
    manifest = raw_manifest(ref)
    if "manifests" in manifest:
        children = [
            m["digest"]
            for m in manifest["manifests"]
            if m["platform"]["architecture"] == arch and m["platform"]["os"] == "linux"
        ]
        require(
            len(children) == 1 and re.fullmatch(DIGEST, children[0]),
            "missing platform digest",
        )
        ref = ref.split("@")[0] + "@" + children[0]
        manifest = raw_manifest(ref)
    return ref, manifest["config"]["digest"]


def validate_db(db, now):
    updated = dt.datetime.fromisoformat(db["UpdatedAt"].replace("Z", "+00:00"))
    require(
        db["Version"] == 2
        and dt.timedelta() <= now - updated <= dt.timedelta(hours=48),
        "missing, stale or future Trivy database",
    )


def read_exceptions(today):
    entries = json.loads(Path(".github/container-audit-exceptions.json").read_text())
    require(isinstance(entries, list), "invalid exception list")
    for e in entries:
        require(
            re.fullmatch(r"CVE-\d{4}-\d{4,}", e["cve"])
            and e["role"] in ROLES
            and all(e[k].strip() for k in ("package", "installed", "reason"))
            and re.fullmatch(
                r"https://(?:security-tracker\.debian\.org/tracker/|security\.alpinelinux\.org/vuln/)"
                + e["cve"],
                e["source"],
            )
            and dt.date.fromisoformat(e["expires"]) >= today,
            "invalid or expired OS exception",
        )
    return entries


def evaluate(report, role, arch, image_id, exceptions):
    meta = report["Metadata"]
    family = "alpine" if role == "postgres" else "debian"
    require(
        report["SchemaVersion"] == 2
        and report["Trivy"]["Version"] == VERSION
        and meta["ImageID"] == image_id
        and meta["ImageConfig"]["architecture"] == arch
        and meta["ImageConfig"]["os"] == "linux"
        and meta["OS"]["Family"] == family
        and not meta["OS"].get("EOSL"),
        "wrong image, scanner or unsupported OS",
    )
    results = report["Results"]
    require(
        len(results) == 1
        and results[0]["Class"] == "os-pkgs"
        and results[0]["Type"] == family
        and isinstance(results[0]["Packages"], list)
        and results[0]["Packages"],
        "missing OS package inventory",
    )
    blocked = []
    findings = results[0].get("Vulnerabilities", [])
    require(isinstance(findings, list), "invalid vulnerability list")
    for v in findings:
        severity = v["Severity"]
        require(
            severity in ("CRITICAL", "HIGH", "MEDIUM", "LOW", "UNKNOWN")
            and all(
                v[k]
                for k in ("VulnerabilityID", "PkgName", "InstalledVersion", "Status")
            ),
            "incomplete OS finding",
        )
        if severity == "CRITICAL" or (
            severity == "HIGH" and (v.get("FixedVersion") or v["Status"] == "fixed")
        ):
            if not any(
                e["role"] == role
                and e["cve"] == v["VulnerabilityID"]
                and e["package"] == v["PkgName"]
                and e["installed"] == v["InstalledVersion"]
                for e in exceptions
            ):
                blocked.append([v["VulnerabilityID"], v["PkgName"]])
    return blocked


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("arch", choices=["amd64", "arm64"])
    parser.add_argument("images", type=Path)
    parser.add_argument(
        "--release-revision", help="Require registry digests and OCI release labels"
    )
    args = parser.parse_args()
    refs = json.loads(args.images.read_text())
    require(set(refs) == ROLES, "expected all four roles")
    out = Path("test-results/container-scan") / args.arch
    out.mkdir(parents=True, exist_ok=True)
    cache = Path(
        os.environ.get("TRIVY_CACHE_DIR", Path("test-results/trivy-cache"))
    ).resolve()
    subprocess.run(
        ["trivy", "image", "--cache-dir", cache, "--download-db-only"], check=True
    )
    db = json.loads((cache / "db/metadata.json").read_text())
    now = dt.datetime.now(dt.timezone.utc)
    validate_db(db, now)
    exceptions = read_exceptions(now.date())
    summary = {
        "architecture": args.arch,
        "scanner": VERSION,
        "database": db,
        "images": {},
    }
    failures = []
    for role, ref in refs.items():
        config_digest = None
        if role == "postgres" or args.release_revision or "@" in ref:
            ref, config_digest = resolve_remote(ref, args.arch)
            subprocess.run(
                ["docker", "pull", "--platform", "linux/" + args.arch, ref], check=True
            )
        image = json.loads(output("docker", "image", "inspect", ref))[0]
        require(
            image["Architecture"] == args.arch
            and image["Os"] == "linux"
            and (config_digest is None or image["Id"] == config_digest),
            "wrong platform or config",
        )
        if args.release_revision and role != "postgres":
            labels = image["Config"]["Labels"]
            require(
                labels["org.opencontainers.image.revision"] == args.release_revision
                and labels["org.opencontainers.image.source"]
                == "https://github.com/KenCir/personal-desk",
                "wrong staged revision/source",
            )
        with tempfile.TemporaryDirectory() as temp:
            archive = Path(temp) / "image.tar"
            subprocess.run(["docker", "save", "-o", archive, image["Id"]], check=True)
            report_path = out / (role + ".json")
            subprocess.run(
                [
                    "trivy",
                    "image",
                    "--cache-dir",
                    cache,
                    "--skip-db-update",
                    "--offline-scan",
                    "--scanners",
                    "vuln",
                    "--pkg-types",
                    "os",
                    "--list-all-pkgs",
                    "--ignorefile",
                    os.devnull,
                    "--format",
                    "json",
                    "--output",
                    report_path,
                    "--input",
                    archive,
                ],
                check=True,
            )
        blocked = evaluate(
            json.loads(report_path.read_text()),
            role,
            args.arch,
            image["Id"],
            exceptions,
        )
        summary["images"][role] = {
            "reference": ref,
            "configDigest": image["Id"],
            "sizeBytes": image["Size"],
            "blocked": blocked,
        }
        if blocked:
            failures.append(role)
    (out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    require(not failures, "OS security gate failed: " + ", ".join(failures))


if __name__ == "__main__":
    main()
