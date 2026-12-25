# -*- coding: utf-8 -*-
"""Push local HEAD to GitHub via REST Git Data API (blob -> tree -> commit -> ref).

Works around blocked github.com:443 (git push / git fetch time out) while
api.github.com stays reachable. Reuses remote blob/tree SHAs for unchanged
content and verifies byte-for-byte equality after pushing.

Usage:
    python3 scripts/push_github_api.py [--repo owner/name] [--branch main]
Token: GITHUB_TOKEN env var, else `git credential fill` (~/.git-credentials).
"""
import argparse
import base64
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request

API = "https://api.github.com/repos"


def git(*args):
    return subprocess.check_output(["git", "-c", "core.quotePath=false"] + list(args))


def get_token():
    token = os.environ.get("GITHUB_TOKEN", "").strip()
    if token:
        return token
    raw = subprocess.run(
        ["git", "credential", "fill"],
        input="protocol=https\nhost=github.com\n\n",
        text=True, capture_output=True,
    ).stdout
    m = re.search(r"^password=(.+)$", raw, re.M)
    return m.group(1).strip() if m else ""


def detect_repo():
    url = git("remote", "get-url", "origin").decode().strip()
    m = re.search(r"github\.com[:/]([^/]+)/([^/]+?)(?:\.git)?$", url)
    if not m:
        sys.exit("无法从 origin 解析 GitHub 仓库，请用 --repo owner/name 指定")
    return m.group(1) + "/" + m.group(2)


def detect_branch():
    for cmd in (["symbolic-ref", "--short", "refs/remotes/origin/HEAD"],
                ["rev-parse", "--abbrev-ref", "HEAD"]):
        try:
            return subprocess.check_output(
                ["git", "-c", "core.quotePath=false"] + list(cmd),
                stderr=subprocess.DEVNULL,
            ).decode().strip()
        except subprocess.CalledProcessError:
            continue
    return "main"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", default=detect_repo())
    ap.add_argument("--branch", default=detect_branch())
    args = ap.parse_args()

    token = get_token()
    if not token:
        sys.exit("找不到 GitHub token（设置 GITHUB_TOKEN 或配置 git credential）")
    api = API + "/" + args.repo

    def req(method, path, data=None, retries=3):
        body = json.dumps(data, ensure_ascii=False).encode("utf-8") if data is not None else None
        for attempt in range(retries):
            try:
                r = urllib.request.Request(api + path, data=body, method=method, headers={
                    "Authorization": "Bearer " + token,
                    "Accept": "application/vnd.github+json",
                    "Content-Type": "application/json; charset=utf-8",
                    "User-Agent": "github-api-push",
                })
                with urllib.request.urlopen(r, timeout=120) as resp:
                    return json.loads(resp.read().decode())
            except (urllib.error.URLError, TimeoutError, OSError) as exc:
                if attempt == retries - 1:
                    raise
                print("API 重试 %s %s：%s" % (method, path, exc), flush=True)
                time.sleep(2)

    remote_ref = req("GET", "/git/refs/heads/" + args.branch)["object"]["sha"]
    remote_tree = req("GET", "/git/commits/" + remote_ref)["tree"]["sha"]
    remote_rec = req("GET", "/git/trees/" + remote_tree + "?recursive=1")
    if remote_rec.get("truncated"):
        sys.exit("远端 tree 被截断，无法安全比较")
    remote_blobs = {x["path"]: x["sha"] for x in remote_rec["tree"] if x["type"] == "blob"}
    remote_trees = {x["path"]: x["sha"] for x in remote_rec["tree"] if x["type"] == "tree"}
    known_remote_shas = set(remote_blobs.values())

    local_blobs = {}
    for line in git("ls-tree", "-r", "HEAD").decode().splitlines():
        meta, path = line.split("\t", 1)
        local_blobs[path] = meta.split(" ", 2)[2]

    remote_only = sorted(set(remote_blobs) - set(local_blobs))
    if remote_only:
        sys.exit("远端存在本地缺失的文件，拒绝覆盖（%d 个，如 %s）；请先合并远端"
                 % (len(remote_only), remote_only[0]))

    changed = sorted(p for p in local_blobs if local_blobs[p] != remote_blobs.get(p))
    if not changed:
        print("远端已是最新（%s）" % remote_ref[:7])
        return 0
    print("远端 %s，需同步 %d 个文件" % (remote_ref[:7], len(changed)), flush=True)

    uploaded = 0
    for p in changed:
        sha = local_blobs[p]
        if sha in known_remote_shas:
            continue
        created = req("POST", "/git/blobs", {
            "content": base64.b64encode(git("cat-file", "blob", sha)).decode(),
            "encoding": "base64",
        })
        assert created["sha"] == sha
        known_remote_shas.add(sha)
        uploaded += 1
    print("已上传 %d 个新 blob" % uploaded, flush=True)

    def has_changed_under(prefix):
        return any(p.startswith(prefix + "/") for p in changed)

    def ls_tree(sha):
        out = []
        for line in git("ls-tree", sha).decode().splitlines():
            meta, name = line.split("\t", 1)
            mode, typ, blob_sha = meta.split(" ", 2)
            out.append((mode, typ, blob_sha, name))
        return out

    tree_cache = {}

    def ensure_tree(local_sha, prefix=""):
        if prefix in tree_cache:
            return tree_cache[prefix]
        if prefix in remote_trees and not has_changed_under(prefix):
            tree_cache[prefix] = remote_trees[prefix]
            return remote_trees[prefix]
        entries = []
        for mode, typ, sha, name in ls_tree(local_sha):
            full = (prefix + "/" if prefix else "") + name
            entries.append({
                "path": name, "mode": mode, "type": typ,
                "sha": ensure_tree(sha, full) if typ == "tree" else sha,
            })
        new_sha = req("POST", "/git/trees", {"tree": entries})["sha"]
        tree_cache[prefix] = new_sha
        return new_sha

    new_tree = ensure_tree(git("rev-parse", "HEAD^{tree}").decode().strip())
    msg = git("log", "-1", "--format=%B").decode().strip()
    commit = req("POST", "/git/commits", {
        "message": msg, "tree": new_tree, "parents": [remote_ref],
    })
    req("PATCH", "/git/refs/heads/" + args.branch, {"sha": commit["sha"], "force": False})
    print("API 推送完成：%s | %s" % (commit["sha"][:7], msg.splitlines()[0]), flush=True)

    rec = req("GET", "/git/trees/" + new_tree + "?recursive=1")
    final_blobs = {x["path"]: x["sha"] for x in rec["tree"] if x["type"] == "blob"}
    if final_blobs != local_blobs:
        sys.exit("校验失败：远端与本地 blob 不一致")
    print("校验通过：%d 个文件逐字节一致" % len(final_blobs))
    return 0


if __name__ == "__main__":
    sys.exit(main())
