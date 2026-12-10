"""Offline tests for scripts/realm_image_tar.py: the index.json rewrite that makes `docker.io/dsm-shai/realm@sha256:...` resolvable."""
import importlib.util, io, json, os, subprocess, sys, tarfile, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "..", "..", "..", "scripts", "realm_image_tar.py")
spec = importlib.util.spec_from_file_location("realm_image_tar", SCRIPT)
rit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rit)

DIGEST = "sha256:" + "ab" * 32
REF = "dsm-shai/realm:0.2.0"


def index(*names):
    return {"schemaVersion": 2, "manifests": [
        {"mediaType": "application/vnd.oci.image.manifest.v1+json", "digest": DIGEST, "size": 1463,
         "annotations": {"io.containerd.image.name": n, "org.opencontainers.image.ref.name": "0.2.0"}} for n in names]}


def make_tar(path, idx):
    with tarfile.open(path, "w") as t:
        for name, data in (("oci-layout", b'{"imageLayoutVersion": "1.0.0"}'), ("index.json", json.dumps(idx).encode()), ("blobs/sha256/x", b"layer")):
            ti = tarfile.TarInfo(name)
            ti.size = len(data)
            t.addfile(ti, io.BytesIO(data))


class RewriteIndex(unittest.TestCase):
    def test_adds_digest_entry_without_ref_name(self):
        new, digest = rit.rewrite_index(index("docker.io/" + REF), REF)
        self.assertEqual(digest, DIGEST)
        self.assertEqual(len(new["manifests"]), 2)
        keep, extra = new["manifests"]
        self.assertEqual(keep["annotations"]["io.containerd.image.name"], "docker.io/" + REF)
        self.assertEqual(extra["annotations"], {"io.containerd.image.name": "docker.io/dsm-shai/realm@" + DIGEST})
        self.assertEqual((extra["digest"], extra["size"], extra["mediaType"]), (DIGEST, 1463, keep["mediaType"]))

    def test_idempotent(self):
        once, _ = rit.rewrite_index(index("docker.io/" + REF), REF)
        twice, _ = rit.rewrite_index(once, REF)
        self.assertEqual(once, twice)

    def test_missing_or_ambiguous_tag_is_an_error(self):
        with self.assertRaises(ValueError):
            rit.rewrite_index(index("docker.io/dsm-shai/realm:0.1.0"), REF)
        with self.assertRaises(ValueError):
            rit.rewrite_index(index("docker.io/" + REF, "docker.io/" + REF), REF)

    def test_bad_digest_is_an_error(self):
        idx = index("docker.io/" + REF)
        idx["manifests"][0]["digest"] = "sha256:short"
        with self.assertRaises(ValueError):
            rit.rewrite_index(idx, REF)


class RewriteTar(unittest.TestCase):
    def test_tar_keeps_other_members_and_cli_prints_digest(self):
        with tempfile.TemporaryDirectory() as d:
            src, dst = os.path.join(d, "in.tar"), os.path.join(d, "out.tar")
            make_tar(src, index("docker.io/" + REF))
            r = subprocess.run([sys.executable, "-I", SCRIPT, src, dst, REF], capture_output=True, text=True)
            self.assertEqual((r.returncode, r.stdout.strip()), (0, DIGEST), r.stderr)
            with tarfile.open(dst) as t:
                self.assertEqual(t.getnames(), ["oci-layout", "index.json", "blobs/sha256/x"])
                self.assertEqual(t.extractfile("blobs/sha256/x").read(), b"layer")
                self.assertEqual(len(json.load(t.extractfile("index.json"))["manifests"]), 2)

    def test_cli_fails_on_wrong_tag(self):
        with tempfile.TemporaryDirectory() as d:
            src = os.path.join(d, "in.tar")
            make_tar(src, index("docker.io/" + REF))
            r = subprocess.run([sys.executable, "-I", SCRIPT, src, os.path.join(d, "o.tar"), "dsm-shai/realm:9.9"], capture_output=True, text=True)
            self.assertEqual(r.returncode, 1)


if __name__ == "__main__":
    unittest.main()
