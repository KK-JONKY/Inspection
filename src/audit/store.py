# -*- coding: utf-8 -*-
"""结果落盘：results/<契约ID>/<run_id>/<host>/ 下写 result.json 与公钥。

落盘由运行时侧完成，模型不落盘；路径确定性（同输入同路径，天然去重）。
"""
import json
import os

from .canonical import canonical_json, sha256_json


def run_id(result):
    """run_id = sha256({contract, target})[:16]；两宿主同输入必然同 run_id。"""
    core = {"contract": result["contract"]["sha256"], "target": result["target"]["sha256"]}
    return sha256_json(core)[:16]


def store_result(result, keys, out_root, host):
    """写 results/<CT>/<run_id>/<host>/result.json + public.key；返回宿主目录。"""
    d = os.path.join(out_root, result["contract"]["id"], run_id(result), host)
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, "result.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(canonical_json(result) + "\n")
    with open(keys["public"], encoding="ascii") as src:
        pub = src.read().strip()
    with open(os.path.join(d, "public.key"), "w", encoding="ascii", newline="\n") as f:
        f.write(pub + "\n")
    return d


def load_result(host_dir):
    """读回一份落盘结果（dict）。"""
    with open(os.path.join(host_dir, "result.json"), encoding="utf-8") as f:
        return json.load(f)


def write_bundle(run_dir, bundle, compare):
    """写 bundle.json 与 compare.json 到 run 目录；返回两个文件路径。"""
    bp = os.path.join(run_dir, "bundle.json")
    cp = os.path.join(run_dir, "compare.json")
    with open(bp, "w", encoding="utf-8", newline="\n") as f:
        f.write(canonical_json(bundle) + "\n")
    with open(cp, "w", encoding="utf-8", newline="\n") as f:
        f.write(canonical_json(compare) + "\n")
    return bp, cp
