#!/usr/bin/env bash
set -euo pipefail
case "$(uname -m)" in
  x86_64) asset=64bit; checksum=c9504e6ff8184b91e8e7266c84ad8538f76347f1e5488e07cb083855883cd9a6 ;;
  aarch64) asset=ARM64; checksum=fd74c0251b136a68532f1cdbe38c3a52c2da1b4f11b0b81f643babfbc36ca595 ;;
  *) exit 1 ;;
esac
version=0.77.0
dir=$(mktemp -d)
curl --fail --silent --show-error --location --retry 3 \
  "https://github.com/aquasecurity/trivy/releases/download/v$version/trivy_${version}_Linux-$asset.tar.gz" -o "$dir/trivy.tgz"
(cd "$dir" && echo "$checksum  trivy.tgz" | sha256sum -c - && tar xzf trivy.tgz trivy)
echo "$dir" >> "$GITHUB_PATH"
