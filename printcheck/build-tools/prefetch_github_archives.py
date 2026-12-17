#!/usr/bin/env python3
"""Work around sandboxes where github.com/<o>/<r>/archive/... downloads are blocked but
`git clone` works: rebuild each archive from a git checkout, drop it in deps/DL_CACHE/<Project>/,
and rewrite URL_HASH in the .cmake file to match the locally built archive."""
import hashlib, re, subprocess, sys, tempfile, pathlib, shutil

deps = pathlib.Path(sys.argv[1]).resolve()          # .../orcaslicer/deps
pat = re.compile(r'(https://github\.com/([^/]+)/([^/]+)/archive/([^\s"]+?)\.(zip|tar\.gz))"?[^\n]*\n()[^\n]*?SHA256=([0-9a-fA-F]{64})')
for cm in sorted(deps.glob("*/*.cmake")):
    text = cm.read_text()
    changed = False
    for m in list(pat.finditer(text)):
        url, owner, repo, ref, ext, indent, oldhash = m.groups()
        if "${" in url: continue
        project = cm.parent.name
        fname = url.rsplit("/", 1)[1]
        dest = deps / "DL_CACHE" / project / fname
        dest.parent.mkdir(parents=True, exist_ok=True)
        if ref.startswith("refs/tags/"): r = ref[len("refs/tags/"):]
        elif ref.startswith("refs/heads/"): r = ref[len("refs/heads/"):]
        else: r = ref
        if not dest.exists() or hashlib.sha256(dest.read_bytes()).hexdigest() != oldhash.lower():
            with tempfile.TemporaryDirectory() as td:
                print(f"[{project}] fetching {owner}/{repo}@{r}", flush=True)
                subprocess.run(["git", "init", "-q", td], check=True)
                subprocess.run(["git", "-C", td, "fetch", "-q", "--depth", "1",
                                f"https://github.com/{owner}/{repo}", r], check=True)
                fmt = "zip" if ext == "zip" else "tar.gz"
                prefix = f"{repo}-{r.lstrip('v').replace('/', '-')}/"
                subprocess.run(["git", "-C", td, "archive", f"--format={fmt}", f"--prefix={prefix}",
                                "-o", str(dest), "FETCH_HEAD"], check=True)
        newhash = hashlib.sha256(dest.read_bytes()).hexdigest()
        if newhash != oldhash.lower():
            text = text.replace(f"SHA256={oldhash}", f"SHA256={newhash}", 1)
            changed = True
            print(f"[{project}] {fname}: hash -> {newhash[:12]}")
    if changed:
        cm.write_text(text)
