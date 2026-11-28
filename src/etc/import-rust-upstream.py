#!/usr/bin/env python3

import argparse
import json
import os
import re
import subprocess
import tempfile
from pathlib import Path
from urllib.parse import urljoin, urlsplit

UPSTREAM = "https://github.com/rust-lang/rust.git"
PROJECTION = "refs/heads/upstream-vendored"
MANIFEST = "SUBMODULES.md"
TRAILER = "Rust-Vendor-Projection:"
SHA = re.compile(r"[0-9a-f]{40}")


def git(*args, data=None, env=None):
    return subprocess.run(
        ["git", *args], input=data, env=env, check=True, stdout=subprocess.PIPE
    ).stdout


def revision(ref):
    result = subprocess.run(
        ["git", "rev-parse", "--verify", "--quiet", ref],
        check=False,
        stdout=subprocess.PIPE,
    )
    if result.returncode == 1:
        return None
    result.check_returncode()
    return result.stdout.decode().strip()


def fetch_commit(url, commit):
    if revision(f"{commit}^{{commit}}") == commit:
        return
    git(
        "-c", "protocol.allow=never", "-c", "protocol.https.allow=always",
        "fetch", "--no-tags", "--no-recurse-submodules", "--no-write-fetch-head",
        "--depth=1", url, commit,
    )
    if revision(f"{commit}^{{commit}}") != commit:
        raise ValueError(f"{url} did not supply the pinned commit {commit}")


def gitlinks(commit):
    links = {}
    for entry in git("ls-tree", "-r", "-z", commit).split(b"\0"):
        if entry.startswith(b"160000 commit "):
            record, path = entry.split(b"\t", 1)
            links[os.fsdecode(path)] = record.split()[-1].decode()
    return links


def module_settings(commit):
    blob = revision(f"{commit}:.gitmodules")
    if blob is None:
        return None
    settings = {}
    for record in git("config", "--null", "--blob", blob, "--list").split(b"\0"):
        if not record:
            continue
        key, separator, value = os.fsdecode(record).partition("\n")
        if not key.startswith("submodule.") or not separator:
            raise ValueError(f"Unexpected .gitmodules setting {key!r} in {commit}")
        section, field = key.removeprefix("submodule.").rsplit(".", 1)
        fields = settings.setdefault(section, {})
        if field in fields:
            raise ValueError(f"Duplicate .gitmodules setting {key!r} in {commit}")
        fields[field] = value
    return settings


def module_url(parent_url, value):
    if value.startswith(("./", "../")):
        value = urljoin(parent_url.rstrip("/") + "/", value)
    parsed = urlsplit(value)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username is not None:
        raise ValueError(f"Expected an HTTPS submodule URL, found {value!r}")
    return value


def put_blob(path, data, env):
    blob = git("hash-object", "-w", "--stdin", data=data).decode().strip()
    git("update-index", "--add", "--cacheinfo", f"100644,{blob},{path}", env=env)


def preserve_vendor_licenses(commit, directories, env):
    reuse = revision(f"{commit}:REUSE.toml")
    if reuse is None or not directories:
        return
    source = git("cat-file", "blob", reuse).rstrip()
    paths = [json.dumps(path + "/**", ensure_ascii=False) for path in sorted(directories)]
    annotation = (
        "\n\n# Vendored files retain their upstream licensing information.\n"
        "[[annotations]]\n"
        f"path = [{', '.join(paths)}]\n"
        'precedence = "closest"\n'
    )
    put_blob("REUSE.toml", source + annotation.encode(), env)


def project(commit, url, prefix, manifest):
    fetch_commit(url, commit)
    links = gitlinks(commit)
    modules = module_settings(commit)
    if modules is None:
        if links:
            raise ValueError(f"{prefix or 'Rust'} has gitlinks but no .gitmodules")
        if prefix:
            return revision(f"{commit}^{{tree}}")

    subtrees = {}
    for name, fields in (modules or {}).items():
        path = fields["path"]
        if path not in links:
            raise ValueError(f"{prefix}{path} has a manifest entry without a Git pin")
        pin = links.pop(path)
        remote = module_url(url, fields["url"])
        full_path = f"{prefix}{path}"
        manifest.append((full_path, name, remote, pin, fields))
        subtrees[path] = project(pin, remote, f"{full_path}/", manifest)

    if links:
        raise ValueError(f"Unlisted gitlinks in {prefix or 'Rust'}: {', '.join(links)}")
    with tempfile.TemporaryDirectory(prefix="rust-vendor-") as directory:
        env = {**os.environ, "GIT_INDEX_FILE": str(Path(directory) / "index")}
        git("read-tree", commit, env=env)
        if modules is not None:
            git("update-index", "--force-remove", "--", ".gitmodules", *subtrees, env=env)
        for path, tree in subtrees.items():
            git("read-tree", f"--prefix={path}/", tree, env=env)
        if not prefix:
            put_blob(MANIFEST, markdown(commit, manifest).encode(), env)
            preserve_vendor_licenses(commit, subtrees, env)
        return git("write-tree", env=env).decode().strip()


def cell(value):
    return value.replace("|", r"\|").replace("\n", " ")


def markdown(upstream, modules):
    lines = [
        "# Vendored Rust dependencies",
        "",
        f"Rust upstream commit \x60{upstream}\x60 from [{UPSTREAM}]({UPSTREAM}).",
        "",
        "These sources are tracked in the main Git repository. The entries below "
        "record the pins and settings from Rust's upstream module manifests.",
        "",
        "| Path | Upstream repository | Pinned commit | Manifest settings |",
        "| --- | --- | --- | --- |",
    ]
    for path, name, url, pin, fields in sorted(modules):
        settings = []
        if name != path:
            settings.append(f"name={name}")
        if fields["url"] != url:
            settings.append(f"url={fields['url']}")
        settings.extend(
            f"{key}={value}" for key, value in sorted(fields.items()) if key not in {"path", "url"}
        )
        lines.append(f"| \x60{cell(path)}\x60 | {cell(url)} | \x60{pin}\x60 | {cell(', '.join(settings))} |")
    lines.extend([
        "",
        "## Merge an upstream update",
        "",
        "From your fork branch, use the full commit ID of the Rust revision you want to merge.",
        "",
        "\x60\x60\x60sh",
        "python3 src/etc/import-rust-upstream.py FULL_RUST_COMMIT_ID",
        "git merge --no-ff upstream-vendored",
        "\x60\x60\x60",
        "",
        "The importer advances \x60upstream-vendored\x60 with one snapshot of Rust and its "
        "exact dependency pins. The merge uses the previous snapshot as its common "
        "base, so Git preserves independent fork edits and surfaces overlapping changes.",
        "A fresh clone can recover the upstream branch from the most recent imported "
        "snapshot reachable from the current branch.",
        "",
        "The flattened fork can build the LLVM source in this checkout. For a local "
        "build, use \x60./x build --set llvm.download-ci-llvm=false --set rust.download-rustc=false\x60 "
        "or supply a matching external LLVM through \x60target.<host>.llvm-config\x60.",
        "",
    ])
    return "\n".join(lines)


def previous_projection():
    current = revision(PROJECTION)
    if current:
        return current, current
    from_history = git(
        "log", "--topo-order", "-1", "--format=%H", f"--grep=^{TRAILER} ", "HEAD"
    ).decode().strip()
    if not from_history:
        raise ValueError("No earlier vendored upstream snapshot is reachable from HEAD")
    return from_history, ""


def update_projection(commit, tree, parent, old_ref):
    worktrees = git("worktree", "list", "--porcelain", "-z").split(b"\0")
    if f"branch {PROJECTION}".encode() in worktrees:
        raise ValueError("Switch away from upstream-vendored in every worktree before importing")
    new = parent
    if tree != revision(f"{parent}^{{tree}}"):
        signing = subprocess.run(
            ["git", "config", "--type=bool", "--get", "commit.gpgsign"],
            check=False, stdout=subprocess.PIPE,
        )
        if signing.returncode not in (0, 1):
            signing.check_returncode()
        sign = ["-S"] if signing.stdout.strip() == b"true" else []
        message = f"Project Rust upstream {commit[:12]}\n\n{TRAILER} {commit}\n"
        new = git("commit-tree", *sign, tree, "-p", parent, "-F", "-", data=message.encode())
        new = new.decode().strip()
    if new != old_ref:
        git("update-ref", PROJECTION, new, old_ref)
    print(f"upstream-vendored {new}")


def main():
    parser = argparse.ArgumentParser(description="Project Rust and its pinned dependencies into one Git tree")
    parser.add_argument("revision", help="full commit ID from rust-lang/rust")
    parser.add_argument("--tree-only", action="store_true", help="print the tree ID without advancing a branch")
    args = parser.parse_args()
    if not SHA.fullmatch(args.revision):
        parser.error("supply a full 40-character upstream commit ID")

    os.chdir(os.fsdecode(git("rev-parse", "--show-toplevel")).rstrip("\n"))
    parent, old_ref = (None, None) if args.tree_only else previous_projection()
    tree = project(args.revision, UPSTREAM, "", [])
    if args.tree_only:
        print(tree)
    else:
        update_projection(args.revision, tree, parent, old_ref)


if __name__ == "__main__":
    try:
        main()
    except (KeyError, OSError, ValueError, subprocess.CalledProcessError) as error:
        raise SystemExit(f"Upstream import failed: {error}") from None
