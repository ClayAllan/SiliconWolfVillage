# SiliconWolfVillage 初始代码审计与修复记录

- 审计基线：`main` @ `d7c1f03a8eb489143c7b38b488215afdae9b3db5`
- 审计日期：2026-12-02
- 修复分支：`fix/audit-2026-12-02`
- 范围：静态源码审查、现有测试审查、定向回归测试；未进行真实第三方模型调用或生产数据写入。

## 本轮修复

| ID | 发现 | 修复 |
|---|---|---|
| SWV-AUD-001 | 仅回放房间释放时引用未导入的 `nullcontext` | 补充导入并增加无服务房间释放测试 |
| SWV-AUD-002 | 独立回放房间释放路径缺少专项回归测试 | 增加 `service=None` 的历史回放房间释放测试 |
| SWV-AUD-003 | 存档可携带不可信归档目录名，记录器未限制路径边界 | 校验 game_id / basename；拒绝路径分隔符与 symlink；记录文件限定为本局目录直接子项 |
| SWV-AUD-004 | 魔术师交换后，预言家、守卫、女巫、摄梦人、狼美人的实际目标、狼队自刀识别与复盘记录不一致 | 统一夜间号码牌映射；技能历史和作战板保存实际玩家；按实际目标识别自刀；复盘同时显示号码牌与实际玩家；查验反伤结算也映射 |
| SWV-AUD-005 | 死亡狼人可能继续通过共享房间看到狼队身份和作战板 | 共享房间复用单人视角的存活/最后行动权限谓词 |
| SWV-AUD-006 | 公开证据已读游标列表成员查询低效，未展示事件 ID 可无界增长 | 游标转集合；未展示 ID 仅保留最多64个代表项，并单独记录总数 |
| SWV-AUD-007 | 模型请求信号量等待时间未计入硬超时 | 使用单一 monotonic deadline 计算排队和 HTTP 等待剩余预算 |
| SWV-AUD-009 | 丘比特跨阵营情侣的动态胜利目标未明确写入硬事实账本 | 按动态第三方集合生成胜利目标事实 |
| SWV-AUD-011 | 部署 Smoke 期望标记与应用实际标记不一致 | 对齐当前应用构建标记 |
| SWV-AUD-012 | 归档源码 SHA256 使用 storage 子目录作为项目根，且文件名未映射真实包路径 | 为每个源文件建立仓库相对路径映射并增加哈希回归测试 |

## 本轮回归覆盖

- 恶意存档目录名、游戏编号、绝对路径、相对路径穿越及符号链接；
- 回放专用房间释放；
- 死亡狼人最后行动期间及结束后的权限边界；
- 魔术师交换下预言家、守卫、女巫、摄梦人、狼美人目标及恶灵骑士反伤；
- 魔术师交换后狼队自刀识别、作战板目标与复盘目标一致性；
- 多观众展示帧仅构建普通/全知两份公开日志，并共享普通观众的日志链；
- 丘比特动态第三方胜利目标；
- 模型请求排队时间计入总超时；
- 长证据列表的未展示事件 ID 上限；
- 归档源码哈希路径。

## 暂缓 / 需要进一步设计

| ID | 发现 | 暂缓原因 |
|---|---|---|
| SWV-AUD-008 | 多观众展示帧捕获的规模化性能成本 | 已完成公开日志与私有推理日志的增量投影/哈希链打包，并建立离线基准；15,000 条历史下无变化捕获与追加捕获的 P50 较原始实现分别降低约 63%–78% 和 59%–76%；详见 [增量捕获性能报告](2026-12-02-display-replay-performance.md) |
| SWV-AUD-010 | v6 存档完整 Schema 验证不足 | 独立工作包补齐 12 席角色/记忆/技能 Schema、跨字段一致性、旧 v6 安全派生、凭证与 JSON 限额校验，并统一上传/读取入口；见 [v6 存档 Schema 与迁移说明](2026-12-02-save-schema.md) |
| SWV-AUD-013 | 缺少 LICENSE / CONTRIBUTING / SECURITY 治理文件 | 需由仓库 Owner 决定采用的许可证与安全披露流程 |
| 规则决策 | 白天死亡触发连环技能与胜负判定的先后顺序 | 属于玩法规则，不由代码审计擅自改变 |

## 验收边界

- 本 PR 不直接合并到 `main`。
- GitHub Actions 的 Python 3.11/3.12 全量测试与 wheel 构建须通过。
- 合并前需复核实际 PR HEAD，尤其是存档路径边界、观战权限及魔术师技能结算。
- “本轮修复”表示代码与回归用例已提交；CI 和独立复审通过前不视为正式验收。


## SWV-AUD-013 status update — 2026-12-02

The contribution and security-governance drafts have now been prepared in the repository:
- `CONTRIBUTING.md`: development setup, test expectations, focused PR workflow, review gates, and privacy/security expectations.
- `SECURITY.md`: private vulnerability-reporting guidance, sensitive areas, safe reproduction expectations, and coordinated-disclosure handling without an unsupported response-time promise.
- `README.md`: links to both policies and an explicit notice that no license has been selected.

**License remains unresolved and is intentionally not included.** The repository Owner must select and authorize a license before a LICENSE file is added. This PR does not grant or imply an open-source license.


## 真人入座验收覆盖补充 — 2026-12-02

真人行动已具备引擎与 Streamlit 控件层的自动化覆盖。新增的专项覆盖补足标准板子上的预言家查验、守卫守护、女巫毒药/解药、猎人开枪表单与引擎结算。线上实战仍需真人在 Streamlit Cloud 中使用自己的 API Key 完成；离线测试不等同于真实模型长局验收。


## SWV-AUD-013 governance status — 2026-12-02

**Partial closure; the original finding is not fully closed.**

- `CONTRIBUTING.md` and `SECURITY.md` were added and merged in PR #51.
- The README links both policies and explicitly states that no repository license has been selected.
- The LICENSE decision remains deferred to the repository Owner. No license file is added and no reuse permission is implied.
- The remaining action is only the explicit Owner license selection; do not keep describing CONTRIBUTING/SECURITY as missing.

## Current live acceptance status — 2026-12-02

PR #52 added offline human-skill engine/UI coverage and a manual online acceptance checklist. The latest main snapshot is `e360815155a3f2c14a3a076613a680708bda86ab`; run #46820351608 passed 311 tests and wheel build on Python 3.11, 3.12, and 3.14. Deployment smoke #46820492246 confirmed the exact READY marker and HTTP 200. These results do **not** establish live human-gameplay or browser save import/export/restore acceptance; that work remains tracked by Issue #53.
