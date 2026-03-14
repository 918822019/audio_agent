

---

### Phase 2.5 调音 Agent 精度优化（深度细化）

#### [P1] P2.5-1 多目标评分函数（The Loss Function）

* **核心逻辑**：不再只看 `avg_rms_db`。定义一个 $Score$（越低越好/误差越小越好）。
* **响度权重 ($w_1$)**：目标响度与当前响度的差值。
* **动态权重 ($w_2$)**：如果 `dynamic_span_db` > 18dB，增加惩罚项，引导 Agent 使用压缩器。
* **峰值惩罚 ($w_3$)**：如果 `peak_db` > -1dB，施加极高权重的惩罚，防止削波。


* **验收标准**：在日志中能看到每一步的 `combined_score`，且该分数能真实反映音质趋势。

#### [P1] P2.5-3 最佳步回滚与早停（Best Checkpoint）

* **回滚逻辑**：`orchestrator` 维护一个 `best_step_state` 变量。如果在第 5 步得分最高，而第 8 步（最后一步）因为 LLM 尝试 EQ 导致分数下降，系统最终应输出第 5 步的 `profile`。
* **早停条件**：
1. `fit == good` 且连续两轮 $Score$ 波动率 < 1%。
2. 检测到参数进入“边界死循环”。


* **验收标准**：接口返回的 `tuning_profile` 是过程中的“最优解”，而非“最后解”。

#### [P2] P2.5-2 自适应步长与振荡抑制

* **动态步长**：当 $|error\_db| > 10$ 时，增益步长设为 3dB；当 $|error\_db| < 3$ 时，步长收缩至 0.5dB。
* **振荡检测**：如果 `gain_db` 在连续三轮内出现 $[+2, -2, +2]$ 这种符号翻转，强制锁定该参数或大幅衰减步长。
* **验收标准**：复杂样本的迭代曲线从“锯齿状”变为“平滑收敛”。

#### [P2] P2.5-4 LLM 与数值层协同约束（Sanitizer）

* **防幻觉层**：LLM 即使在 JSON 里传了 `gain_db: 100`，`profile_optimizer` 必须根据 `AGENT_LIMITS` 强制拦截并修正为 20。
* **工具校验**：如果 LLM 调用了不存在的工具，自动退回到 `adjust_all` 的数值稳态逻辑。

---

### Phase 3 & 4 策略增强与护栏（落地规划）

#### [P1] ContextAwarePolicy 长期行为验证

* **验证重点**：同一个用户的 RequestID 在 1 小时内多次调音，Agent 是否能“记住”上一次的偏好（如：用户总是嫌低音太重）。
* **存储策略**：采用 Redis TTL（如 24h）存储 `user_preference_vector`，避免数据库膨胀。

#### [P1] P2.5-6 & Phase 4 离线评测集与 CI 门禁

* **评测集构成**：
* `std_speech.wav`（标准人声）
* `low_gain_noisy.wav`（低增益嘈杂）
* `high_dynamic_music.wav`（大动态背景音）


* **CI 护栏脚本**：每次 PR 运行 `python manage.py run_benchmark`。
* **门禁硬指标**：
1. **Regression**: 现有样本的 $Score$ 不允许下降。
2. **Efficiency**: 平均收敛步数不得增加 > 10%。
3. **Stability**: 非 JSON 回退成功率必须为 100%。




、