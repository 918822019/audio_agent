# 音频调优API

- 路由：POST /api/audio/tune
- 参数：multipart/form-data，file字段为音频文件（支持wav/mp3/flac，最大100MB）
- 返回：audio/wav格式调优后音频，或JSON错误信息

前端 developer.html 已集成上传控件与下载按钮，JS逻辑见 audio_tune.js。

测试方法：

1. 启动后端：uvicorn audio_agent.api.server:app --host 127.0.0.1 --port 9000
2. 浏览器访问 http://127.0.0.1:9000/developer.html
3. 上传音频文件，等待处理，下载调优结果。

如需自定义调优流程或参数，可扩展 analysis/decision 相关模块。
