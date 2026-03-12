"""示例：使用应用层启动与停止（极简）。"""

from audio_agent.app import create_application


def main():
    app = create_application()
    app.start()
    app.stop()


if __name__ == "__main__":
    main()
