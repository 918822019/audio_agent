from fastapi.testclient import TestClient

from audio_agent.api import server as server_mod


client = TestClient(server_mod.app)


def test_ab_judge_endpoint_is_reachable():
    """
    仅验证 AB 端口是否可达：
    - 请求路径存在（不是 404）
    - 接口可响应（通常会返回 422，因为缺少必填表单字段）
    """
    resp = client.post("/api/audio/ab_judge")
    assert resp.status_code in {200, 422}
