# 双签与端到端流程设计（跨 P1/P2/P6/P7 的补充设计）

## 0. 为什么要单独写这份

用户 2026-12-01 决议：改成双签；在线 GIT 上传接口保留、暂不接；要求明确"谁签名、GPT 怎么参与、结果存哪"。

已验收的 P1（契约/schema）、P2（运行时）不动——契约冻结精神，改已冻结产物会连锁重验。双签作为**独立汇总层**加在运行时之后，不侵入 result schema。

## 1. 三条概念澄清（设计前提）

| 误解 | 正确 |
|---|---|
| Codex + GPT 各自用私钥签名 | 模型不持有密钥；签名由运行时用 `ssh-keygen -Y sign`（ed25519 / SSHSIG）完成 |
| GPT 填判定表丢给验证器 | 验证器吐 JSON → 运行时收口；模型只跑腿，不产出判定 |
| 一份结果两个签名 = 双签 | 双签 = 两个独立宿主各跑一遍、各签一份、三向比对一致 |

模型（Codex CLI / GPT）的角色：编排器。决定调哪条验证器、把 stdout 念给运行时；**不碰判定、不碰密钥、不碰落盘**。

## 2. 双签定义（冻结）

一份审计结果要"双签生效"，必须同时满足：

1. 宿主 A、宿主 B 各执行一次完整运行时，各自产出 `result.json`，各自用**自己的密钥**签 `payload_sha256`。
2. 两份结果的 `verdicts_sha256`（逐条 `[[clause, verdict], ...]` 规范化哈希）相等。
3. 两份的 `contract.sha256`、`target.sha256`、`rollup` 三者相等。
4. 两把公钥的 `keyid` 不同（禁止同一把钥匙签两次冒充双签）。
5. 比对通过 → `signatures[]` 两条，`threshold=2`，`dual_signed=true`；任一不符 → `dual_signed=false`，记 `reason_code`，**不得报双签通过**。

## 3. 端到端流程（冻结）

| 步 | 谁做 | 动作 | 产物 |
|---|---|---|---|
| 1 | 人 | 冻结契约，写入签署记录（外部锚点） | `contract.json` + `signing_anchor` |
| 2 | 人/脚本 | 生成快照清单 | `MANIFEST.sha256` |
| 3 | 编排器 A | 调 8 个验证器，运行时收口 | `results/<CT>/<run>/host-a/result.json` |
| 4 | 编排器 B | 同快照、同验证器哈希、独立宿主重跑 | `results/<CT>/<run>/host-b/result.json` |
| 5 | 运行时 | 各自签名（密钥 A / 密钥 B） | 各自 `signature`（result schema 内，单个，不动） |
| 6 | 汇总层 | 比对 + 汇总 | `bundle.json`（含 `signatures[]`、`threshold`、`dual_signed`） |
| 7 | GIT 适配器 | **已接线（2026-12-01）**：`push(bundle_dir, remote, branch, work)` | 落盘 `bundle.json`/`compare.json` + commit + push + `push-receipt.json` |

## 4. 新增产物（不改 P1/P2）

| 文件 | 职责 |
|---|---|
| `src/audit/dual.py` | `compare(a, b)` 三向比对；`aggregate(bundle_dir)` 产出 bundle；验签两条 |
| `src/audit/push.py` | GIT 上传适配器接口，`enabled=false` 默认；`push(bundle_dir) -> receipt` |
| `src/audit/store.py` | 结果落盘：`results/<CT>/<run>/<host>/result.json`，确定性路径 |
| `tests/accept_dual.py` | 离线桩：两个密钥、两次 run、比对通过/失败两条路径 |

## 5. 结果存放（冻结）

```
results/
  <contract_id>/
    <run_id>/
      host-a/
        result.json          # 运行时产出，payload 规范化后写
        tool_log.jsonl       # 逐条调用日志（in-toto 式）
        public.key           # 宿主 A 公钥
      host-b/
        result.json
        tool_log.jsonl
        public.key
      bundle.json            # 双签汇总：signatures[] + threshold=2 + dual_signed
      compare.json           # 三向比对明细
      push-receipt.json      # GIT 上传回执（enabled 时才有）
```

`run_id` = `sha256(contract.sha256 + target.sha256)[:16]`，同一输入同一路径，天然去重。

## 6. bundle.json 结构（新增 schema，独立于 result schema）

```json
{
  "schema": "dual-signature-bundle/v1",
  "contract": { "id": "CT-20261201-snapshot-a", "sha256": "<64hex>" },
  "run_id": "<16hex>",
  "threshold": 2,
  "dual_signed": true,
  "verdicts_sha256": "<64hex>",
  "signatures": [
    { "host": "host-a", "keyid": "<64hex>", "payload_sha256": "<64hex>", "sig": "<base64>", "verified": true },
    { "host": "host-b", "keyid": "<64hex>", "payload_sha256": "<64hex>", "sig": "<base64>", "verified": true }
  ],
  "compare": { "verdicts_equal": true, "contract_equal": true, "target_equal": true, "rollup_equal": true, "keys_distinct": true },
  "disclaimer": "本判定不构成放行许可"
}
```

## 7. 环境约束与降级

| 约束 | 处理 |
|---|---|
| 本机 `codex` 不在 PATH | 双签汇总层不依赖 Codex；编排器接口预留，离线桩验收 |
| GPT 在云端、无密钥 | 不把密钥交给模型；GPT 只产出编排指令，签名在宿主运行时完成 |
| 网吧机器不可信 | 签名只证明"钥匙签过"；终极保证是可复现（同快照+同验证器+同版本字节一致） |
| GIT 远端未配置 | `push.py` 接口保留、`enabled=false`，接线时填 remote + 凭据即可 |

## 8. 验收标准（离线桩）

`python tests/accept_dual.py` 输出：

```
[OK] 两个宿主各自验签通过
[OK] verdicts/contract/target/rollup 四项比对一致
[OK] 双签 bundle: dual_signed=true, threshold=2
[OK] 不同 keyid 校验通过（同钥匙签两次被拒）
[OK] 篡改一份 result 后 dual_signed=false
[OK] GIT 适配器默认 disabled，接口可调用
DUAL ACCEPT OK
```

## 9. 变更记录

| 日期 | 变更 | 说明 |
|---|---|---|
| 2026-12-01 | 初版 | 用户定：双签、GIT 接口保留、模型不签名不填表；不改已验收 P1/P2 |
| 2026-12-01 | DUAL 实现 | store/dual/push + bundle/push-receipt schema + 离线桩验收；验收脚本密钥目录需调用侧 makedirs（generate_key 不自建目录，P2 不动） |
