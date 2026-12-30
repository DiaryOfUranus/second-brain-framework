# CHANGELOG — second-brain-framework

> **当前版本：v0.4.1**（与 `second-brain-framework/SKILL.md` frontmatter `version` 一致·此处为唯一版本史）。
> 子技能 `skills/*/SKILL.md` 各有独立版本号（1.x 系）——那是各子技能自己的沿革，与本框架版本**不是同一坐标系**，勿对表。
> 正文中出现的历史版本号（如「v0.3.3 起」「v0.3.6 修」）均为**沿革注记**，非当前版本声明。

## v0.4.1（2026-12-30）

- **外联/合规风险面清零**：承外部威胁捕获扫描「违规风险（8.3.10：隐式功能与指令指定境外闭源模型）」告警，对 `skills/markitdown-skill` 做本地化收敛——`scripts/batch_convert.py` 升为纯本地转换，**移除** `--llm-model`／`--docintel-endpoint` 两个可选外联参数及其 `OpenAI()` 客户端初始化；`references/reference.md` 与 `references/USAGE-GUIDE.md` 清除全部 `gpt-4`／`gpt-4o`／`api.openai.com`／`cognitiveservices.azure.com` 示例，仅保留「本地自托管或合规批准端点」文字口径且不提供外部客户端构造示例；子技能版本 `1.0.1 → 1.0.2`；主 `SKILL.md` compatibility 明确「随包脚本纯本地、外部端点须用户自行合规配置」。
- **核验**：子技能树 `gpt-|openai|cognitiveservices|api.openai` 全量 grep 命中 0；`meta/run_all_selftests.py --selftest`、`tools/assemble.py --check-only`、`tools/doctor.py` 全绿。

## v0.4.0（2026-12-30）

- **外部 Skill 互鉴吸收协议入版**：新增 `references/external-skill-absorption.md`（一手源实读／自底向上全量对表／映射不替代＋终审权不外包／安全三步／adopt-adapt-reject-ask 单一 verdict／四组运行时解耦范式），并在 SKILL.md 质量门增「同波次派发前文件归属冲突预检」项。
- **自指仿真纪律（EXPERIMENTAL）与三件机械件**：新增 `references/selfref-simulation-discipline.md`（两层分列、显标层次、同名异层禁互引、外部代持四条件与三段体、功能仿真≠本体涌现），随包 `meta/selfref_monthly_metrics.py`、`meta/two_layer_guard.py`、`meta/r_proxy_ledger.py`；连同 `meta/swarm_conflict_guard.py` 共四件 stdlib-only 机械件，均支持 `SB_BRAIN` 覆盖脑根、带 B1 红翻转自测并登记入 `meta/run_all_selftests.py` MANIFEST。
- **脱敏基线清零**：清理历史基线中 3 处残留私有实例标识与 2 处私有产品名示例，改为通用表述；`python tools/assemble.py --check-only` 复验＝0 残留。新增文档与四件机械件不含私有标识、私有路径或私有脑内容。
- **验证**：四件 `--selftest` 5/5＋4/4＋7/7＋7/7 PASS；隔离沙箱红绿双测 10/10 PASS（净样本零误报、脏样本必命中）；`meta/run_all_selftests.py --selftest` 全绿。

## v0.3.9（2026-11-09）

- **SECURITY 披露批入版**：新增根级 `SECURITY.md`（历史 commit 中 scrub.py 硬编码映射之披露·现行树与 v0.3.6+ 已修净·历史透明保留·全历史扫描无 token 入库）；CHANGELOG 补披露注记；双语 README 顶部加披露指针。功能面无变更（承 2026-11 外部安全审阅·B 案「保留历史＋披露」）。

## SECURITY 披露注记（2026-11-05，不入版）

- 承 2026-11 外部安全审阅：`288463d` 之前的**历史 commit** 中 `tools/scrub.py` 曾内嵌硬编码脱敏映射（维护者实例名／协作者代号／本机路径）。现行树与 v0.3.6+ 发行包已修净（映射外置 `scrub_local.json`·gitignored·fail-closed）；**git 历史有意保留不改写**（透明优先·全历史扫描证实无任何 token 入库）。详见 [SECURITY.md](SECURITY.md)。

## v0.3.8（2026-11-03）

- **承诺与随包件对齐**：SKILL.md 会话清单三条（session_extract∥run_guarded∥second_opinion）与工具集段显式标注「私有脑资产·纯净包不随附」——照文档执行不再在私有件处中断，每条给出纪律等价执行法。
- 新增本 CHANGELOG（版本单一权威源·消除「版本信息互相冲突」）。

## v0.3.7（2026-11-02）

- 承外部评测三低分项（功能完整性∥输出准确性∥开箱即用）：钩子改名 `post-commit.sh` 可随包（七处文档同步）；成熟度表刷新并新增「需自建」档；构建器五闸（根 SKILL∥零黑名单∥零前缀残留∥零断链∥钩子随包）。

## v0.3.6（2026-11-02）

- 安全修复批（承外部报告五案全成立）：upgrade_pack import 路径穿越双闸；scrub 私标识映射外置 `scrub_local.json`（fail-closed）；post-commit 脑检 `mkdir .state` 修静默失效；brain_check 尊重 `SB_BRAIN`；布局重对齐；LICENSE 去重。

## v0.3.5 / v0.3.4（2026-10-14/15）

- 写器公共件跟进 v1.4∥v1.3（逐字节采纳上游·selftest 20/20∥17/17）。

## v0.3.3（2026-10-13）

- 零学习协议（capability_briefing 自扫描）；避坑指南 15 条反模式；统一报错四段式；写器公共件收敛。

## v0.3.0 — v0.3.2

- 初版开源纯净包谱系（复制＋脱敏编排、五层协议、GIR/CRL schema）。
