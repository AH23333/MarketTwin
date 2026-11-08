# 根 conftest：D21 导入布局 = sys.path 注入（⛔ pip install / 打包，M5 前不做）
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent
_PKG = str(ROOT / "packages")
if _PKG not in sys.path:
    sys.path.insert(0, _PKG)
