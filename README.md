# 审计工地 · 宿主 B 接入指引（U 盘即安装包）

本目录是完整自足的安装源：`audit.py install` 从这里部署出当日工作区。
在宿主 A（开发机）上 P1–P7 已全部验收通过；本指引是在**宿主 B（家里可信机）**上跑第二遍、完成真双签的操作步骤。

## 前置

- Windows + Python ≥ 3.13 + Git（自带 ssh-keygen）；不需要管理员。
- 本 U 盘镜像与 C 盘工地 `C:\audit\work` 全量 diff 一致（D-004 之后每阶段结束同步并比对）。

## 三步接入

| 步 | 命令（在拷出的工作目录里跑） |
|---|---|
| 1. 部署 | `python audit.py install --source <本目录> --target C:\audit\work-b`（含环境扫描 + 逐文件哈希校验） |
| 2. 跑第二遍 | `python audit.py run --contract <contract.json> --snapshot <snapshot> --out C:\audit\work-b\results --key-dir C:\audit\work-b\keys\b --host host-b` |
| 3. 双签复核 | 把宿主 B 的 `results\<CT>\<run_id>\host-b\` 拷到宿主 A 同名 run 目录，`python audit.py verify-result --run-dir <run目录>` → `dual_signed=true` 即双签生效 |

## 命令速查

| 命令 | 用途 |
|---|---|
| `bootstrap --source <本目录> --target <目录>` | install + import 自检 + plain 隔离自检 |
| `selftest --target <目录>` | 四探针 + plain 确定性 |
| `run --contract --snapshot --out --key-dir --host` | 端到端审计一次（单宿主） |
| `verify-result --run-dir <目录>` | 验签 + 双签汇总复核 |
| `rerun --compare <A.json> <B.json>` | 两份结果 verdicts_sha256 比对 |

## 口径（冻结）

1. **模型不签名、不填表**：签名由运行时 `ssh-keygen` 完成；判定由验证器吐 JSON；模型只跑腿。
2. **双签 = 双宿主各跑各签 + 三向比对**：两份签名验签通过、判定/契约/快照哈希与 rollup 四项一致、两把钥匙不同（threshold=2）。
3. **结果存放**：`results/<契约ID>/<run_id>/<host>/result.json + public.key`，run 目录下 `bundle.json` / `compare.json`。
4. **隔离器**：`plain`（开发，unsandboxed 如实标注）/ `docker`（家机可选）/ `appcontainer`（需管理员，本机 untested 如实记录）。
5. **GIT 上传已接线（2026-12-01）**：`src/audit/push.py` `push(bundle_dir, remote, branch, work)`——落盘 bundle/compare + 工地 git 仓库化 + commit + push，回执写 `push-receipt.json`（本地留痕，不入库）。**推送范围**：工具链 + docs + e2e 契约与双签 bundle（含两宿主 public.key）；**永不推**：私钥（`e2e/keys/`）、原始快照（`e2e/golden/`）、本地日志（`logs/`）、push 回执。remote 不传仍保持 disabled 绝不联网。

## 信任口径

网吧/不可信机器上的签名只证明"这把钥匙签过"；真正的保证是**可复现**——同快照 + 同验证器 + 同 Python 版本，两个宿主跑出的判定必须一致（`rerun --compare` / `verify-result` 就是在验这个）。`satisfied ≠ 放行`。
