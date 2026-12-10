#!/usr/bin/env python3
"""Add a digest-named manifest entry to a `docker save` tar, so containerd can resolve `docker.io/<repo>@sha256:...`.

`ctr images import` registers only the names in index.json's io.containerd.image.name annotations, and docker save names only the tag.
The kubelet asks for the pinned reference `<repo>@<digest>`, which then fails with ImagePullBackOff. This copies the tar and adds a
second entry for the same manifest, named `docker.io/<repo>@<digest>` and without org.opencontainers.image.ref.name.

Usage: realm_image_tar.py IN.tar OUT.tar REPO:TAG      (REPO:TAG as docker names it, e.g. dsm-shai/realm:0.2.0)
Prints the manifest digest (sha256:...) on stdout. Standard library only.
"""
import io, json, sys, tarfile


def rewrite_index(index, ref):
    """Return (new_index, digest). ref is `repo:tag`. Raises ValueError if the tag's manifest is not in the index."""
    want = "docker.io/" + ref
    found = [m for m in index.get("manifests", []) if (m.get("annotations") or {}).get("io.containerd.image.name") == want]
    if len(found) != 1:
        raise ValueError("expected exactly one manifest named %s in index.json, found %d" % (want, len(found)))
    entry = found[0]
    digest = entry["digest"]
    if not (digest.startswith("sha256:") and len(digest) == 71 and all(c in "0123456789abcdef" for c in digest[7:])):
        raise ValueError("bad manifest digest %r" % digest)
    name = "docker.io/%s@%s" % (ref.rsplit(":", 1)[0], digest)
    out = dict(index)
    out["manifests"] = [m for m in index["manifests"]
                        if (m.get("annotations") or {}).get("io.containerd.image.name") != name]
    extra = {k: v for k, v in entry.items() if k != "annotations"}
    extra["annotations"] = {"io.containerd.image.name": name}
    out["manifests"].append(extra)
    return out, digest


def rewrite_tar(src, dst, ref):
    digest = None
    with tarfile.open(src) as tin, tarfile.open(dst, "w", format=tarfile.PAX_FORMAT) as tout:
        for m in tin:
            if m.name in ("index.json", "./index.json"):
                new, digest = rewrite_index(json.load(tin.extractfile(m)), ref)
                data = json.dumps(new, separators=(",", ":")).encode()
                m.size = len(data)
                tout.addfile(m, io.BytesIO(data))
            else:
                tout.addfile(m, tin.extractfile(m) if m.isfile() else None)
    if digest is None:
        raise ValueError("no index.json in %s (is this a docker save tar from Docker 25 or later?)" % src)
    return digest


def main(argv):
    if len(argv) != 4:
        sys.stderr.write(__doc__)
        return 2
    try:
        print(rewrite_tar(argv[1], argv[2], argv[3]))
    except (ValueError, OSError, tarfile.TarError) as e:
        sys.stderr.write("realm_image_tar: %s\n" % e)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
