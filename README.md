# PDF Doctor 🩺

日本語PDFのテキスト抽出可能性を診断するツール

## 解決する問題

日本語PDFからテキストを抽出しようとしたとき、以下のような問題に遭遇することがあります：

- `(cid:12345)` のような文字化け → **ToUnicode CMapがない**
- 「見」が「⾒」になる → **康熙部首への誤変換**
- 文字が `�` になる → **マッピング失敗**

PDF Doctor はこれらの問題を事前に診断し、適切な対処法を提案します。

## インストール

PyPI にはまだ公開していません。GitHub から入れてください（Python 3.9 以上）。

```bash
pip install git+https://github.com/khayashi4337/pdf-doctor.git
```

または開発版：

```bash
git clone https://github.com/khayashi4337/pdf-doctor.git
cd pdf-doctor
pip install -e .
```

## 使い方

### コマンドライン

```bash
# 基本的な診断
pdf-doctor document.pdf

# 簡易出力
pdf-doctor -q document.pdf

# JSON出力
pdf-doctor --json document.pdf

# テキストを抽出して出力（CID変換などの後処理つき）
pdf-doctor -e document.pdf

# 抽出に使うライブラリを指定（auto / pymupdf / pdfplumber / pdfminer）
pdf-doctor -e --extractor pymupdf document.pdf
```

### Pythonから使用

```python
from pdf_doctor import PDFDoctor, print_diagnosis

# 診断実行
doctor = PDFDoctor("document.pdf")
diagnosis = doctor.diagnose()

# レポート出力
print_diagnosis(diagnosis)

# プログラムで処理
if diagnosis.overall_level.value == "error":
    print("テキスト抽出に問題があります")
    for problem in diagnosis.problems:
        print(f"- {problem.description}")
```

## 診断項目

### フォント情報
- フォントタイプ（Type1, TrueType, CID Type 0 等）
- フォント埋め込みの有無
- ToUnicode CMapの有無
- エンコーディング（Identity-H/V 等）

### テキスト抽出テスト
複数のライブラリで実際に抽出テストを行います：
- PyMuPDF
- pdfplumber  
- pdfminer.six

### 問題検出
- CID残存（`(cid:XXXXX)` パターン）
- 康熙部首への誤変換（U+2F00-U+2FD5）
- 置換文字（U+FFFD）の出現

## 出力例

```
╭─────────────────────────────────────────────────────────╮
│ 📋 PDF Doctor 診断レポート                               │
│ kanpo.pdf                                               │
│ ページ数: 24                                            │
╰─────────────────────────────────────────────────────────╯

╭─────────── 総合判定 ───────────╮
│         ❌ 問題あり            │
╰────────────────────────────────╯

🔤 フォント情報
┌──────────────────┬─────────────┬──────┬───────────┬────────────┐
│ フォント名       │ タイプ      │ 埋込 │ ToUnicode │ エンコード │
├──────────────────┼─────────────┼──────┼───────────┼────────────┤
│ ABCDEF+MS-Mincho │ CID Type 0C │ ✅   │ ❌        │ Identity-H │
└──────────────────┴─────────────┴──────┴───────────┴────────────┘

🧪 テキスト抽出テスト
┌──────────────┬──────┬────────┬─────────┬──────────┐
│ ライブラリ   │ 結果 │ 文字数 │ CID残存 │ 康熙部首 │
├──────────────┼──────┼────────┼─────────┼──────────┤
│ PyMuPDF      │ ✅   │ 15234  │ 0       │ 0        │
│ pdfplumber   │ ✅   │ 15180  │ 127     │ 0        │
│ pdfminer.six │ ✅   │ 15200  │ 89      │ 0        │
└──────────────┴──────┴────────┴─────────┴──────────┘

⚡ 検出された問題

  ❌ ToUnicode CMapがありません
     フォント: ABCDEF+MS-Mincho
  ❌ pdfplumber: CIDが 127 個残存
     例: (cid:1234), (cid:5678)...

╭─────────── 💡 推奨アクション ───────────╮
│ CIDが残存しています。Adobe-Japan1        │
│ CMapリソースを使った後処理変換、または   │
│ VLM（Claude Vision等）によるOCRを推奨。  │
╰──────────────────────────────────────────╯
```

## 問題別の対処法

### CID残存 (`(cid:XXXXX)`)

ToUnicode CMapがなく、CID番号がそのまま出力されています。

**対処法:**
1. Adobe cmap-resources で後処理変換
   ```python
   # cid2code.txt を使ってCID→Unicode変換
   import re
   text = re.sub(r'\(cid:(\d+)\)', 
       lambda m: cid_to_unicode.get(int(m.group(1)), m.group(0)), text)
   ```

2. VLM (Vision Language Model) によるOCR
   - Claude Vision API
   - GPT-4V

### 康熙部首問題 (「見」→「⾒」)

ToUnicode CMapの n-to-1 マッピング問題です。

**対処法:**
1. NFKC正規化
   ```python
   import unicodedata
   text = unicodedata.normalize('NFKC', text)
   ```

2. pdf-fix-tuc でPDF修正
   ```bash
   pdf-fix-tuc input.pdf output.pdf
   ```

## 縦書きテキスト抽出

官報などの縦書きPDFから、正しい読み順でテキストを抽出できます。

```python
from pdf_doctor import extract_vertical_text, VerticalTextExtractor

# シンプルな使い方
text = extract_vertical_text("gazette.pdf")
print(text)

# 構造化データとして取得
result = extract_vertical_text("gazette.pdf", output_format="structured")
print(f"Header: {result.header}")
for section_name, content in result.sections:
    print(f"\n=== {section_name} ===")
    print(content)

# 詳細な制御
with VerticalTextExtractor("gazette.pdf") as extractor:
    page = extractor.extract_page(
        page_num=0,
        header_y=60,   # ヘッダー領域の下端
        mid_y=430,     # 上部/下部の境界
    )
    print(page.header)
```

### 縦書き抽出の特徴

- PyMuPDFのブロック検出を使用
- 右から左、上から下の読み順で自動連結
- DynaFont独自CID（数字、特殊文字）を自動変換
- 化けた文字（範囲外の CID）の掃除。「推」「採」など、同じ字の本物の漢字は残す

## CID変換

`(cid:XXXXX)` 形式のテキストやPUA文字をUnicodeに変換します。

```python
from pdf_doctor import convert_cid_text

# DynaFont CID変換
text = "令和(cid:25511)年(cid:25505)(cid:25506)月"
converted = convert_cid_text(text)
print(converted)  # "令和7年12月"
```

### 対応CIDマッピング

| CID範囲 | 変換先 | 説明 |
|---------|--------|------|
| 25504-25513 | 0-9 | DynaFont数字 |
| 25165 | ▷ | 目次マーカー |
| 25524-25525 | ㈠㈡ | 括弧付き漢数字 |
| U+E88A-U+E893 | 0-9 | PUA数字（PyMuPDF） |

## プロジェクト構成

```
pdf_doctor/
├── __init__.py           # パッケージエクスポート
├── cli.py                # コマンドラインインターフェース
├── diagnosis.py          # PDF診断ロジック
├── report.py             # レポート生成
├── cid_converter.py      # CID/PUA→Unicode変換
├── extractor.py          # テキスト抽出（自動選択）
├── vertical_extractor.py # 縦書きテキスト抽出
└── data/
    └── Adobe-Japan1-UCS2.cmap
```

## ドキュメント

詳細な技術情報は `docs/` フォルダを参照:

- `01_fisrt_dialog.md` - 最初の調査の記録
- `02_pymupdf_investigation.md` - PyMuPDFでの抽出の調査
- `03_high_cid_analysis.md` - DynaFont独自CIDの解析結果

## セキュリティ

信用できない PDF を診断しても安全なように、PDF から来た文字（フォント名、抽出したテキストなど）は、表示の前に制御文字を取り除き、Rich の書式として解釈されないようにしています（`pdf_doctor/terminal_safety.py`）。ページ数やファイルの大きさの上限はないので、非常に大きな PDF では時間とメモリを多く使います。

## 関連ツール

- [pdf-fix-tuc](https://github.com/trueroad/pdf-fix-tuc) - ToUnicode CMap修正
- [pdf-rm-tuc](https://github.com/trueroad/pdf-rm-tuc) - ToUnicode CMap削除
- [cmap-resources](https://github.com/adobe-type-tools/cmap-resources) - Adobe CIDマッピング

## ライセンス

[MIT License](LICENSE)

`pdf_doctor/data/Adobe-Japan1-UCS2.cmap` は Adobe の [cmap-resources](https://github.com/adobe-type-tools/cmap-resources) のファイルで、BSD-3-Clause ライセンスです（ライセンスの文はファイルの先頭にあります）。

依存しているライブラリのうち [PyMuPDF](https://github.com/pymupdf/PyMuPDF) は AGPL-3.0（または Artifex の商用ライセンス）です。pdf-doctor を PyMuPDF と組み合わせて配布したり、ネットワーク越しのサービスとして提供したりする場合は、AGPL-3.0 の条件に従ってください。
