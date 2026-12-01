# P1 · 契约与 schema v3

## 1. 目标

把 v2 模板升级为 v3，冻结后续 P2–P7 依赖的机读接口：结果 schema 增补运行形态字段、新增证据门 P-005、工具日志 schema、盲审与重试纪律；校验器同步升级，保证 v3 模板自身自洽、示例合法、变异用例全抓到。

## 2. 规格（冻结，后续阶段不得擅改）

### 2.1 契约冻结 schema `contract-freeze/v3`

- 在 v2 基础上新增 `profile`：`solo | team`。solo = 单人单机，同一台电脑开隔离容器；team = 传统四眼多人。
- 其余字段、条款结构与 v2 一致；条款 ID 仍为 `^[PC]-[0-9]{3}$`。
- 新增完整性门 `P-005`（证据可核验）：模型写入的每条 `evidence` 必须满足——`path` 在审计输入清单内、行号在文件实际行数内、若给 `quote` 则该行区间逐字包含引文。

### 2.2 判定结果 schema `contract-audit-result/v3`

在 v2 结果 schema 上新增字段：

| 字段 | 类型 | 约束 |
|---|---|---|
| `profile` | enum | `solo` / `team` |
| `isolator` | object | `name` ∈ `plain|docker|appcontainer`，`unsandboxed` 布尔，`env_fingerprint` 为 64 位 sha256 |
| `environment` | object | `os`、`python`、`admin` 布尔、`notes` 字符串 |
| `signing_key` | object | `alg` = `ed25519`，`keyid` 64 位 sha256 |
| `tool_log_sha256` | string | 64 位 sha256；等于 `tool_log.jsonl` 规范化内容哈希 |
| `attempts` | array | ≥1，每项 `attempt` 正整数、`verdicts_sha256` 64 位、`retries` 非负整数 |
| `crosscheck` | object | `performed` 布尔、`model` 字符串、`agrees` 布尔或 null、`reason_code` 字符串 |

判定纪律增补：盲审（模型看不到自报 verdict，C-005 除外）、逐条隔离调用 + 顺序随机化并记种子、重试全记录、系统提示哈希不符即拒跑、C-006 用纯 Python 规则集（不依赖 gitleaks）。

### 2.3 工具日志 schema `tool-log/v1`

`tool_log.jsonl` 每行一条 in-toto 式回执：`seq`（正整数）、`clause`、`tool`、`argv`、`started_on`、`stdout_sha256`、`stderr_sha256`、`exit_code`、`env_fingerprint`。追加写；结果里的 `tool_log_sha256` 必须等于全部行规范化后哈希。

### 2.4 校验器行为

- 提取 md 内全部 ```json 块并解析；
- 用附录 schema 校验契约示例、结果示例、回执示例、工具日志示例；
- 交叉检查：结果条款 ⊆ 契约条款、无重复、summary 与 results 计数一致、rollup 固定规则一致、验证器文件在 bundle 内、Markdown 表格条款 ID 与 JSON 一致、结果引用的契约 ID / 快照哈希与契约一致、v3 新字段齐全、P-005 存在；
- 变异用例：fail 无证据、多出 `confidence`、na 无 reason_code、`network=true`、哈希 63 位 —— 5 个全部抓到。

## 3. 验收标准

命令：`python tests/accept_P1.py`

输出为确定性文本（无时间戳、无绝对路径），包含：

```
[OK] 7 个 json 块全部可解析
[OK] 契约示例 通过 契约 schema
[OK] 结果示例 通过 结果 schema
[OK] 回执示例 通过 回执 schema
[OK] 工具日志示例 通过 工具日志 schema
[OK] 交叉检查 12 项全过
[OK] 变异测试 5 / 5 抓到
P1 ACCEPT OK
```

退出码 0；`node.py accept P1` 连跑两次 stdout 字节相同。

## 4. 变更记录

| 日期 | 变更 | 说明 |
|---|---|---|
| 2026-12-01 | 初版 | 文档先行，P1 开工前定稿 |
| 2026-12-01 | v3 模板 + 校验器 + 4 份 schema + 变异/验收脚本 | 模板 9 个 JSON 块全解析，示例过 schema，12 项交叉检查与 5 个变异用例全过；独立 schema 落在 `src/audit/schemas/`，验收脚本固定输出 12 项交叉检查 |
