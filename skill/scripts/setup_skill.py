"""パワポ職人のセットアップ。何度動かしてもよい。更新のあとにも動かす。

    python3 setup_skill.py             # 確かめて、足りないものを整え、試しに書き出し、使い方を開く
    python3 setup_skill.py --check     # 確かめるだけ。何も変えない
    python3 setup_skill.py --no-open   # 最後にブラウザを開かない
    python3 setup_skill.py --agent codex   # 登録先を決めて登録する（claude、codex。何度でも付けられる）

行うこと: Python と git とブラウザの確認、専用の Python 環境とライブラリ、AI エージェントへのスキルの登録、書体（Mac）、
試しの書き出し（PDF と PPTX）、使い方のスライドの表示。標準ライブラリだけで動く。

登録先は、手元にある AI エージェント（設定のフォルダかコマンドがあるもの）。
Claude Code は ~/.claude/skills（CLAUDE_CONFIG_DIR があればその下）、Codex は ~/.codex/skills（CODEX_HOME があればその下）。
"""
import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
SKILL = HERE.parent
sys.path.insert(0, str(HERE))
from use_venv import NEED, venv_dir, venv_python  # noqa: E402

NAME = "pawapo-shokunin"
problems, notes = [], []


def ok(msg):
    print(f"[OK] {msg}", flush=True)


def todo(msg):
    problems.append(msg)
    print(f"[要対応] {msg}", flush=True)


def note(msg):
    notes.append(msg)
    print(f"[注意] {msg}", flush=True)


def install_hint(tool):
    mac, win = {"python": ("python.org の macOS 版インストーラー、または brew install python", "winget install Python.Python.3.12"),
                "git": ("xcode-select --install", "winget install Git.Git"),
                "chrome": ("https://www.google.com/chrome/ から入れる、または brew install --cask google-chrome", "Edge が標準で入っている。なければ winget install Google.Chrome")}[tool]
    return win if os.name == "nt" else mac


def check_tools():
    if sys.version_info < (3, 9):
        todo(f"Python 3.9 以上が必要（いまは {sys.version.split()[0]}）。入れ方: {install_hint('python')}")
    else:
        ok(f"Python {sys.version.split()[0]}")
    if shutil.which("git"):
        ok("git")
    else:
        note(f"git がない（更新に使う。ZIP で受け取ったなら不要）。入れ方: {install_hint('git')}")
    try:
        from export_pdf import browser
        ok(f"ブラウザ: {Path(browser()).stem}")
    except SystemExit:
        todo(f"Chrome も Edge も見つからない。入れ方: {install_hint('chrome')}")


def venv_ready():
    py = venv_python()
    if not py.is_file():
        return False
    code = "import importlib.util as u,sys;sys.exit(0 if all(u.find_spec(m) for m in %r) else 1)" % (NEED,)
    return subprocess.run([str(py), "-c", code], capture_output=True).returncode == 0


def setup_venv(check):
    req = SKILL / "requirements.txt"
    stamp = venv_dir() / ".requirements"
    digest = hashlib.sha256(req.read_bytes()).hexdigest()
    if venv_ready() and stamp.is_file() and stamp.read_text(encoding="utf-8").strip() == digest:
        ok(f"専用の Python 環境: {venv_dir()}")
        return True
    if check:
        todo("専用の Python 環境がまだない、または古い")
        return False
    print("専用の Python 環境を準備している（数分かかることがある）", flush=True)
    r = subprocess.run([sys.executable, "-m", "venv", str(venv_dir())], capture_output=True, text=True)
    if r.returncode:
        todo("Python 環境を作れなかった: " + (r.stderr or r.stdout).strip()[-300:])
        return False
    r = subprocess.run([str(venv_python()), "-m", "pip", "install", "--disable-pip-version-check", "-q", "-r", str(req)], capture_output=True, text=True)
    if r.returncode or not venv_ready():
        todo("ライブラリを入れられなかった（ネットワークを確かめる）: " + (r.stderr or r.stdout).strip()[-400:])
        return False
    stamp.write_text(digest, encoding="utf-8")
    ok(f"専用の Python 環境を作った: {venv_dir()}")
    return True


def same_path(a, b):
    try:
        return Path(a).resolve() == Path(b).resolve()
    except OSError:
        return False


AGENTS = {  # 名前: (表示名, 設定のフォルダ, コマンド, 呼び方)
    "claude": ("Claude Code", lambda: Path(os.environ.get("CLAUDE_CONFIG_DIR") or "~/.claude").expanduser(), "claude", f"/{NAME}"),
    "codex": ("Codex", lambda: Path(os.environ.get("CODEX_HOME") or "~/.codex").expanduser(), "codex", f"${NAME}"),
}


def find_agents():
    return [k for k, (_, home, cmd, _) in AGENTS.items() if home().is_dir() or shutil.which(cmd)]


def link_skill(check, agent):
    label, home, _, _ = AGENTS[agent]
    base = home() / "skills"
    link = base / NAME
    if os.path.lexists(link):
        if same_path(link, SKILL):
            ok(f"{label} に登録済み: {link}")
        else:
            todo(f"{link} に別のものがある。消さずに止めた。中身を確かめてから、移すか消して、もう一度動かす")
        return
    if check:
        todo(f"{label} にスキルが登録されていない")
        return
    base.mkdir(parents=True, exist_ok=True)
    try:
        if os.name == "nt":
            subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(SKILL)], check=True, capture_output=True)
        else:
            link.symlink_to(SKILL, target_is_directory=True)
        ok(f"{label} に登録した: {link}")
    except (OSError, subprocess.CalledProcessError) as e:
        todo(f"{label} にスキルを登録できなかった: {e}")


def link_skills(check, chosen):
    agents = chosen or find_agents()
    if not agents:
        todo("スキルに対応した AI エージェント（Claude Code、Codex）が見つからない。入れてからもう一度動かすか、--agent で登録先を決める")
        return []
    for agent in dict.fromkeys(agents):
        link_skill(check, agent)
    return list(dict.fromkeys(agents))


def install_fonts(check):
    """テーマに同梱した書体（themes/*/fonts/*.ttf）を、利用者の書体フォルダに入れる。PPTX を PowerPoint で同じ見た目にするため。
    Mac は ~/Library/Fonts。Windows は利用者の書体フォルダ（%LOCALAPPDATA%\\Microsoft\\Windows\\Fonts）に写し、登録する。
    BIZ UDPゴシックは Windows 10 以降に標準で入っているので、Windows では入れない。"""
    fonts = {}
    for f in sorted((SKILL / "themes").glob("*/fonts/*.ttf")):
        fonts.setdefault(f.name, f)
    if sys.platform == "darwin":
        dest = Path(os.environ.get("SLIDES_FONTS_DIR") or "~/Library/Fonts").expanduser()
        have = lambda n: (dest / n).exists()  # noqa: E731
    elif sys.platform == "win32":
        dest = Path(os.environ.get("SLIDES_FONTS_DIR") or Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "Windows" / "Fonts")
        system = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
        fonts = {n: f for n, f in fonts.items() if not n.startswith("BIZUDP")}
        have = lambda n: (dest / n).exists() or (system / n).exists()  # noqa: E731
    else:
        ok("書体: このOSでは追加しない（テーマの fonts/ を手で入れる）")
        return
    names = sorted({n.split("-")[0] for n in fonts})
    missing = [f for n, f in fonts.items() if not have(n)]
    if not missing:
        ok(f"書体: {'、'.join(names)}")
        return
    if check:
        todo(f"書体が入っていない: {'、'.join(sorted(f.name for f in missing))}")
        return
    dest.mkdir(parents=True, exist_ok=True)
    for f in missing:
        shutil.copy2(f, dest / f.name)
        if sys.platform == "win32" and not os.environ.get("SLIDES_FONTS_DIR"):
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows NT\CurrentVersion\Fonts", 0, winreg.KEY_SET_VALUE) as k:
                winreg.SetValueEx(k, f"{f.stem} (TrueType)", 0, winreg.REG_SZ, str(dest / f.name))
    ok(f"書体を入れた: {'、'.join(sorted(f.name for f in missing))}（PowerPoint を開いていたら、開き直す）")


def link_library(check):
    """配る側が会社のライブラリを決めているとき（skill/設定.json の library_folder）、OneDrive の同期先を探す。
    見つからなければ、同期を始めるリンク（sync_url）を開く。見つからなくてもセットアップは止めない（付属の分だけで使える）。"""
    try:
        from tiers import settings, skill_settings
    except Exception:
        return
    cfg = skill_settings()
    folder = cfg.get("library_folder")
    if not folder:
        return
    found = settings()
    if found.get("library"):
        ok(f"会社のライブラリ: {found['library']}（ID: {found.get('id') or '未設定'}）")
        return
    url = str(cfg.get("sync_url") or "")
    if not url.startswith(("odopen://", "https://")):
        note(f"会社のライブラリ「{folder}」が見つからない。SharePoint のフォルダで「同期」を押し、同期が終わったら、もう一度このセットアップを動かす。")
        return
    if check:
        note(f"会社のライブラリ「{folder}」が見つからない。--check を付けずに動かすと、OneDrive の同期を始める。")
        return
    try:
        if os.name == "nt":
            os.startfile(url)  # noqa: S606
        else:
            subprocess.run(["open" if sys.platform == "darwin" else "xdg-open", url], check=False)
        note(f"会社のライブラリ「{folder}」の同期を OneDrive に頼んだ。OneDrive が確かめてきたら、許可する。同期が終わったら、確認用の画面を開き直す。")
    except Exception as e:
        note(f"会社のライブラリの同期を始められなかった（{e}）。SharePoint のフォルダで「同期」を押す。")


def smoke_test():
    py = str(venv_python())
    tmp = Path(tempfile.mkdtemp(prefix="pawapo-setup-"))
    try:
        env = {**os.environ, "SLIDES_NO_BROWSER": "1", "SLIDES_SHARED": str(tmp / "持ち物"), "SLIDES_ICONS": str(tmp / "持ち物"),
               "SLIDES_CONFIG": str(tmp / "なし.json"), "PYTHONDONTWRITEBYTECODE": "1"}
        deck = tmp / "試し.html"
        steps = [("スライドの作成", ["new_deck.py", str(deck), "--name", "試し", "--purpose", "動作の確認"]),
                 ("PDF の書き出し", ["export_pdf.py", str(deck), "--out", str(tmp / "試し.pdf")]),
                 ("PPTX の書き出し", ["export_pptx.py", str(deck), "--out", str(tmp / "試し.pptx")])]
        for label, cmd in steps:
            r = subprocess.run([py, str(HERE / cmd[0])] + cmd[1:], env=env, cwd=tmp, capture_output=True, text=True, timeout=240)
            if r.returncode:
                todo(f"{label}に失敗した: " + (r.stderr or r.stdout).strip()[-300:])
                return False
        if not ((tmp / "試し.pdf").is_file() and (tmp / "試し.pptx").is_file()):
            todo("書き出したファイルができなかった")
            return False
        ok("試しの作成と書き出し（PDF、PPTX）")
        return True
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main():
    for st in (sys.stdout, sys.stderr):
        if hasattr(st, "reconfigure"):
            st.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="確かめるだけで、何も変えない")
    ap.add_argument("--no-open", action="store_true", help="最後にブラウザを開かない")
    ap.add_argument("--agent", action="append", choices=list(AGENTS), help="登録先（何度でも付けられる）。付けなければ、手元にあるものすべて")
    a = ap.parse_args()
    check_tools()
    agents = []
    if sys.version_info >= (3, 9):
        ready = setup_venv(a.check)
        agents = link_skills(a.check, a.agent)
        install_fonts(a.check)
        link_library(a.check)
        if ready and not a.check and not problems:
            smoke_test()
    if problems:
        print("\nセットアップは終わっていない。上の[要対応]を片付けて、もう一度動かす。", flush=True)
        sys.exit(1)
    if a.check:
        print("\nセットアップは済んでいる。", flush=True)
        return
    ways = "、".join(f"{AGENTS[k][0]} は {AGENTS[k][3]}" for k in agents)
    print(f"\nセットアップが終わった。AI エージェントを開き直すと使える（{ways}）。", flush=True)
    if not a.no_open:
        subprocess.run([str(venv_python()), str(HERE / "open_viewer.py")])


if __name__ == "__main__":
    main()
