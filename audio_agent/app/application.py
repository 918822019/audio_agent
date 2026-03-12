class Application:
    """应用层：负责组合硬件、分析与决策组件的简单协调器。"""

    def __init__(self, hardware=None, analysis=None, decision=None):
        self.hardware = hardware
        self.analysis = analysis
        self.decision = decision

    def start(self):
        """启动应用层：打开硬件流并做最小化初始化。"""
        if self.hardware and hasattr(self.hardware, "open_streams"):
            try:
                self.hardware.open_streams()
            except Exception:
                pass
        print("Application started")

    def stop(self):
        """停止应用层：关闭硬件流并做清理。"""
        if self.hardware and hasattr(self.hardware, "close_streams"):
            try:
                self.hardware.close_streams()
            except Exception:
                pass
        print("Application stopped")
