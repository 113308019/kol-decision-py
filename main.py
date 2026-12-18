"""KOL 合作決策輔助系統：執行這個檔案就會開啟視窗。

    python main.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import tkinter as tk  # noqa: E402

from gui.app import App  # noqa: E402


def main():
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
