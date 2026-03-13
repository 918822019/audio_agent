# 音频调优API

- 路由：POST /api/audio/tune
- 参数：multipart/form-data，`file` 字段为音频文件（支持wav/mp3/flac，最大100MB）
- 说明：该接口固定走 `agent` 迭代调优；即使传 `mode=direct` 也会被覆盖为 `agent`
- LLM 配置：`LLM_API_URL` 与 `LLM_MODEL` 从 `.env` 默认读取；`llm_api_key` 建议由页面输入并随请求提交
- 返回：JSON（包含 `history/actions/evaluation/tuning_profile/audio_base64`）

前端 developer.html 已集成上传控件与下载按钮，JS逻辑见 audio_tune.js。

测试方法：

1. 启动后端：uvicorn audio_agent.api.server:app --host 127.0.0.1 --port 9000
2. 浏览器访问 http://127.0.0.1:9000/developer.html
3. 上传音频文件，等待处理，下载调优结果。

如需自定义调优流程或参数，可扩展 analysis/decision 相关模块。
