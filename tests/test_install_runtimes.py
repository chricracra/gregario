"""Tests of scripts/install-runtimes.sh (Node.js and Bun in the home folder, Linux) with fake downloads: no network.
The fake curl serves a small fake Node tarball and a fake Bun zip, with real SHA256 lists; a test changes one of them to see it refused.
Run them with:  python3 -m unittest discover -s tests -v
"""
import hashlib
import io
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from helpers import make_jail  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent

FAKE_CURL = r"""out=""; url=""
while [ $# -gt 0 ]; do
  case "$1" in
    -o) out="$2"; shift 2 ;;
    -*) shift ;;
    *) url="$1"; shift ;;
  esac
done
echo "$url" >> "$FAKE_DIR/calls.log"
case "$url" in
  *nodejs.org/dist/index.json) src="$FAKE_DIR/index.json" ;;
  *nodejs.org*SHASUMS256.txt) src="$FAKE_DIR/node-SHASUMS256.txt" ;;
  *github.com*SHASUMS256.txt) src="$FAKE_DIR/bun-SHASUMS256.txt" ;;
  *nodejs.org*linux-*.tar.xz) src="$FAKE_DIR/node.tar.xz" ;;
  *github.com*bun-linux-*.zip) src="$FAKE_DIR/bun.zip" ;;
  *) echo "unexpected address: $url" >&2; exit 22 ;;
esac
if [ -n "$out" ]; then cp "$src" "$out"; else cat "$src"; fi"""


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


@unittest.skipIf(os.getuid() == 0, "the script refuses to run as root")
@unittest.skipUnless(all(shutil.which(t) for t in ("tar", "xz", "unzip", "install")) and (shutil.which("sha256sum") or shutil.which("shasum")),
                     "needs tar, xz, unzip, install and sha256sum or shasum")
class TestInstallRuntimes(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        self.home = self.base / "home"
        self.home.mkdir()
        self.fake = self.base / "downloads"
        self.fake.mkdir()
        self.build_downloads("x64", "x64")                 # on an x86_64 PC both Node and Bun call their files "x64"

    def tearDown(self):
        self.tmp.cleanup()

    def build_downloads(self, node_arch, bun_arch):
        """A fake Node 99 tarball and a fake Bun zip, and the SHA256 lists that go with them."""
        node_file = "node-v99.0.0-linux-%s.tar.xz" % node_arch
        buffer = io.BytesIO()
        with tarfile.open(fileobj=buffer, mode="w:xz") as tar:
            for name, text in (("bin/node", "#!/bin/sh\necho v99.0.0\n"), ("bin/npm", "#!/bin/sh\necho 10.0.0\n"), ("bin/npx", "#!/bin/sh\necho 10.0.0\n")):
                data = text.encode()
                info = tarfile.TarInfo("node-v99.0.0-linux-%s/%s" % (node_arch, name))
                info.size, info.mode = len(data), 0o755
                tar.addfile(info, io.BytesIO(data))
        node_bytes = buffer.getvalue()
        (self.fake / "node.tar.xz").write_bytes(node_bytes)
        (self.fake / "node-SHASUMS256.txt").write_text("%s  %s\n" % (sha(node_bytes), node_file), encoding="utf-8")
        (self.fake / "index.json").write_text('[{"version": "v99.0.0", "lts": "Test"}, {"version": "v98.0.0", "lts": false}]', encoding="utf-8")

        bun_file = "bun-linux-%s.zip" % bun_arch
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            archive.writestr("bun-linux-%s/bun" % bun_arch, "#!/bin/sh\necho 9.9.9\n")
        bun_bytes = buffer.getvalue()
        (self.fake / "bun.zip").write_bytes(bun_bytes)
        (self.fake / "bun-SHASUMS256.txt").write_text("%s *%s\n" % (sha(bun_bytes), bun_file), encoding="utf-8")   # Bun lists "hash *file"
        self.node_file = node_file

    def run_script(self, fakes=(), stubs=None, **extra):
        stubs = dict({"curl": FAKE_CURL}, **(stubs or {}))
        jail = make_jail(self.base, fakes=fakes, real=("tar", "xz", "unzip", "install", "sha256sum", "shasum"), stubs=stubs, name="jail-%d" % len(list(self.base.iterdir())))
        env = dict(os.environ, PATH=str(jail), HOME=str(self.home), FAKE_DIR=str(self.fake), GREGARIO_OS="Linux", GREGARIO_ARCH="x86_64")
        env.update(extra)
        return subprocess.run([str(ROOT / "scripts" / "install-runtimes.sh")], env=env, capture_output=True, text=True, timeout=60)

    def calls(self):
        log = self.fake / "calls.log"
        return log.read_text(encoding="utf-8").splitlines() if log.exists() else []

    def test_installs_node_and_bun_from_checked_downloads(self):
        result = self.run_script()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("ok (v99.0.0)", result.stdout)
        self.assertIn("ok (9.9.9)", result.stdout)
        bin_dir = self.home / ".local" / "bin"
        for name in ("node", "npm", "npx", "bun"):
            self.assertTrue((bin_dir / name).exists(), name)
        self.assertEqual(subprocess.run([str(bin_dir / "node"), "--version"], capture_output=True, text=True).stdout.strip(), "v99.0.0")
        self.assertEqual(subprocess.run([str(bin_dir / "bun"), "--version"], capture_output=True, text=True).stdout.strip(), "9.9.9")
        self.assertIn("export PATH", result.stdout)             # it says what to do if a new terminal does not find them

    def test_a_tampered_download_is_refused(self):
        (self.fake / "node-SHASUMS256.txt").write_text("%s  %s\n" % ("0" * 64, self.node_file), encoding="utf-8")
        result = self.run_script()
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("SHA256 check failed for %s" % self.node_file, result.stderr)
        self.assertFalse((self.home / ".local" / "node").exists(), "nothing is unpacked before the check passes")
        self.assertFalse((self.home / ".local" / "bin" / "node").exists())

    def test_a_tampered_bun_is_refused(self):
        (self.fake / "bun-SHASUMS256.txt").write_text("%s *bun-linux-x64.zip\n" % ("f" * 64), encoding="utf-8")
        result = self.run_script(fakes=("node",), stubs={"node": 'echo v20.0.0'})
        self.assertEqual(result.returncode, 1)
        self.assertIn("SHA256 check failed for bun-linux-x64.zip", result.stderr)
        self.assertFalse((self.home / ".local" / "bin" / "bun").exists())

    def test_a_file_missing_from_the_list_is_refused(self):
        (self.fake / "node-SHASUMS256.txt").write_text("%s  some-other-file.tar.xz\n" % ("a" * 64), encoding="utf-8")
        result = self.run_script()
        self.assertEqual(result.returncode, 1)
        self.assertIn("SHA256 check failed", result.stderr)

    def test_what_is_already_installed_is_left_alone(self):
        result = self.run_script(fakes=("bun",), stubs={"node": "echo v22.1.0", "bun": "echo 1.2.3"})
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(self.calls(), [], "nothing is downloaded")
        self.assertIn("ok (v22.1.0)", result.stdout)
        self.assertIn("ok (1.2.3)", result.stdout)

    def test_an_old_node_is_replaced(self):
        # Node 18 is too old: the exit code of `node -e` tells (the fake exits with 1 for that check)
        result = self.run_script(stubs={"node": 'case "$1" in -e) exit 1 ;; *) echo v18.0.0 ;; esac', "bun": "echo 1.2.3"})
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertTrue(any("index.json" in c for c in self.calls()))
        self.assertIn("Installing Node.js v99.0.0", result.stdout)

    def test_arm64_downloads_the_arm64_files(self):
        self.build_downloads("arm64", "aarch64")
        result = self.run_script(GREGARIO_ARCH="aarch64")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        calls = "\n".join(self.calls())
        self.assertIn("node-v99.0.0-linux-arm64.tar.xz", calls)
        self.assertIn("bun-linux-aarch64.zip", calls)

    def test_unknown_architecture(self):
        result = self.run_script(GREGARIO_ARCH="riscv64")
        self.assertEqual(result.returncode, 1)
        self.assertIn("unexpected architecture: riscv64", result.stderr)

    def test_not_linux(self):
        result = self.run_script(GREGARIO_OS="Darwin")
        self.assertEqual(result.returncode, 1)
        self.assertIn("this script is for Linux", result.stderr)
        self.assertEqual(self.calls(), [])

    def test_missing_tools_are_named_before_anything_is_downloaded(self):
        jail = make_jail(self.base, fakes=(), real=("tar", "unzip"), stubs={"curl": FAKE_CURL}, name="jail-without-xz")
        env = dict(os.environ, PATH=str(jail), HOME=str(self.home), FAKE_DIR=str(self.fake), GREGARIO_OS="Linux", GREGARIO_ARCH="x86_64")
        result = subprocess.run([str(ROOT / "scripts" / "install-runtimes.sh")], env=env, capture_output=True, text=True, timeout=60)
        self.assertEqual(result.returncode, 1)
        self.assertIn("xz is missing", result.stderr)
        self.assertEqual(self.calls(), [])


if __name__ == "__main__":
    unittest.main()
