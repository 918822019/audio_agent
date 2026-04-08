# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：tools/_fix_compressor.py
"""一次性脚本：修正 compressor 的函数签名与文档字符串。"""

import sys

path = "audio_agent/api/tune/profile_optimizer.py"

with open(path, "r", encoding="utf-8") as f:
    content = f.read()

# 1) Add sr parameter to signature
old_sig = (
    "def apply_soft_compressor(\n"
    "    audio: np.ndarray,\n"
    "    ratio: float,\n"
    "    threshold_db: float,\n"
    ") -> np.ndarray:\n"
)
new_sig = (
    "def apply_soft_compressor(\n"
    "    audio: np.ndarray,\n"
    "    ratio: float,\n"
    "    threshold_db: float,\n"
    "    sr: int = 44100,\n"
    ") -> np.ndarray:\n"
)

if old_sig in content:
    content = content.replace(old_sig, new_sig, 1)
    print("Signature updated.")
else:
    print("Signature not found!")
    sys.exit(1)

# 2) Replace Chinese docstring with English one
sig_pos = content.find(new_sig)
after_sig = sig_pos + len(new_sig)
ds_start = content.find('    """', after_sig)
ds_end = content.find('    """', ds_start + 6) + len('    """')

new_docstring = (
    '    """\n'
    "    RMS envelope-based dynamic compressor.\n"
    "\n"
    "    Uses RMS envelope detection + dB-domain gain calculation + gain curve\n"
    "    smoothing (attack/release) to avoid the harmonic distortion caused by\n"
    "    per-sample waveshaping.\n"
    '    """'
)

content = content[:ds_start] + new_docstring + content[ds_end:]
print("Docstring updated.")

# 3) Fix caller in apply_agent_profile: pass sr
old_call = "out = apply_soft_compressor(out, comp_ratio, comp_threshold)"
new_call = "out = apply_soft_compressor(out, comp_ratio, comp_threshold, sr=sr)"

if old_call in content:
    content = content.replace(old_call, new_call, 1)
    print("Caller updated.")
else:
    print("Caller not found (may already be updated).")

with open(path, "w", encoding="utf-8") as f:
    f.write(content)
print("File saved.")
