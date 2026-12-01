# -*- coding: utf-8 -*-
"""校验契约模板 md（契约-M1-第三方审计模板-v3.md）。

1. 提取所有 ```json 代码块并解析；
2. 用附录中的 schema 校验契约 / 结果 / 回执 / 工具日志示例（有 jsonschema 优先，否则内置最小校验器）；
3. 交叉检查：条款包含关系、summary / rollup 固定规则、验证器归属、表格 ID 一致、v3 新字段与 P-005 存在。

用法：python validate_template.py [模板.md]   （缺省在桌面查找 *审计模板-v3.md）
"""
import glob
import json
import os
import re
import sys

try:
    import jsonschema  # type: ignore
    HAVE_JSONSCHEMA = True
except Exception:
    HAVE_JSONSCHEMA = False


def extract_blocks(path):
    text = open(path, encoding="utf-8").read()
    return re.findall(r"```json\s*\n(.*?)```", text, re.S)


class MiniSchema:
    """支持本模板用到的 JSON Schema 子集：$ref(#/$defs)、type、enum、const、pattern、
    minLength/maxLength、minimum、minItems、items、properties、required、
    additionalProperties、allOf、if/then/else。format 不校验。"""

    def __init__(self, root):
        self.root = root

    def _resolve(self, ref):
        node = self.root
        for part in ref[2:].split("/"):
            node = node[part]
        return node

    @staticmethod
    def _is_type(inst, t):
        return {
            "object": lambda: isinstance(inst, dict),
            "array": lambda: isinstance(inst, list),
            "string": lambda: isinstance(inst, str),
            "integer": lambda: isinstance(inst, int) and not isinstance(inst, bool),
            "number": lambda: isinstance(inst, (int, float)) and not isinstance(inst, bool),
            "boolean": lambda: isinstance(inst, bool),
            "null": lambda: inst is None,
        }[t]()

    def validate(self, inst, schema, path="$", errs=None):
        if errs is None:
            errs = []
        if "$ref" in schema:
            return self.validate(inst, self._resolve(schema["$ref"]), path, errs)
        if "type" in schema:
            types = schema["type"] if isinstance(schema["type"], list) else [schema["type"]]
            if not any(self._is_type(inst, t) for t in types):
                errs.append(f"{path}: 期望类型 {types}，实际 {type(inst).__name__}")
        if "enum" in schema and inst not in schema["enum"]:
            errs.append(f"{path}: {inst!r} 不在枚举 {schema['enum']} 内")
        if "const" in schema and not (inst == schema["const"] and type(inst) is type(schema["const"])):
            errs.append(f"{path}: {inst!r} != 常量 {schema['const']!r}")
        if isinstance(inst, str):
            if "pattern" in schema and not re.search(schema["pattern"], inst):
                errs.append(f"{path}: {inst!r} 不匹配 {schema['pattern']}")
            if "minLength" in schema and len(inst) < schema["minLength"]:
                errs.append(f"{path}: 长度 < {schema['minLength']}")
            if "maxLength" in schema and len(inst) > schema["maxLength"]:
                errs.append(f"{path}: 长度 > {schema['maxLength']}")
        if isinstance(inst, (int, float)) and not isinstance(inst, bool):
            if "minimum" in schema and inst < schema["minimum"]:
                errs.append(f"{path}: {inst} < 最小值 {schema['minimum']}")
        if isinstance(inst, list):
            if "minItems" in schema and len(inst) < schema["minItems"]:
                errs.append(f"{path}: 元素数 < {schema['minItems']}")
            if "items" in schema:
                for i, item in enumerate(inst):
                    self.validate(item, schema["items"], f"{path}[{i}]", errs)
        if isinstance(inst, dict):
            for key in schema.get("required", []):
                if key not in inst:
                    errs.append(f"{path}: 缺少必填字段 {key}")
            props = schema.get("properties", {})
            for key, value in inst.items():
                if key in props:
                    self.validate(value, props[key], f"{path}.{key}", errs)
                elif schema.get("additionalProperties", True) is False:
                    errs.append(f"{path}: 多出字段 {key}")
        for sub in schema.get("allOf", []):
            self.validate(inst, sub, path, errs)
        if "if" in schema:
            probe = []
            self.validate(inst, schema["if"], path, probe)
            branch = schema.get("else") if probe else schema.get("then")
            if branch:
                self.validate(inst, branch, path, errs)
        return errs


def check(schema, inst, label):
    if HAVE_JSONSCHEMA:
        errs = sorted(jsonschema.Draft202012Validator(schema).iter_errors(inst), key=lambda e: list(e.path))
        msgs = [f"{'/'.join(map(str, e.path)) or '$'}: {e.message}" for e in errs]
    else:
        msgs = MiniSchema(schema).validate(inst, schema)
    return rule(not msgs, label + ("" if HAVE_JSONSCHEMA else "（内置最小校验器）"), "; ".join(msgs))


def rule(cond, label, detail=""):
    print(f"[{'OK' if cond else 'FAIL'}] {label}" + ("" if cond or not detail else f"（{detail}）"))
    return cond


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else None
    if not path or not os.path.exists(path):
        cands = glob.glob(os.path.join(os.path.expanduser("~"), "Desktop", "*审计模板-v3.md"))
        path = cands[0] if cands else None
    if not path or not os.path.exists(path):
        print("找不到模板文件")
        return 1

    blocks = extract_blocks(path)
    parsed, ok = [], True
    for i, b in enumerate(blocks, 1):
        try:
            parsed.append(json.loads(b))
        except Exception as e:  # noqa: BLE001
            print(f"[FAIL] 第 {i} 个 json 块解析失败: {e}")
            ok = False
    if not ok:
        return 1
    print(f"[OK] {len(blocks)} 个 json 块全部可解析")

    def find(pred):
        return next((p for p in parsed if isinstance(p, dict) and pred(p)), None)

    contract_schema = find(lambda p: str(p.get("$id", "")).endswith("contract-freeze/v3.json"))
    result_schema = find(lambda p: str(p.get("$id", "")).endswith("contract-audit-result/v3.json"))
    receipt_schema = find(lambda p: str(p.get("$id", "")).endswith("receipt/v1.json"))
    toollog_schema = find(lambda p: str(p.get("$id", "")).endswith("tool-log/v1.json"))
    contract = find(lambda p: "contract_id" in p)
    result = find(lambda p: "rollup" in p)
    receipt = find(lambda p: "byproducts" in p and "name" in p)
    claim = find(lambda p: "claim_id" in p)
    toollog = find(lambda p: "env_fingerprint" in p and "exit_code" in p)
    missing = [n for n, o in (("契约schema", contract_schema), ("结果schema", result_schema), ("回执schema", receipt_schema),
                               ("工具日志schema", toollog_schema), ("契约示例", contract), ("结果示例", result),
                               ("回执示例", receipt), ("主张示例", claim), ("工具日志示例", toollog)) if o is None]
    if missing:
        print(f"[FAIL] 缺少 json 块: {missing}")
        return 1

    ok &= check(contract_schema, contract, "契约示例 通过 契约 schema")
    ok &= check(result_schema, result, "结果示例 通过 结果 schema")
    ok &= check(receipt_schema, receipt, "回执示例 通过 回执 schema")
    ok &= check(toollog_schema, toollog, "工具日志示例 通过 工具日志 schema")

    cids = {c["id"] for c in contract["clauses"]}
    rids = [r["clause"] for r in result["results"]]
    ok &= rule(set(rids) <= cids, "结果的条款 ID 全部在契约内", f"越界: {sorted(set(rids) - cids)}")
    ok &= rule(len(rids) == len(set(rids)), "结果中条款 ID 无重复")
    ok &= rule(len(cids) == len(contract["clauses"]), "契约条款 ID 无重复")

    counts = {k: sum(1 for r in result["results"] if r["verdict"] == k) for k in ("pass", "fail", "open", "na", "review")}
    ok &= rule(counts == result["summary"], "summary 与 results 计数一致", f"{counts} vs {result['summary']}")

    p_fail = any(r["verdict"] != "pass" for r in result["results"] if r["clause"].startswith("P-"))
    if p_fail or result["violations"] or not result["integrity"]["unchanged"]:
        expected = "invalid"
    elif counts["fail"]:
        expected = "not_satisfied"
    elif counts["open"] or counts["review"]:
        expected = "inconclusive"
    else:
        expected = "satisfied"
    ok &= rule(expected == result["rollup"], "rollup 符合固定规则", f"应为 {expected}，实际 {result['rollup']}")

    files = set(contract["verifier_bundle"]["files"])
    stray = [c["id"] for c in contract["clauses"] if c["verifier"]["file"] not in files]
    ok &= rule(not stray, "每条条款的验证器都在验证器包内", f"越界: {stray}")

    text = open(path, encoding="utf-8").read()
    table_ids = set(re.findall(r"^\| ([PC]-\d{3}) \|", text, re.M))
    ok &= rule(table_ids == cids, "Markdown 表格中的条款 ID 与 JSON 一致",
               f"仅在表格: {sorted(table_ids - cids)}；仅在 JSON: {sorted(cids - table_ids)}")

    ok &= rule(result["contract"]["id"] == contract["contract_id"], "结果引用的契约 ID 与契约一致")
    ok &= rule(result["target"]["sha256"] == contract["target"]["sha256"], "结果的快照哈希与契约 target 一致")

    v3_fields = ("profile", "isolator", "environment", "signing_key", "tool_log_sha256", "attempts", "crosscheck")
    present = all(k in result for k in v3_fields)
    ok &= rule(present, "v3 运行字段齐全", f"缺少: {[k for k in v3_fields if k not in result]}")
    consistent = (present and result["profile"] == contract.get("profile")
                  and bool(re.fullmatch(r"[0-9a-f]{64}", result["tool_log_sha256"]))
                  and isinstance(result["attempts"], list) and len(result["attempts"]) >= 1)
    ok &= rule(consistent, "v3 运行字段与契约一致且格式合法")
    ok &= rule("P-005" in cids and "P-005" in set(rids), "P-005 证据门已冻结并出现在结果中")

    print("全部通过" if ok else "存在问题")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
