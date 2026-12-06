"""PPTX に、人や会社に結びつく情報が残っていないかを点検する（2026-11-15）。

    python3 check_clean.py <ファイル.pptx> [...]      # 問題があれば一覧を出し、終了コード 1

見るもの:
- 文書の情報（docProps）: タイトル、作成者、最終更新者、会社、管理者、キーワード、説明など
- 残りやすい部品: 変更履歴（changesInfo、revisionInfo）、コメントと作業者の名前（comments、commentAuthors、authors）、
  サムネイル、プリンタの設定、埋め込みオブジェクト、ユーザー定義の XML、独自のプロパティ（custom.xml）、タグ
- XML の中の作業者の名前（コメントの author、p15 の作業者の拡張など）
テーマのテンプレートを作ったあとと、配る PPTX の最後の確認に使う。書き出し（export_pptx.py）は保存のときに
scrub() で同じものを消すので、書き出したファイルでは通常は何も出ない。
"""
import re
import sys
import zipfile

# 中身が空であってほしい文書の情報
EMPTY_FIELDS = ["dc:title", "dc:subject", "dc:creator", "cp:keywords", "dc:description", "cp:lastModifiedBy",
                "cp:category", "cp:contentStatus", "Company", "Manager", "HyperlinkBase"]
# あってはいけない部品（名前の一部で見る）
BAD_PARTS = {
    "changesInfos/": "変更履歴", "revisionInfo": "変更履歴（作業者の ID）", "comments/": "コメント",
    "commentAuthors": "コメントの作業者", "authors.xml": "作業者の一覧", "docProps/thumbnail": "サムネイル（ページの画像）",
    "printerSettings/": "プリンタの設定", "embeddings/": "埋め込みオブジェクト", "customXml/": "ユーザー定義の XML",
    "docProps/custom.xml": "独自のプロパティ", "ppt/tags/": "タグ",
}
# XML の中で、作業者を指す属性
AUTHOR_ATTRS = re.compile(r'\b(?:author|authorId|userId|providerId)="([^"]+)"')


def check(path):
    found = []
    with zipfile.ZipFile(path) as z:
        names = z.namelist()
        for n in names:
            for key, label in BAD_PARTS.items():
                if key in n:
                    found.append(f"{label}: {n}")
        for part in ("docProps/core.xml", "docProps/app.xml"):
            if part not in names:
                continue
            xml = z.read(part).decode("utf-8", "replace")
            for f in EMPTY_FIELDS:
                m = re.search(rf"<{f}(?:\s[^>]*)?>([^<]+)</{f}>", xml)
                if m and m.group(1).strip():
                    found.append(f"文書の情報 {f}: {m.group(1).strip()}")
        for n in names:
            if not n.endswith(".xml") or n.startswith("docProps/"):
                continue
            xml = z.read(n).decode("utf-8", "replace")
            for v in sorted(set(AUTHOR_ATTRS.findall(xml))):
                found.append(f"作業者の属性: {n} に {v}")
    return found


def main():
    bad = 0
    for p in sys.argv[1:]:
        found = check(p)
        print(f"{p}: {'きれい' if not found else f'{len(found)} 件'}")
        for f in found:
            print("  -", f)
        bad += bool(found)
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
