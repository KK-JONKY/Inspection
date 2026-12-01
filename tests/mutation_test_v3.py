# -*- coding: utf-8 -*-
"""校验器变异测试：对模板中的结果示例注入 5 处已知缺陷，内置最小校验器必须全部抓到。

用法：python mutation_test.py <validate_template.py> <模板.md>
退出码 0 = 5 处全部抓到；1 = 有漏掉或出错。
"""
import copy
import importlib.util
import json
import sys

sys.dont_write_bytecode = True


def main():
    validator, template = sys.argv[1], sys.argv[2]
    spec = importlib.util.spec_from_file_location("validate_template", validator)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    blocks = [json.loads(b) for b in mod.extract_blocks(template)]
    schema = next(p for p in blocks if str(p.get("$id", "")).endswith("contract-audit-result/v3.json"))
    result = next(p for p in blocks if "rollup" in p)

    def pick(m, clause):
        return next(x for x in m["results"] if x["clause"] == clause)

    cases = []
    m = copy.deepcopy(result)
    r = pick(m, "C-001")
    r["evidence"], r["reason_code"] = [], ""
    cases.append(("fail 条款删掉证据和 reason_code", m))
    m = copy.deepcopy(result)
    m["results"][0]["confidence"] = 0.9
    cases.append(("多出 confidence 字段", m))
    m = copy.deepcopy(result)
    pick(m, "C-004")["reason_code"] = ""
    cases.append(("na 却没有 reason_code", m))
    m = copy.deepcopy(result)
    m["auditor"]["network"] = True
    cases.append(("network=true", m))
    m = copy.deepcopy(result)
    m["target"]["sha256"] = "1" * 63
    cases.append(("哈希只有 63 位", m))

    caught = 0
    for name, inst in cases:
        errs = mod.MiniSchema(schema).validate(inst, schema)
        caught += bool(errs)
        print(f"[{'抓到' if errs else '漏掉'}] {name}" + (f" -> {errs[:2]}" if errs else ""))
    print(f"{caught} / {len(cases)} 抓到")
    return 0 if caught == len(cases) else 1


if __name__ == "__main__":
    sys.exit(main())
