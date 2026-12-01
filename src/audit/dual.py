# -*- coding: utf-8 -*-
"""双签汇总层：两宿主各跑各签一份，三向比对，产出 bundle。

模型不签名、不填表：本模块只消费落盘的 result.json 与公钥，
验签用 ssh-keygen，比对用固定规则，threshold 不足或任一不符即 dual_signed=false。
"""
import glob
import json
import os

from .canonical import canonical_json, sha256_bytes, sha256_json
from . import sign


def verdicts_sha256(result):
    """逐条 [clause, verdict] 规范化哈希；两宿主判定一致则相等。"""
    return sha256_json([[r["clause"], r["verdict"]] for r in result["results"]])


def payload_of(result):
    """payload = result 去掉 signature 后规范化（与 runtime 签名口径一致）。"""
    return canonical_json({k: v for k, v in result.items() if k != "signature"})


def _keyid_of_public(public_path):
    with open(public_path, encoding="ascii") as f:
        return sha256_bytes(f.read().strip())


def compare(a, b):
    """四项比对 + keyid 互异；返回布尔 dict。任一 False 即不得报双签通过。"""
    return {
        "verdicts_equal": verdicts_sha256(a) == verdicts_sha256(b),
        "contract_equal": a["contract"]["sha256"] == b["contract"]["sha256"],
        "target_equal": a["target"]["sha256"] == b["target"]["sha256"],
        "rollup_equal": a["rollup"] == b["rollup"],
        "keys_distinct": a["signature"]["keyid"] != b["signature"]["keyid"],
    }


def _verify_host(host_dir):
    """验一个宿主目录：签名有效 + keyid 与公钥一致；返回 (result, sig_row)。"""
    with open(os.path.join(host_dir, "result.json"), encoding="utf-8") as f:
        r = json.load(f)
    pub = os.path.join(host_dir, "public.key")
    verified = sign.verify(payload_of(r), r["signature"]["sig"], pub)
    keyid_ok = _keyid_of_public(pub) == r["signature"]["keyid"]
    row = {
        "host": os.path.basename(host_dir),
        "keyid": r["signature"]["keyid"],
        "payload_sha256": r["signature"]["payload_sha256"],
        "sig": r["signature"]["sig"],
        "verified": bool(verified and keyid_ok),
    }
    return r, row


def aggregate(run_dir, threshold=2):
    """扫描 run_dir/host-*/，验签 + 与首个宿主逐项比对；返回 (bundle, compare)。"""
    host_dirs = sorted(glob.glob(os.path.join(run_dir, "host-*")))
    results, sigs = [], []
    for h in host_dirs:
        r, row = _verify_host(h)
        results.append(r)
        sigs.append(row)
    if len(results) >= 2:
        cmp = compare(results[0], results[-1])
    else:
        cmp = {"verdicts_equal": False, "contract_equal": False, "target_equal": False,
               "rollup_equal": False, "keys_distinct": False}
    ok = (len(sigs) >= threshold
          and all(s["verified"] for s in sigs)
          and all(cmp.values()))
    first = results[0] if results else {}
    bundle = {
        "schema": "dual-signature-bundle/v1",
        "contract": first.get("contract", {"id": "", "sha256": ""}),
        "run_id": os.path.basename(run_dir),
        "threshold": threshold,
        "dual_signed": bool(ok),
        "verdicts_sha256": verdicts_sha256(first) if first else "",
        "signatures": sigs,
        "compare": cmp,
        "disclaimer": "本判定不构成放行许可",
    }
    return bundle, cmp
