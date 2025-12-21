# PDF Doctor 🩺

日本語PDFのテキスト抽出可能性を診断するツール

## 解決する問題

日本語PDFからテキストを抽出しようとしたとき、以下のような問題に遭遇することがあります：

- `(cid:12345)` のような文字化け → **ToUnicode CMapがない**
- 「見」が「⾒」になる → **康熙部首への誤変換**
- 文字が `�` になる → **マッピング失敗**

PDF Doctor はこれらの問題を事前に診断し、適切な対処法を提案します。

## インストール

```bash
pip install pdf-doctor
```

または開発版：

```bash
git clone https://github.com/your-username/pdf-doctor.git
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

## 関連ツール

- [pdf-fix-tuc](https://github.com/trueroad/pdf-fix-tuc) - ToUnicode CMap修正
- [pdf-rm-tuc](https://github.com/trueroad/pdf-rm-tuc) - ToUnicode CMap削除
- [cmap-resources](https://github.com/adobe-type-tools/cmap-resources) - Adobe CIDマッピング

## ライセンス

MIT License
