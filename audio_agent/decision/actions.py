from typing import Dict, Any, List, Callable, Optional
from collections import deque
import time
import threading
import hashlib
import json
import uuid


class Action:
    def __init__(self, name: str, params: Dict[str, Any] | None = None):
        self.name = name
        self.params = params or {}

    def __repr__(self):
        return f"Action(name={self.name!r}, params={self.params!r})"


class ActionExecutor:
    """执行器：支持基础治理能力（幂等、重试、超时、熔断）与审计日志。"""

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
        self.history: List[Action] = []
        self.notifier = notifier

        self.idempotency_ttl_seconds = max(10, int(idempotency_ttl_seconds))
        self.default_timeout_ms = max(100, int(default_timeout_ms))
        self.default_max_retries = max(0, int(default_max_retries))

        self._idem_cache: Dict[str, Dict[str, Any]] = {}
        self._audit: deque = deque(maxlen=max(100, int(audit_buffer_size)))
        self._lock = threading.Lock()

        self._consecutive_failures = 0
        self._circuit_fail_threshold = max(1, int(circuit_fail_threshold))
        self._circuit_open_seconds = max(1.0, float(circuit_open_seconds))
        self._circuit_open_until = 0.0

    def _now(self) -> float:
        return time.time()

    def _safe_int(self, value: Any, default: int, min_value: int) -> int:
        try:
            parsed = int(value)
        except Exception:
            parsed = int(default)
        return max(min_value, parsed)

    def _emit(self, event: Dict[str, Any]) -> None:
        """统一事件字段并发出。兼容旧字段 type。"""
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
                "type": str(event_type),  # 兼容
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
        payload = {
            "name": action.get("name", "unnamed"),
            "params": action.get("params", {}) or {},
        }
        raw = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    def _cleanup_idem_cache(self) -> None:
        now = self._now()
        expired = []
        for k, v in self._idem_cache.items():
            if now - float(v.get("ts", 0.0)) > self.idempotency_ttl_seconds:
                expired.append(k)
        for k in expired:
            self._idem_cache.pop(k, None)

    def _record_audit(self, item: Dict[str, Any]) -> None:
        with self._lock:
            self._audit.appendleft(item)

    def get_audit_logs(
        self,
        limit: int = 200,
        status: Optional[str] = None,
        action_name: Optional[str] = None,
        request_id: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        with self._lock:
            items = list(self._audit)

        def _match(it: Dict[str, Any]) -> bool:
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
        now = self._now()
        is_open = now < self._circuit_open_until
        return {
            "is_open": is_open,
            "open_until": self._circuit_open_until,
            "open_remaining_ms": max(0.0, (self._circuit_open_until - now) * 1000.0),
            "consecutive_failures": self._consecutive_failures,
            "fail_threshold": self._circuit_fail_threshold,
            "open_seconds": self._circuit_open_seconds,
        }

    def _circuit_is_open(self) -> bool:
        return self._now() < self._circuit_open_until

    def _open_circuit(self, *, request_id: str, trace_id: str) -> None:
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
        started = self._now()
        a = Action(action.get("name", "unnamed"), action.get("params", {}))
        elapsed_ms = (self._now() - started) * 1000.0
        if elapsed_ms > timeout_ms:
            raise TimeoutError(f"action timeout: {elapsed_ms:.1f}ms > {timeout_ms}ms")
        self.history.append(a)
        return a

    def execute(self, action: Dict[str, Any], options: Optional[Dict[str, Any]] = None) -> Action:
        options = options or {}
        request_id = str(options.get("request_id") or uuid.uuid4().hex)
        trace_id = str(options.get("trace_id") or request_id)
        timeout_ms = self._safe_int(options.get("timeout_ms"), self.default_timeout_ms, 100)
        max_retries = self._safe_int(options.get("max_retries"), self.default_max_retries, 0)
        idem_key = str(options.get("idempotency_key") or self._stable_hash(action))

        started_at = self._now()
        self._cleanup_idem_cache()

        if self._circuit_is_open():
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

        with self._lock:
            cached = self._idem_cache.get(idem_key)
        if cached is not None:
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

        self._emit(
            {
                "event_type": "action_started",
                "request_id": request_id,
                "trace_id": trace_id,
                "payload": {
                    "action": {"name": action.get("name"), "params": action.get("params", {})}
                },
            }
        )

        last_error = None
        attempts = 0
        for i in range(max_retries + 1):
            attempts = i + 1
            try:
                result = self._execute_once(action, timeout_ms=timeout_ms)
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
                return result
            except Exception as exc:
                last_error = str(exc)
                self._consecutive_failures += 1

                self._emit(
                    {
                        "event_type": "action_retrying" if i < max_retries else "action_failed",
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

                if i < max_retries:
                    backoff = min(0.8, 0.1 * (2**i))
                    time.sleep(backoff)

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
