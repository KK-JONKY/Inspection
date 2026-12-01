# -*- coding: utf-8 -*-
"""确定性审计运行时：完整性门 → 逐条验证 → 证据门 → rollup → 工具日志 → 签名。

模型只提供 verifier_runner（跑腿）；所有判定、复算与落盘由本模块完成。
"""
import os

from .canonical import canonical_json, sha256_bytes, sha256_file, sha256_json
from . import sign

VERDICTS = ("pass", "fail", "open", "na", "review")
P_GATES = ("P-000", "P-001", "P-002", "P-003", "P-004", "P-005")


def read_manifest(snapshot):
    """读取 MANIFEST.sha256：每行 `<sha256>  <相对 POSIX 路径>`。"""
    path = os.path.join(snapshot, "MANIFEST.sha256")
    out = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.rstrip("\n")
            if len(line) >= 66 and line[64:66] == "  ":
                out[line[66:]] = line[:64]
            elif line.strip():
                out[line.strip()] = ""
    return dict(sorted(out.items()))


def snapshot_fingerprint(snapshot, manifest):
    """逐文件复算 + 集合比对；返回 (ok, overall_sha, detail)。"""
    problems = []
    actual = {}
    for rel in sorted(manifest):
        full = os.path.join(snapshot, *rel.split("/"))
        if not os.path.isfile(full):
            problems.append("MISSING:" + rel)
            continue
        h = sha256_file(full)
        actual[rel] = h
        if manifest[rel] and h != manifest[rel]:
            problems.append("HASH_MISMATCH:" + rel)
    found = set()
    for dp, _, fn in os.walk(snapshot):
        for f in fn:
            rel = os.path.relpath(os.path.join(dp, f), snapshot).replace("\\", "/")
            found.add(rel)
    extra = sorted(found - set(manifest) - {"MANIFEST.sha256"})
    problems += ["EXTRA:" + p for p in extra]
    overall = sha256_json(actual)
    return (not problems), overall, ";".join(problems)


def check_evidence(evidence, snapshot, allowed_paths):
    """P-005：路径在清单内、行号在文件内、引文逐字相等。返回问题列表。"""
    problems = []
    for ev in evidence or []:
        if not isinstance(ev, dict):
            problems.append("EVIDENCE_NOT_OBJECT")
            continue
        path = ev.get("path", "")
        if path not in allowed_paths:
            problems.append("OUT_OF_SCOPE:" + path)
            continue
        full = os.path.join(snapshot, *path.split("/"))
        if not os.path.isfile(full):
            problems.append("MISSING:" + path)
            continue
        with open(full, encoding="utf-8", errors="replace") as f:
            lines = f.read().splitlines()
        start, end = ev.get("start_line", 1), ev.get("end_line", ev.get("start_line", 1))
        if not isinstance(start, int) or not isinstance(end, int) or not (1 <= start <= end <= max(len(lines), 0)):
            problems.append(f"LINE_OUT_OF_RANGE:{path}:{start}-{end}")
            continue
        quote = ev.get("quote")
        if quote and quote not in "\n".join(lines[start - 1:end]):
            problems.append("QUOTE_MISMATCH:" + path)
    return problems


def rollup(results, violations, integrity):
    """固定规则推导，不打分；satisfied 不等于放行。"""
    if any(r["verdict"] != "pass" for r in results if r["clause"] in P_GATES):
        return "invalid"
    if violations or not integrity["unchanged"]:
        return "invalid"
    counts = {v: sum(1 for r in results if r["verdict"] == v) for v in VERDICTS}
    if counts["fail"]:
        return "not_satisfied"
    if counts["open"] or counts["review"]:
        return "inconclusive"
    return "satisfied"


def _row(clause, meta, verdict, expected, actual, evidence, reason_code, note=None):
    row = {
        "clause": clause,
        "verdict": verdict,
        "method": meta.get("method", "test"),
        "severity": meta.get("severity", "critical"),
        "expected": expected,
        "actual": actual,
        "evidence": evidence or [],
        "reason_code": reason_code or "",
    }
    if note is not None:
        row["note"] = note
    return row


def run(snapshot, contract, contract_sha, verifier_runner, *, verifier_hashes=None,
        environment=None, isolator=None, key_dir=None):
    """执行一次审计。返回 (result_dict, key_material)。"""
    manifest = read_manifest(snapshot)
    meta = {c["id"]: c for c in contract["clauses"]}
    rows = {}
    tool_log = []
    allowed = set(manifest) | {"MANIFEST.sha256"} | set(contract.get("inputs", {}).get("allowed", []))
    forbidden = set(contract.get("inputs", {}).get("forbidden", []))
    violations = []

    def log(clause, tool, argv, stdout, stderr, exit_code, env_fp):
        tool_log.append({
            "seq": len(tool_log) + 1, "clause": clause, "tool": tool, "argv": argv,
            "started_on": contract.get("frozen_at", "2026-12-01T00:00:00+08:00"),
            "stdout_sha256": sha256_bytes(stdout), "stderr_sha256": sha256_bytes(stderr),
            "exit_code": exit_code, "env_fingerprint": env_fp,
        })

    env_fp = sha256_json(environment or contract.get("environment", {"os": "unknown"}))

    # P-000 契约哈希锚点
    anchor = contract.get("signing_anchor")
    rows["P-000"] = _row("P-000", meta.get("P-000", {}),
                         "pass" if anchor == contract_sha else "fail",
                         "契约 sha256 == 签署记录", "相等" if anchor == contract_sha else "不等或无记录",
                         [], "" if anchor == contract_sha else "HASH_MISMATCH")

    # P-001 快照清单
    snap_ok, overall, snap_detail = snapshot_fingerprint(snapshot, manifest)
    rows["P-001"] = _row("P-001", meta.get("P-001", {}),
                         "pass" if snap_ok else "fail",
                         "逐文件复算 == 清单；集合无多无少；整体哈希 == target.sha256",
                         f"整体哈希 {overall}" if snap_ok else snap_detail,
                         [{"path": "MANIFEST.sha256", "start_line": 1}],
                         "" if snap_ok else "HASH_MISMATCH")

    # P-002 验证器包哈希
    vh = dict(sorted((verifier_hashes or {}).items()))
    bundle_ok = sha256_json(vh) == contract.get("verifier_bundle", {}).get("sha256")
    rows["P-002"] = _row("P-002", meta.get("P-002", {}),
                         "pass" if bundle_ok else "fail", "验证器包 sha256 == 元信息",
                         "相等" if bundle_ok else "不等", [], "" if bundle_ok else "HASH_MISMATCH")

    # P-003 输入白名单
    top = sorted({p.split("/")[0] for p in allowed})
    bad = sorted(set(top) & forbidden)
    rows["P-003"] = _row("P-003", meta.get("P-003", {}),
                         "pass" if not bad else "fail", "禁止项零出现",
                         "0 出现" if not bad else "出现 " + ",".join(bad),
                         [], "" if not bad else "OUT_OF_SCOPE")

    # C-xxx 逐条：解析失败 = fail；崩溃 = open（不混）
    clause_order = [c["id"] for c in contract["clauses"] if c["id"].startswith("C-")]
    for clause in clause_order:
        m = meta[clause]
        try:
            out = verifier_runner(clause, snapshot)
        except Exception as ex:  # noqa: BLE001
            out = None
            err = type(ex).__name__
        else:
            err = ""
        if out is None:
            rows[clause] = _row(clause, m, "open", m.get("require", ""),
                                "验证器崩溃", [], "TOOL_ERROR", note=err[:120])
        elif not isinstance(out, dict) or out.get("verdict") not in VERDICTS:
            rows[clause] = _row(clause, m, "fail", m.get("require", ""),
                                "输出非约定 JSON 对象", [], "MISMATCH")
        else:
            rows[clause] = _row(clause, m, out["verdict"], out.get("expected", m.get("require", "")),
                                out.get("actual", ""), out.get("evidence", []),
                                out.get("reason_code", ""), out.get("note"))
        log(clause, m.get("verifier", {}).get("file", clause.lower()),
            [clause, "snapshot/"], canonical_json(rows[clause]), err,
            1 if out is None else 0, env_fp)

    # P-004 审计后快照复算 + 环境声明
    after_ok, after_sha, after_detail = snapshot_fingerprint(snapshot, manifest)
    unchanged = snap_ok and after_ok and overall == after_sha
    env_ok = contract.get("auditor", {}).get("network") is False
    rows["P-004"] = _row("P-004", meta.get("P-004", {}),
                         "pass" if unchanged and env_ok else "fail",
                         "审计前后哈希一致；network=false",
                         "一致" if unchanged and env_ok else after_detail or "环境声明不符",
                         [], "" if unchanged and env_ok else "HASH_MISMATCH")

    # P-005 证据门（运行时自做，不交给模型）
    all_evidence = []
    for r in rows.values():
        all_evidence.extend(r["evidence"])
    ev_problems = check_evidence(all_evidence, snapshot, allowed)
    rows["P-005"] = _row("P-005", meta.get("P-005", {}),
                         "pass" if not ev_problems else "fail",
                         "evidence 路径在清单内、行号在文件内、引文逐字相等",
                         f"{len(all_evidence)} / {len(all_evidence)} 可核验" if not ev_problems
                         else ";".join(ev_problems[:3]),
                         [], "" if not ev_problems else "EVIDENCE_MISSING")
    if ev_problems:
        violations.append({"code": "SCHEMA_INVALID", "detail": "P-005:" + ";".join(ev_problems[:5])})
    log("P-005", "evidence_gate", ["evidence_gate"], canonical_json(rows["P-005"]), "",
        0 if not ev_problems else 1, env_fp)

    ordered = [rows[c["id"]] for c in contract["clauses"] if c["id"] in rows]
    integrity = {"snapshot_sha256_before": overall, "snapshot_sha256_after": after_sha,
                 "unchanged": unchanged}
    summary = {v: sum(1 for r in ordered if r["verdict"] == v) for v in VERDICTS}
    key_priv, key_pub = sign.generate_key(key_dir)
    with open(key_pub, encoding="ascii") as f:
        pub = f.read().strip()
    invocation = sha256_json({"contract": contract_sha, "target": overall})
    stamp = contract.get("frozen_at", "2026-12-01T00:00:00+08:00")
    env = environment or {"os": "unknown", "python": "", "admin": False, "notes": ""}
    iso = isolator or {"name": "plain", "unsandboxed": True, "env_fingerprint": env_fp}
    verdicts_sha = sha256_json([[r["clause"], r["verdict"]] for r in ordered])
    result = {
        "schema": "contract-audit-result/v3",
        "profile": contract.get("profile", "solo"),
        "isolator": iso,
        "environment": env,
        "signing_key": {"alg": "ed25519", "keyid": sha256_bytes(pub)},
        "tool_log_sha256": sha256_bytes("".join(canonical_json(e) + "\n" for e in tool_log)),
        "attempts": [{"attempt": 1, "verdicts_sha256": verdicts_sha, "retries": 0}],
        "crosscheck": {"performed": False, "model": "", "agrees": None, "reason_code": "NO_API_CONFIGURED"},
        "contract": {"id": contract["contract_id"], "version": contract["version"], "sha256": contract_sha},
        "target": {"name": contract["target"]["name"], "sha256": overall},
        "auditor": contract["auditor"],
        "run": {"invocation_id": invocation, "started_on": stamp, "finished_on": stamp, "attempt": 1},
        "inputs": [{"name": p, "sha256": h} for p, h in manifest.items()],
        "integrity": integrity,
        "results": ordered,
        "violations": violations,
        "summary": summary,
        "rollup": rollup(ordered, violations, integrity),
        "disclaimer": "本判定不构成放行许可",
    }
    payload = canonical_json(result)
    result["signature"] = {
        "alg": "ed25519", "keyid": sha256_bytes(pub),
        "payload_sha256": sha256_bytes(payload),
        "sig": sign.sign(payload, key_priv),
    }
    return result, {"private": key_priv, "public": key_pub, "namespace": sign.NAMESPACE}
