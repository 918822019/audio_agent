"""示例：使用应用层启动与停止（极简）。"""

from audio_agent.app import Application
from audio_agent.hardware import abstraction
from audio_agent.analysis import fft
from audio_agent.decision import engine


def main():
    # 这里构造的依赖是示例；实际集成时传入真实实现
    app = Application(hardware=None, analysis=None, decision=None)
    app.start()
    app.stop()


if __name__ == "__main__":
    main()
