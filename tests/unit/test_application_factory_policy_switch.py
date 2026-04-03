from audio_agent.app.factory import ApplicationFactory
from audio_agent.judgement import ContextAwarePolicy, SimplePolicy
from audio_agent.hardware.backends.mock_backend import MockBackend


def test_factory_default_policy_is_simple(monkeypatch):
    monkeypatch.delenv("DECISION_POLICY", raising=False)
    monkeypatch.delenv("DECISION_MAX_ACTIONS", raising=False)
    monkeypatch.delenv("DECISION_DEFAULT_COOLDOWN_SECONDS", raising=False)

    factory = ApplicationFactory()
    engine = factory.build_decision_engine(hardware=MockBackend())

    assert isinstance(engine.policy, SimplePolicy)
    assert not isinstance(engine.policy, ContextAwarePolicy)


def test_factory_switch_to_context_aware_by_env(monkeypatch):
    monkeypatch.setenv("DECISION_POLICY", "context_aware")
    monkeypatch.setenv("DECISION_MAX_ACTIONS", "5")
    monkeypatch.setenv("DECISION_DEFAULT_COOLDOWN_SECONDS", "2.5")

    factory = ApplicationFactory()
    engine = factory.build_decision_engine(hardware=MockBackend())

    assert isinstance(engine.policy, ContextAwarePolicy)
    assert int(engine.policy.max_actions) == 5
    assert float(engine.policy.default_cooldown_seconds) == 2.5


def test_factory_invalid_policy_fallback_to_simple(monkeypatch):
    monkeypatch.setenv("DECISION_POLICY", "unknown_policy")
    monkeypatch.setenv("DECISION_MAX_ACTIONS", "4")

    factory = ApplicationFactory()
    engine = factory.build_decision_engine(hardware=MockBackend())

    assert isinstance(engine.policy, SimplePolicy)
    assert int(engine.policy.max_actions) == 4
