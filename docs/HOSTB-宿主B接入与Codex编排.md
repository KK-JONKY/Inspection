# HOSTB · 宿主 B 接入与 Codex 编排（家机 DESKTOP-LJH39F1，2026-12-01）

## 0. 目标

宿主 B（家机）接入复验；**Codex 作为编排器 B 真实接线**（模型不签名、不填表、不落盘）；跑出 host-b 结果并与 host-a 汇总双签。

## 1. 环境事实（16:03–17:12 探测，详见施工日志）

| 项 | 值 |
|---|---|
| 系统/工具 | Win11 26100；Python 3.13.14 / Git 2.55（与 env.lock 锁定一致）；Hypervisor=True；Docker 未装 |
| 权限 | 用户在管理员组，进程未提权（中完整性） |
| U 盘 / 部署 | U 盘=L:；C:\audit\work 已部署，与 U 盘镜像逐字节一致（diff 仅日志） |
| codex | codex-cli 0.171.0-alpha.13.2（MSIX 包内 `...\app\resources\codex.exe`）；ChatGPT 登录；模型 gpt-6.2-astra |
| 网络 | 本机系统代理 127.0.0.1:7689；api.openai.com 通、chatgpt.com 需走该代理；WorkBuddy 工具沙箱默认残留代理变量指向错误代理 |

## 2. Codex 编排器接口（实测冻结）

| 项 | 值 |
|---|---|
| 调用 | `<codex.exe> exec --ignore-user-config --ignore-rules --sandbox danger-full-access -C <work> --skip-git-repo-check --ephemeral -c model="gpt-6.2-astra" -o <lastmsg文件> <prompt>` |
| 环境变量 | `HTTP_PROXY=HTTPS_PROXY=http://127.0.0.1:7689`（reqwest 只认环境变量代理，不认系统注册表代理） |
| prompt 模板 | 盲跑：只给命令不给期望答案；要求把命令 stdout 原样作为最终回复，禁止解释/代码块 |
| 输出回收 | `-o` 文件（UTF-8）= 模型最终回复 → 运行时解析为验证器 JSON |
| 冒烟实证 | `print(21*2)` → 15s → `42` 逐字；两次执行失败时模型如实报告"未执行"，**未编造输出** |
| 沙箱模式取舍 | read-only：Windows 默认执行策略禁壳（powershell/cmd 全 blocked by policy）→ 无法执行任何命令；workspace-write：flag 未生效（头信息仍 read-only，未解）；danger-full-access：可执行。**接受理由**：家机可信 + 提示词钉死唯一命令 + 金丝雀已知答案 + C↔L 镜像 diff 四重约束 |
| 防造假三层 | ① 金丝雀：golden 全 pass / c003 变异对应条款 fail（答案不可猜）；② P-005 证据门：引文逐字对文件；③ 双签三向比对：与 host-a 判定哈希一致 |
| 冻结口径 | 模型不签名、不填表、不落盘；签名由运行时 ssh-keygen（ed25519/SSHSIG） |

## 3. 宿主语义（冻结）

1. **host-a = 开发机（网吧 M1 机）**。今日缺位（开发机已清空，P7 双跑在临时目录未持久化）→ **同机临时代跑入 host-a 目录**，environment 同机指纹可见、日志明示"临时代跑，待真跑覆盖"；下次网吧机真跑写入同名目录自然替换，bundle 重新汇总。
2. **host-b = 家机，Codex 编排**。
3. run 目录**严格 2 宿主**（`dual.aggregate` 比对语义为首末宿主，第 3 宿主只验签不比对）。

## 4. e2e 契约元数据对齐真实值（改 P7 交付物，需回归）

`tests/e2e_contract.py` auditor 改实测：`agent_version="0.171.0-alpha.13.2"`、`model="gpt-6.2-astra"`、`model_snapshot="unpinned"`（CLI 未暴露快照号，如实标注；真实 M2 契约须补厂商快照 ID）、`frozen_by="e2e-fixture"`。改后 `accept_P7.py` 须回归通过（其断言不含这些字段）。

## 5. 产物布局（工作区内固化）

```
e2e/
  contract-e2e.json · golden/          # 同步 U 盘
  results/CT-20261201-e2e/<run_id>/{host-a,host-b}/   # 同步 U 盘（含 public.key）
  keys/{a,b}/                          # 私钥只留本机，不同步 U 盘
```

## 6. 验收标准（两次复现 stdout 字节一致）

`accept_codex.py`：
1. 冒烟金丝雀：codex 中继 `print(21*2)` → 逐字 `42`；
2. golden 快照经 codex 编排全跑 → 12 条全 pass、rollup=satisfied；
3. 变异金丝雀：c003 快照经 codex 编排 → C-003 判 fail（防编造）；
4. codex 编排 verdicts_sha256 == plain 直跑 verdicts_sha256；
回归：`accept_dual.py`、`accept_P7.py`（元数据改后）仍过。

## 7. 关联缺陷

D-005（appcontainer 九层根因，宿主B逐层修复：a caps 传 NULL / b HRESULT 掩码比较 / c Reserved 为 DWORD / d 属性常量 0x00020009 / e selfcheck 授权清单含解释器目录 / f 管道 fd→HANDLE + 可继承 / g 授权改 GENERIC_READ|GENERIC_EXECUTE / h 目录级继承 ACE 不传播到已有子文件改 os.walk 逐项授权 / i 启动器提示行容错解析；详见 P4 文档变更记录）。宿主B四探针已全达沙箱期望（selfcheck appcontainer pass）。另：codex exec 在非 TTY stdin 下会读 stdin 至 EOF 才继续 → run_codex 须 stdin=DEVNULL（否则无限等待）。

## 8. 变更记录

| 日期 | 变更 | 说明 |
|---|---|---|
| 2026-12-01 | 初版 | 文档先行；Codex 接口按 17:05 冒烟实测冻结 |
