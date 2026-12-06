"""PPTX の書き出しなどに使うライブラリを、スキル専用の Python 環境から読む。

いまの Python にライブラリがなければ、setup_skill.py が作った環境の Python で同じスクリプトを動かし直す。
環境の場所は ~/.pawapo-shokunin/venv（環境変数 SLIDES_VENV で変えられる）。
"""
import importlib.util
import os
import subprocess
import sys
from pathlib import Path

NEED = ("pptx", "PIL", "lxml")


def venv_dir():
    return Path(os.environ.get("SLIDES_VENV") or "~/.pawapo-shokunin/venv").expanduser()


def venv_python():
    d = venv_dir()
    return d / "Scripts" / "python.exe" if os.name == "nt" else d / "bin" / "python"


def ready():
    return all(importlib.util.find_spec(m) for m in NEED)


def ensure():
    if ready():
        return
    py = venv_python()
    here = Path(sys.prefix).resolve() == venv_dir().resolve()
    if py.is_file() and not here and sys.argv and Path(sys.argv[0]).is_file():
        if os.name == "nt":
            sys.exit(subprocess.call([str(py)] + sys.argv))
        os.execv(str(py), [str(py)] + sys.argv)
    setup = Path(__file__).resolve().with_name("setup_skill.py")
    cmd = "python" if os.name == "nt" else "python3"
    sys.exit(f"必要なライブラリがない。先にセットアップを動かす: {cmd} {setup}")
