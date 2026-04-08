# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：audio_agent/judgement/actions.py
from typing import Dict, Any, List, Callable, Optional
from collections import deque
import time
import threading
import hashlib
import json
import uuid


# 类 `Action`：自动注释模板，需补充详细说明（Google 风格）。
class Action:
    """
    轻量动作对象。

    用于在执行器内部和外部结果中统一表示“动作名 + 参数”。
    """

    def __init__(self, name: str, params: Dict[str, Any] | None = None):
        """执行 `__init__` 相关逻辑。自动生成注释，请校验并补充。
        
        Args:
            name (Any): 参数说明。
            params (Any): 参数说明。
        
        Returns:
            None: 无返回值。
        """
        self.name = name
        self.params = params or {}

    def __repr__(self):
        """执行 `__repr__` 相关逻辑。自动生成注释，请校验并补充。
        
        Returns:
            Any: 返回值说明。
        """
        return f"Action(name={self.name!r}, params={self.params!r})"


# 类 `ActionExecutor`：自动注释模板，需补充详细说明（Google 风格）。
class ActionExecutor:
    """
    动作执行器（含治理能力）。

    提供以下核心能力：
      1) 幂等去重（idempotency cache）
      2) 重试（max_retries）
      3) 超时（timeout_ms）
      4) 熔断（连续失败阈值 + 打开窗口）
      5) 审计日志（audit）
      6) 事件通知（notifier，统一结构）

    设计目标：
      - 在“可执行动作”之上叠加工程治理能力；
      - 保持 API 调用方简单（execute(action, options)）；
      - 出错可追踪、可观测、可回放。
    """

    def __init__(
        self,
        notifier: Optional[Callable[[Dict[str, Any]], None]] = None,
        *,
        idempotency_ttl_seconds: int = 120,
        audit_buffer_size: int = 2000,
        circuit_fail_threshold: int = 5,
        circuit_open_seconds: float = 20.0,
        default_timeout_ms: int = 1500,
        default_max_retries: int = 1,
    ):
        # 历史成功动作（简单列表，便于 UI/测试查看）
        """执行 `__init__` 相关逻辑。自动生成注释，请校验并补充。
        
        Args:
            notifier (Any): 参数说明。
        
        Returns:
            None: 无返回值。
        """
        self.history: List[Action] = []

        # 外部通知函数（例如 WS 事件广播）
        self.notifier = notifier

        # 幂等缓存 TTL（秒）
        self.idempotency_ttl_seconds = max(10, int(idempotency_ttl_seconds))

        # 默认执行超时与重试参数
        self.default_timeout_ms = max(100, int(default_timeout_ms))
        self.default_max_retries = max(0, int(default_max_retries))

        # 幂等缓存结构：
        # key -> {"ts": timestamp, "name": "...", "params": {...}}
        self._idem_cache: Dict[str, Dict[str, Any]] = {}

        # 审计日志，固定大小环形缓冲，最新在左侧
        self._audit: deque = deque(maxlen=max(100, int(audit_buffer_size)))

        # 锁：保护 _idem_cache / _audit 等并发写
        self._lock = threading.Lock()

        # 熔断状态
        self._consecutive_failures = 0
        self._circuit_fail_threshold = max(1, int(circuit_fail_threshold))
        self._circuit_open_seconds = max(0.01, float(circuit_open_seconds))
        self._circuit_open_until = 0.0

    def _now(self) -> float:
        """返回当前 Unix 时间戳（秒）。"""
        return time.time()

    def _safe_int(self, value: Any, default: int, min_value: int) -> int:
        """
        安全 int 解析并钳制最小值。

        用于 timeout/max_retries 等外部输入参数保护。
        """
        try:
            parsed = int(value)
        except Exception:
            parsed = int(default)
        return max(min_value, parsed)

    def _emit(self, event: Dict[str, Any]) -> None:
        """
        发事件（统一结构 + 向后兼容 type 字段）。

        归一化字段：
          - event_type / type
          - request_id / trace_id
          - ts / source / payload

        若 notifier 不可用或发送异常，静默忽略，不影响执行主流程。
        """
        try:
            if self.notifier is None:
                return

            raw = dict(event or {})
            event_type = raw.get("event_type") or raw.get("type") or "unknown_event"
            request_id = str(raw.get("request_id") or uuid.uuid4().hex)
            trace_id = str(raw.get("trace_id") or request_id)
            ts = float(raw.get("ts") or self._now())
            source = str(raw.get("source") or "decision.executor")

            payload = raw.get("payload")
            if not isinstance(payload, dict):
                payload = {
                    k: v
                    for k, v in raw.items()
                    if k
                    not in {
                        "event_type",
                        "type",
                        "request_id",
                        "trace_id",
                        "ts",
                        "source",
                    }
                }

            normalized = {
                "event_type": str(event_type),
                "type": str(event_type),  # 兼容旧消费者
                "request_id": request_id,
                "trace_id": trace_id,
                "ts": ts,
                "source": source,
                "payload": payload,
            }
            self.notifier(normalized)
        except Exception:
            pass

    def _stable_hash(self, action: Dict[str, Any]) -> str:
        """
        生成动作稳定哈希，用于默认幂等键。

        仅基于:
          - action.name
          - action.params
        且 JSON 序列化时 sort_keys=True，保证字段顺序不影响哈希。
        """
        payload = {
            "name": action.get("name", "unnamed"),
            "params": action.get("params", {}) or {},
        }
        raw = json.dumps(
            payload, sort_keys=True, ensure_ascii=False, separators=(",", ":")
        )
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    def _cleanup_idem_cache(self) -> None:
        """
        清理过期幂等缓存项。

        策略：当前时间 - 缓存时间 > TTL 即删除。
        """
        now = self._now()
        expired = []
        for k, v in self._idem_cache.items():
            if now - float(v.get("ts", 0.0)) > self.idempotency_ttl_seconds:
                expired.append(k)
        for k in expired:
            self._idem_cache.pop(k, None)

    def _record_audit(self, item: Dict[str, Any]) -> None:
        """
        写入一条审计日志（线程安全）。

        日志采用 deque.appendleft，保证最新记录在最前。
        """
        with self._lock:
            self._audit.appendleft(item)

    def get_audit_logs(
        self,
        limit: int = 200,
        status: Optional[str] = None,
        action_name: Optional[str] = None,
        request_id: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """
        查询审计日志，支持多条件过滤。

        参数:
          limit: 返回最大条数
          status: 按状态过滤（succeeded/failed/rejected/deduplicated）
          action_name: 按动作名过滤
          request_id: 按请求 ID 过滤

        返回:
          过滤后的日志列表（最多 limit 条，按时间倒序）。
        """
        with self._lock:
            items = list(self._audit)

        def _match(it: Dict[str, Any]) -> bool:
            """执行 `_match` 相关逻辑。自动生成注释，请校验并补充。
            
            Args:
                it (Any): 参数说明。
            
            Returns:
                Any: 返回值说明。
            """
            if status and str(it.get("status")) != str(status):
                return False
            if action_name:
                act = it.get("action")
                act_name = None
                if isinstance(act, dict):
                    act_name = act.get("name")
                if str(act_name) != str(action_name):
                    return False
            if request_id and str(it.get("request_id")) != str(request_id):
                return False
            return True

        filtered = [x for x in items if _match(x)]
        return filtered[: max(1, int(limit))]

    def get_circuit_state(self) -> Dict[str, Any]:
        """
        获取当前熔断状态快照。

        返回字段：
          - is_open: 是否处于熔断打开期
          - open_until: 打开截止时间戳
          - open_remaining_ms: 剩余打开时长（毫秒）
          - consecutive_failures: 当前连续失败次数
          - fail_threshold: 打开阈值
          - open_seconds: 打开窗口秒数
        """
        now = self._now()
        is_open = now < self._circuit_open_until
        if not is_open and self._consecutive_failures > 0:
            self._consecutive_failures = 0
        return {
            "is_open": is_open,
            "open_until": self._circuit_open_until,
            "open_remaining_ms": max(0.0, (self._circuit_open_until - now) * 1000.0),
            "consecutive_failures": self._consecutive_failures,
            "fail_threshold": self._circuit_fail_threshold,
            "open_seconds": self._circuit_open_seconds,
        }

    def _circuit_is_open(self) -> bool:
        """判断熔断器当前是否打开。"""
        return self._now() < self._circuit_open_until

    def _open_circuit(self, *, request_id: str, trace_id: str) -> None:
        """
        打开熔断器，并发出 decision_circuit_open 事件。
        """
        self._circuit_open_until = self._now() + self._circuit_open_seconds
        self._emit(
            {
                "event_type": "decision_circuit_open",
                "request_id": request_id,
                "trace_id": trace_id,
                "payload": {
                    "open_until": self._circuit_open_until,
                    "failures": self._consecutive_failures,
                },
            }
        )

    def _execute_once(self, action: Dict[str, Any], timeout_ms: int) -> Action:
        """
        执行一次动作（单次尝试，不含重试逻辑）。

        当前默认实现是“模拟执行 + 入 history”：
          - 立即构造 Action 对象；
          - 若本次耗时 > timeout_ms 则抛 TimeoutError；
          - 成功则追加到 history。

        该方法可在测试中 monkeypatch，用于模拟失败/超时场景。
        """
        started = self._now()
        a = Action(action.get("name", "unnamed"), action.get("params", {}))
        elapsed_ms = (self._now() - started) * 1000.0
        if elapsed_ms > timeout_ms:
            raise TimeoutError(f"action timeout: {elapsed_ms:.1f}ms > {timeout_ms}ms")
        self.history.append(a)
        return a

    def _resolve_execute_options(
        self,
        action: Dict[str, Any],
        options: Dict[str, Any],
    ) -> Dict[str, Any]:
        """执行 `_resolve_execute_options` 相关逻辑。自动生成注释，请校验并补充。
        
        Args:
            action (Any): 参数说明。
            options (Any): 参数说明。
        
        Returns:
            Any: 返回值说明。
        """
        request_id = str(options.get("request_id") or uuid.uuid4().hex)
        trace_id = str(options.get("trace_id") or request_id)
        timeout_ms = self._safe_int(
            options.get("timeout_ms"),
            self.default_timeout_ms,
            100,
        )
        max_retries = self._safe_int(
            options.get("max_retries"),
            self.default_max_retries,
            0,
        )
        idem_key = str(options.get("idempotency_key") or self._stable_hash(action))
        return {
            "request_id": request_id,
            "trace_id": trace_id,
            "timeout_ms": timeout_ms,
            "max_retries": max_retries,
            "idempotency_key": idem_key,
        }

    def _reject_when_circuit_open(
        self,
        *,
        request_id: str,
        trace_id: str,
        idem_key: str,
        action: Dict[str, Any],
        started_at: float,
    ) -> None:
        """执行 `_reject_when_circuit_open` 相关逻辑。自动生成注释，请校验并补充。
        
        Returns:
            None: 无返回值。
        """
        if not self._circuit_is_open():
            return
        err = "circuit_open"
        self._record_audit(
            {
                "ts": self._now(),
                "request_id": request_id,
                "trace_id": trace_id,
                "idempotency_key": idem_key,
                "action": action,
                "status": "rejected",
                "reason": err,
                "duration_ms": round((self._now() - started_at) * 1000.0, 2),
            }
        )
        raise RuntimeError(err)

    def _get_deduplicated_action(
        self,
        *,
        idem_key: str,
        action: Dict[str, Any],
        request_id: str,
        trace_id: str,
        started_at: float,
    ) -> Optional[Action]:
        """执行 `_get_deduplicated_action` 相关逻辑。自动生成注释，请校验并补充。
        
        Returns:
            Any: 返回值说明。
        """
        with self._lock:
            cached = self._idem_cache.get(idem_key)
        if cached is None:
            return None

        result_action = Action(
            cached.get("name", action.get("name", "unnamed")),
            cached.get("params", action.get("params", {})),
        )
        self._record_audit(
            {
                "ts": self._now(),
                "request_id": request_id,
                "trace_id": trace_id,
                "idempotency_key": idem_key,
                "action": action,
                "status": "deduplicated",
                "attempts": 0,
                "duration_ms": round((self._now() - started_at) * 1000.0, 2),
            }
        )
        return result_action

    def _on_execute_success(
        self,
        *,
        result: Action,
        idem_key: str,
        request_id: str,
        trace_id: str,
        action: Dict[str, Any],
        attempts: int,
        timeout_ms: int,
        max_retries: int,
        started_at: float,
    ) -> None:
        """执行 `_on_execute_success` 相关逻辑。自动生成注释，请校验并补充。
        
        Returns:
            None: 无返回值。
        """
        with self._lock:
            self._idem_cache[idem_key] = {
                "ts": self._now(),
                "name": result.name,
                "params": result.params,
            }

        self._consecutive_failures = 0

        self._record_audit(
            {
                "ts": self._now(),
                "request_id": request_id,
                "trace_id": trace_id,
                "idempotency_key": idem_key,
                "action": action,
                "status": "succeeded",
                "attempts": attempts,
                "timeout_ms": timeout_ms,
                "max_retries": max_retries,
                "duration_ms": round((self._now() - started_at) * 1000.0, 2),
            }
        )

        self._emit(
            {
                "event_type": "action_executed",
                "request_id": request_id,
                "trace_id": trace_id,
                "payload": {
                    "action": {"name": result.name, "params": result.params},
                    "attempts": attempts,
                },
            }
        )

    def _on_execute_failure(
        self,
        *,
        attempt_index: int,
        max_retries: int,
        attempts: int,
        last_error: str,
        request_id: str,
        trace_id: str,
    ) -> None:
        """执行 `_on_execute_failure` 相关逻辑。自动生成注释，请校验并补充。
        
        Returns:
            None: 无返回值。
        """
        self._consecutive_failures += 1

        self._emit(
            {
                "event_type": (
                    "action_retrying"
                    if attempt_index < max_retries
                    else "action_failed"
                ),
                "request_id": request_id,
                "trace_id": trace_id,
                "payload": {
                    "attempt": attempts,
                    "max_retries": max_retries,
                    "error": last_error,
                },
            }
        )

        if self._consecutive_failures >= self._circuit_fail_threshold:
            self._open_circuit(request_id=request_id, trace_id=trace_id)

        if attempt_index < max_retries:
            backoff = min(0.8, 0.1 * (2**attempt_index))
            time.sleep(backoff)

    def _emit_action_started(
        self,
        *,
        request_id: str,
        trace_id: str,
        action: Dict[str, Any],
    ) -> None:
        """执行 `_emit_action_started` 相关逻辑。自动生成注释，请校验并补充。
        
        Returns:
            None: 无返回值。
        """
        self._emit(
            {
                "event_type": "action_started",
                "request_id": request_id,
                "trace_id": trace_id,
                "payload": {
                    "action": {
                        "name": action.get("name"),
                        "params": action.get("params", {}),
                    }
                },
            }
        )

    def _raise_execute_failed(
        self,
        *,
        request_id: str,
        trace_id: str,
        idem_key: str,
        action: Dict[str, Any],
        attempts: int,
        last_error: str | None,
        timeout_ms: int,
        max_retries: int,
        started_at: float,
    ) -> None:
        """执行 `_raise_execute_failed` 相关逻辑。自动生成注释，请校验并补充。
        
        Returns:
            None: 无返回值。
        """
        self._record_audit(
            {
                "ts": self._now(),
                "request_id": request_id,
                "trace_id": trace_id,
                "idempotency_key": idem_key,
                "action": action,
                "status": "failed",
                "attempts": attempts,
                "error": last_error,
                "timeout_ms": timeout_ms,
                "max_retries": max_retries,
                "duration_ms": round((self._now() - started_at) * 1000.0, 2),
            }
        )
        raise RuntimeError(last_error or "action_execute_failed")

    def execute(
        self, action: Dict[str, Any], options: Optional[Dict[str, Any]] = None
    ) -> Action:
        """
        执行动作（带治理能力的主入口）。

        输入:
          action: {"name": "...", "params": {...}}
          options:
            - request_id
            - trace_id
            - timeout_ms
            - max_retries
            - idempotency_key

        主流程:
          1) 参数归一化、生成 request_id/trace_id/idem_key
          2) 熔断检查（打开则拒绝）
          3) 幂等检查（命中则直接返回 deduplicated）
          4) 发 action_started 事件
          5) 进入重试循环执行 _execute_once
             - 成功：写入缓存、审计、action_executed 事件并返回
             - 失败：计数 + retrying/failed 事件 + 可能打开熔断
          6) 全部失败后写 failed 审计并抛异常

        返回:
          Action 对象（执行成功或幂等命中结果）。

        异常:
          - RuntimeError("circuit_open")：熔断打开时
          - RuntimeError(last_error)：重试耗尽后
        """
        options = options or {}
        resolved = self._resolve_execute_options(action, options)
        request_id = str(resolved["request_id"])
        trace_id = str(resolved["trace_id"])
        timeout_ms = int(resolved["timeout_ms"])
        max_retries = int(resolved["max_retries"])
        idem_key = str(resolved["idempotency_key"])

        started_at = self._now()
        self._cleanup_idem_cache()

        # 1) 熔断检查
        self._reject_when_circuit_open(
            request_id=request_id,
            trace_id=trace_id,
            idem_key=idem_key,
            action=action,
            started_at=started_at,
        )

        # 2) 幂等检查
        dedup = self._get_deduplicated_action(
            idem_key=idem_key,
            action=action,
            request_id=request_id,
            trace_id=trace_id,
            started_at=started_at,
        )
        if dedup is not None:
            return dedup

        # 3) 开始执行事件
        self._emit_action_started(
            request_id=request_id,
            trace_id=trace_id,
            action=action,
        )

        last_error = None
        attempts = 0

        # 4) 重试循环
        for i in range(max_retries + 1):
            attempts = i + 1
            try:
                result = self._execute_once(action, timeout_ms=timeout_ms)
                self._on_execute_success(
                    result=result,
                    idem_key=idem_key,
                    request_id=request_id,
                    trace_id=trace_id,
                    action=action,
                    attempts=attempts,
                    timeout_ms=timeout_ms,
                    max_retries=max_retries,
                    started_at=started_at,
                )
                return result

            except Exception as exc:
                last_error = str(exc)
                self._on_execute_failure(
                    attempt_index=i,
                    max_retries=max_retries,
                    attempts=attempts,
                    last_error=last_error,
                    request_id=request_id,
                    trace_id=trace_id,
                )

        # 5) 全部失败，写失败审计并抛错
        self._raise_execute_failed(
            request_id=request_id,
            trace_id=trace_id,
            idem_key=idem_key,
            action=action,
            attempts=attempts,
            last_error=last_error,
            timeout_ms=timeout_ms,
            max_retries=max_retries,
            started_at=started_at,
        )
