# 项目迭代计划（Plan）

## 一、目标概述

本计划覆盖当前仓库从 Phase 1（可观测性与接口稳定）到 Phase 3（策略升级）的实施路径，目标是：

1. 保持线上行为稳定、可追踪；
2. 降低 `audio_tune` 单文件复杂度；
3. 为后续策略智能化与平台扩展建立可测试基础。

---

## 二、当前阶段结论

### Phase 1（可观测性与接口稳定）
状态：**已完成**

已落地项：

- 统一事件结构：`event_type / type / ts / request_id / trace_id / source / payload`
- 执行器事件统一与兼容双写（`event_type` + `type`）
- `/api/decision/execute` request_id/trace_id 贯通与回传
- `/api/audio/tune` request_id/trace_id 贯通与回传
- API 统一错误结构：`error.code / error.message`
- 审计字段稳定化（固定 key 集）
- WS 链路一致性与异常一致性测试（retry/timeout/circuit）已覆盖

---

## 三、Phase 2（进行中）：拆分 `audio_tune` Agent

状态：**收尾中（P2-3 已完成）**

### 3.1 已完成拆分（P2-1）

已拆分模块：

- `audio_agent/api/tune/contracts.py`
  - 风格常量与请求默认值
- `audio_agent/api/tune/profile_optimizer.py`
  - profile 默认值/归一化/应用/数值步进
- `audio_agent/api/tune/llm_adapter.py`
  - prompt 解析与 step 调参的 LLM 适配
- `audio_agent/api/tune/orchestrator.py`
  - 迭代流程编排（started/step/completed）
- `audio_agent/api/tune/tools.py`
  - 工具定义与工具执行路由
- `audio_agent/api/tune/prompt_parser.py`
  - 关键词风格解析与空输入回退

`audio_agent/api/audio_tune.py` 已完成接入，当前为“路由 + 组装 + fallback”。

### 3.2 已完成项（P2-2 / P2-3）

#### P2-2 路由进一步瘦身
- [x] 将 `AGENT_TOOLS` 与工具执行下沉到 `audio_agent/api/tune/tools.py`
- [x] 将 `_style_from_prompt` 下沉到 `prompt_parser` 模块
- [x] `audio_tune.py` 聚焦：
  - 入参解析
  - orchestrator 调用
  - 音频输出打包
  - 顶层异常处理

#### P2-3 契约与异常治理
- [x] 统一 LLM 失败机器可读错误码（`llm_missing_api_key`、`llm_http_error`、`llm_parse_failed`、`llm_exception`）
- [x] 回退原因机器可读 + 人类可读并存（`error_code` + `thought`）
- [x] 在 `actions` 与 `upload_tune_step` 事件透传 `error_code`

### 3.3 待完成项（Phase 2 最后收口）

#### P2-4 测试补齐
- [ ] `llm_adapter` 模块级单测：
  - fenced json
  - direct json
  - text kv
  - 非 json fallback
- [ ] `orchestrator` 模块级边界单测（可选补强）
- [ ] `profile_optimizer` 边界单测（可选补强）

---

## 四、Phase 3（待开始）：策略层升级

状态：**未开始**

### P3-1 新策略能力
- [ ] 新增 `ContextAwarePolicy`（保留 `SimplePolicy` 默认）
- [ ] cooldown 抑制重复动作
- [ ] capabilities 过滤不支持动作
- [ ] 冲突动作去重与裁决

### P3-2 灰度开关
- [ ] 在 app/factory 增加策略选择开关
- [ ] 环境变量灰度切换
- [ ] 默认仍走旧策略，确保回归风险可控

### P3-3 语义一致性
- [ ] 统一 history / audit / event 的时间与 request_id 语义
- [ ] 增加 latency_ms 等可观测字段（可选）

---

## 五、Phase 2.5（新增）：调音 Agent 精度优化计划

状态：**计划中（建议紧接 Phase 2 收尾后执行）**

目标：在不破坏现有 API 契约的前提下，提升调音 Agent 的“达标率、稳定性、收敛速度”。

### 5.1 优化方向

#### P2.5-1 多目标评分函数（替代单一响度误差）
- [ ] 在 `orchestrator` 引入统一 score：
  - 响度误差（相对 `target_center_db`）
  - 动态范围误差（`dynamic_span_db`）
  - 频段误差（低频/存在感带）
  - 峰值安全惩罚（防 clipping）
- [ ] 支持按 `style_id` 定义权重（便于风格差异化）
- [ ] 保持返回 `evaluation.fit` 兼容，同时新增 `evaluation.score`

收益：
- 降低“响度达标但听感失真/发闷/刺耳”的误判；
- 使调优目标更接近真实听感和业务要求。

#### P2.5-2 自适应步长与振荡抑制
- [ ] 数值步进由固定步长改为误差驱动步长：
  - 误差大 -> 步长大
  - 误差小 -> 步长小
- [ ] 检测误差符号反复翻转（振荡）时自动缩步
- [ ] 对关键参数设置“单步最大改变量”

收益：
- 提升收敛速度；
- 减少来回抖动导致的过调和听感不稳定。

#### P2.5-3 最佳步回滚（best checkpoint）
- [ ] 每轮保存 `profile + score + features`
- [ ] 若连续 N 轮无提升，触发早停
- [ ] 最终输出历史最优 profile（而非最后一步）

收益：
- 显著降低“最后一步变差”风险；
- 在有限步数下提升最终质量稳定性。

#### P2.5-4 LLM 与数值层协同约束
- [ ] LLM 负责工具选择与方向（tool routing）
- [ ] 数值层负责硬约束（上下限、步长上限、平滑）
- [ ] 对 LLM 输出进行统一 sanitize（非法字段/越界值兜底）

收益：
- 保留 LLM 的语义优势；
- 避免 LLM 直接输出导致的参数跳变和不稳定。

#### P2.5-5 输入类型感知（可选增强）
- [ ] 对输入样本做轻量分类（speech/music/noise-heavy）
- [ ] 根据类型切换权重或初始 profile
- [ ] 输出中增加 `input_profile` 便于审计与复盘

收益：
- 同一风格在不同输入条件下更稳健；
- 减少“同 prompt、不同素材效果差异过大”的问题。

#### P2.5-6 离线评测与回归护栏
- [ ] 建立最小评测集（多风格、多响度、多噪声）
- [ ] 新增回放评估脚本（统一输出 score/fit/steps）
- [ ] 将关键指标纳入 CI 门禁（不低于基线）

收益：
- 让“精度提升”可量化、可回归、可对比；
- 避免主观听感驱动导致的不可控回退。

### 5.2 建议实施顺序

1. P2.5-1 多目标评分
2. P2.5-3 最佳步回滚
3. P2.5-2 自适应步长与振荡抑制
4. P2.5-4 LLM 协同约束
5. P2.5-5 输入类型感知（可选）
6. P2.5-6 离线评测与 CI 护栏

### 5.3 验收标准（量化）

- [ ] 在固定评测集上，`fit=good` 比例较基线提升 ≥ 10%
- [ ] 平均迭代步数不增加或下降（目标：≤ 基线 + 0.3 步）
- [ ] 过调/振荡样本比例下降 ≥ 30%
- [ ] 无 API 契约破坏（`history/actions/evaluation/tuning_profile/audio_base64` 保持兼容）

### 5.4 补充优化方向（新增）

#### P2.5-7 感知一致性优化（Psychoacoustic）
- [ ] 引入 LUFS 近似指标（或等价感知响度代理）作为辅助评分项
- [ ] 增加齿音区（约 4kHz~8kHz）惩罚项，减少“清晰但刺耳”
- [ ] 对风格目标加入“听感保护阈值”（避免过亮/过闷）

收益：
- 让评分更贴近主观听感，而不仅是工程数值达标；
- 降低用户主观“听起来不自然”的反馈。

#### P2.5-8 参数灵敏度建模（Sensitivity Map）
- [ ] 离线估计参数对指标影响矩阵（局部 Jacobian 近似）
- [ ] 调参时优先选择“高收益、低副作用”参数维度
- [ ] 记录不同风格下灵敏度差异并做默认策略表

收益：
- 提升每步调整有效性，减少无效迭代；
- 降低参数互相打架导致的震荡。

#### P2.5-9 不确定性驱动调参（Uncertainty-aware）
- [ ] 对关键特征引入波动估计（方差/置信区间）
- [ ] 高不确定性时自动降步长并增加观测轮次
- [ ] 输出 `confidence` 与 `needs_manual_review` 标志

收益：
- 在噪声大、信号不稳定时减少误调；
- 提升“困难样本”上的鲁棒性。

#### P2.5-10 分阶段优化（Stage-wise Optimization）
- [ ] 阶段1：先做响度与峰值安全收敛
- [ ] 阶段2：再做动态范围与频带平衡微调
- [ ] 阶段3（可选）：风格细节微调与平滑收尾

收益：
- 避免多目标同时优化造成的冲突与抖动；
- 提升整体收敛稳定性与解释性。

#### P2.5-11 影子评估与灰度切换（Shadow Eval）
- [ ] 在线请求并行跑 baseline/new policy（仅返回 baseline）
- [ ] 对比 `fit/score/steps/异常率`，达标后逐步灰度
- [ ] 保留快速回滚开关与版本标记

收益：
- 在不影响线上体验的前提下验证新策略收益；
- 降低策略升级风险。

#### P2.5-12 失败样本归因与闭环修复（Failure Taxonomy）
- [ ] 统一 bad/warn 样本失败标签（欠增益/过压缩/频带失衡/LLM异常等）
- [ ] 建立周度失败分布看板与优先修复队列
- [ ] 将高频失败标签回灌到规则与提示工程

收益：
- 将“模糊的精度问题”转为可运营的工程问题；
- 提升迭代效率与命中率。

#### P2.5-13 可解释输出与策略档位（产品侧）
- [ ] 返回结构化 reason codes（为什么这样调）
- [ ] 增加保守/标准/激进三档调优策略
- [ ] 在前端展示可解释摘要，支持用户确认

收益：
- 提高用户信任度与可控性；
- 降低“黑盒调音”带来的阻力。

### 5.5 仅文本大模型场景（新增，成本受限优先）

#### P2.5-14 Text-LLM 驱动 DSP（无音频大模型）
- [ ] 明确架构：文本大模型只负责决策（tool/args），不直接处理波形
- [ ] DSP 执行仍由本地链路完成（增益/压缩/EQ/门限/降噪）
- [ ] 维持现有 fallback（LLM 失败 -> 数值策略）

收益：
- 无需购买音频生成/增强大模型也可持续提升效果；
- 与当前工程架构高度兼容，改造风险低。

#### P2.5-15 降本调用策略（少调用、短上下文）
- [ ] 仅在 step=1 或“连续 N 步未改善”时调用 LLM
- [ ] 其余步骤走数值优化
- [ ] 精简 prompt 与历史窗口（仅最近 2~3 步摘要）

收益：
- 显著降低 token 消耗与响应延迟；
- 保留关键节点的语义决策能力。

#### P2.5-16 结构化输出强约束（JSON Schema / function-call 优先）
- [ ] 固定输出字段：`thought/tool/args`
- [ ] tool 枚举与参数类型校验
- [ ] 非法输出触发一次重试，仍失败则回退数值策略

收益：
- 提升可执行率与稳定性；
- 减少因解析失败导致的无效迭代。

#### P2.5-17 经验检索增强（RAG-lite，无需训练）
- [ ] 建立本地案例库：`style + features + profile + fit/score`
- [ ] 每次决策前检索 Top-K 相似案例拼入上下文
- [ ] 高质量案例优先、失败案例可用于反例提示

收益：
- 在不训练模型的情况下提升一致性；
- 降低 LLM 随机性与“同题不同解”问题。

#### P2.5-18 分级模型路由（按难度升级）
- [ ] 默认使用低成本模型
- [ ] 满足任一条件升级高能力模型一次：
  - 连续 2 步 score 无提升
  - 振荡/越界频发
  - 用户指定“质量优先”
- [ ] 升级失败自动回落

收益：
- 在成本可控前提下提高难例命中率；
- 避免全量请求都用高价模型。

#### P2.5-19 成本与效果联合门禁
- [ ] 新增观测指标：`llm_calls_per_request`、`tokens_per_request`、`cost_estimate`
- [ ] 将成本指标纳入回归报告，与 `fit/score/steps` 联合评估
- [ ] 设定预算阈值（超阈自动降级策略）

收益：
- 防止“精度提升但成本失控”；
- 支持业务侧按预算动态调参。

---

## 六、测试与CI计划

### 6.1 测试分层

1. 核心契约测试（必须）
   - `tests/test_decision_governance_api.py`
   - `tests/test_audio_tune_upload_api.py`
   - `tests/test_api_events_notify.py`
2. 链路一致性测试（必须）
   - `tests/test_ws_request_id_trace_integration.py`
   - `tests/test_phase1_exception_consistency.py`
3. 模块单测（Phase 2 补齐）
   - 新增 `tests/test_tune_llm_adapter.py`
   - 新增 `tests/test_tune_orchestrator.py`
   - 新增 `tests/test_tune_profile_optimizer.py`

### 6.2 执行命令建议

最小回归：

```bash
PYTHONPATH=$PWD pytest -q \
tests/test_api_events_notify.py \
tests/test_decision_governance_api.py \
tests/test_audio_tune_upload_api.py \
tests/test_ws_request_id_trace_integration.py \
tests/test_phase1_exception_consistency.py
```

全量：

```bash
PYTHONPATH=$PWD pytest -q
```

---

## 七、里程碑与验收

### M1（Phase 1）
状态：**完成**

- [x] 事件模型统一
- [x] request_id 链路打通
- [x] 错误结构统一
- [x] 审计字段稳定化
- [x] WS 与异常一致性测试覆盖

### M2（Phase 2）
状态：**收尾中**

验收标准：

- [x] `audio_tune.py` 主体模块化拆分完成
- [x] 异常治理（P2-3）完成并透传 `error_code`
- [x] API 契约兼容通过
- [~] `llm_adapter` 模块级单测待补齐

### M2.5（Phase 2.5）
状态：**计划中**

验收标准：

- [ ] 多目标评分上线并可配置权重
- [ ] 最佳步回滚与早停机制上线
- [ ] 自适应步长机制上线并通过回归
- [ ] 感知一致性与分阶段优化至少一项落地
- [ ] 影子评估数据达到灰度门槛
- [ ] 文本大模型降本策略生效（LLM 调用次数/请求下降）
- [ ] 精度指标达到 5.3 的量化门槛

### M3（Phase 3）
状态：**未开始**

验收标准：

- [ ] 新策略可灰度启用
- [ ] 默认行为与旧版兼容
- [ ] cooldown/capabilities/冲突裁决有效

---

## 八、风险与应对

1. 风险：拆分过程中字段变更导致前端兼容问题  
   应对：先保留旧字段，新增字段双写；用契约测试锁定关键结构。

2. 风险：LLM 适配逻辑拆分后回退路径失效  
   应对：为 `llm_adapter` 添加失败路径单测，并保留 numeric fallback。

3. 风险：策略层升级引起动作抖动  
   应对：灰度开关 + 回归对比 + 审计观测。

4. 风险：精度优化后计算成本上升导致响应变慢  
   应对：引入分层开关（baseline/advanced），并在 CI 中加入耗时基线监控。

5. 风险：感知指标（如 LUFS 近似）与工程指标冲突  
   应对：采用分层评分（硬约束优先，感知项次之）并做权重可配置。

6. 风险：影子评估结论不稳定（样本偏差）  
   应对：延长观测窗口，分场景统计（设备/噪声/风格）后再灰度。

7. 风险：仅文本大模型场景下 token 成本不可控  
   应对：限制调用频次、缩短上下文、启用分级模型路由与预算阈值。

---

## 九、下一步执行清单（本周）

- [ ] 新增 `tests/test_tune_llm_adapter.py`
- [ ] 新增 `tests/test_tune_orchestrator.py`（可选补强）
- [ ] 新增 `tests/test_tune_profile_optimizer.py`（可选补强）
- [x] 更新 `docs/audio_tune.md` 的异常治理与 `error_code` 透传说明
- [x] 更新 `docs/error_codes.md` 的 tune 小节
- [x] 更新 `docs/event_schema.md` 的 `upload_tune_step.error_code` 字段说明
- [ ] 补充 Phase 2.5 设计草案（score 公式、早停策略、回滚条件）
- [ ] 确认评测集样本与精度基线（用于后续量化验收）
- [ ] 增加“感知一致性优化”实验设计（LUFS 近似 + 齿音惩罚）
- [ ] 增加“分阶段优化”原型方案与 A/B 评测计划
- [ ] 建立失败样本归因标签规范（failure taxonomy）
- [ ] 增加 Text-LLM 降本实验：调用门限、上下文裁剪、模型分级路由
