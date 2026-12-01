# 施工进度

| 阶段 | 状态 | 验收结果 | 备注 |
|---|---|---|---|
| N0 环境恢复 | 完成 | 恢复包 verify 完整、还原复算 0 问题 | U 盘为 L:（交接书写 H:）；Win11 / 非管理员 |
| P1 契约与 schema | 验收通过 | 两次 stdout 一致，rc=[0,0] | v3 模板、4 份 schema、校验器、变异/验收脚本 |
| P2 运行时核心 | 验收通过 | 两次 stdout 一致，rc=[0,0] | 规范化/签名/运行时/证据门/工具日志；D-001 已修 |
| P3 验证器 ×8 + 夹具 | 验收通过 | 两次 stdout 一致，rc=[0,0] | 8 golden 全 pass、8 变异全抓；D-002 已修（夹具 kind 归一化） |
| P4 宿主适配器 | 验收通过（家机复验 18:0x） | 两次 stdout 一致，rc=[0,0] | plain + appcontainer 四探针全过（真隔离）；docker 未装如实 untested；D-003 / D-005（九层 a–i）已修 |
| P5 安装器 | 验收通过 | 两次 stdout 一致，rc=[0,0] | audit.py 六子命令 + env.lock.json；人工清单如实含 codex/docker |
| P6 双宿主双签层 | 验收通过 | 两次 stdout 一致，rc=[0,0] | 原 Codex 交叉核对层按用户决议升级为双签汇总层（override 已记日志） |
| P7 端到端 | 验收通过 | 两次 stdout 一致，rc=[0,0] | run 串真实 8 验证器 rollup=satisfied；双签复核 dual_signed=true；U 盘镜像可移植复跑；D-004 已修（镜像滞后） |
| HOSTB 宿主B接入 + Codex 编排 | 验收通过 | accept_codex 两遍复现一致（11m25s / 18m04s） | 冒烟逐字 42 / golden 12 pass / c003 变异判 fail（防编造）/ verdicts_sha256 与 plain 一致 |

## 双签达成（2026-12-01 18:33，e2e 固化产物）

- run_id `c93d5c179063083c`（＝sha256({contract,target})[:16]，确定性）：host-a（开发机同机临时代跑）+ host-b（家机 Codex 编排 gpt-6.2-astra）各 12 条全 pass、rollup=satisfied。
- `verify-result`：**dual_signed=true**，两宿主签名验证通过，四项比对全 equal（contract/target/rollup/verdicts），keyid 互异；`rerun --compare`：equal=true。
- host-a 为临时代跑（environment 同机指纹可见），下次网吧机真跑写入同名目录自然覆盖，bundle 重新汇总为真跨机双签（HOSTB 文档 §3 冻结）。

## 缺陷台账（5 / 5 已修）

| ID | 症状 | 根因 |
|---|---|---|
| D-001 | P2 golden 锚点不等、P-005 越界 | runtime.allowed 漏清单自身；锚点应取写入前哈希 |
| D-002 | P3 八变异全漏 | 验收脚本把带连字符条款 ID 传给夹具，变异体实为 golden |
| D-003 | P4 appcontainer 探测矛盾 | userenv API 是 HRESULT（0=成功）判反；c_void_p NULL 判定；DeriveSid 纯派生不验 profile |
| D-004 | P7 可移植性失败 | L 盘镜像缺 P3 验证器（同步只拷当轮改动）；对齐检查扫 L 盘却跑 C 盘漏检。修正：每阶段 done 前全量同步 + diff 比对 |
| D-005 | appcontainer 四探针卡 0xC0000135（家机九层逐修，详 P4 变更记录） | a caps 零长数组 / b HRESULT 带符号 / c Reserved 类型 / d 属性常量 / e 授权清单 / f 管道 HANDLE / g 授权缺执行权 / h **目录级继承 ACE 不传播到已存在子文件**（核心：os.walk 逐项授权修）/ i 启动器提示行容错；另 codex exec 非 TTY stdin 挂死（stdin=DEVNULL） |

## 端到端怎么跑（宿主 B 三步，见 README.md）

```
python audit.py install --source <U盘工地> --target C:\audit\work-b
python audit.py run --contract <contract.json> --snapshot <dir> --out <results> --key-dir <keys\b> --host host-b
python audit.py verify-result --run-dir <results\<CT>\<run_id>>
```

## 流程口径（用户 2026-12-01 决议，冻结）

1. 模型不签名、不填表：签名由运行时 ssh-keygen 完成，判定由验证器吐 JSON，模型只跑腿。
2. 双签 = 双宿主各跑各签 + 三向比对（判定/契约/快照哈希 + rollup + keyid 互异），threshold=2。
3. P1/P2 已验收产物未动一行；双签做独立汇总层。
4. 里程碑按序验收，未通过禁止强行开启下阶段（P6 跳 P5 属用户决议一次性例外）。
5. 每阶段 done 前 C↔L 全量同步并 diff 比对（D-004 教训）。

## 假设与待人工

- ~~家机真实接入双签~~ **已完成（2026-12-01）**：host-b Codex 编排 12 pass + dual_signed=true（见上）。
- host-a：当前为家机同机临时代跑，下次网吧机真跑写入同名目录自然覆盖后 bundle 重新汇总。
- GIT 远端接线：push.py 接口保留默认 disabled，**待填 remote URL**（用户提供）。
- 真实 M2 契约须补厂商快照 ID（e2e 元数据 model_snapshot="unpinned" 如实标注）。
