# 高CID番号の解析結果

## 概要

官報PDF（20251219h016130001.pdf）における標準Adobe-Japan1範囲外のCID番号を解析した結果をまとめる。

## 発見事項

### 1. 高CIDは数字（0-9）を表す

PDFを画像レンダリングした結果とテキスト抽出結果を比較した結果、高CID番号はすべて**アラビア数字（0-9）**であることが判明。

**ヘッダー例：**
- 画像: 「令和**7**年**12**月**19**日 官報 第**1613**号」
- PyMuPDF抽出: 「令和年月日 官報 第号」（数字が欠落）
- pdfplumber抽出: 「令和(cid:25507)年(cid:25505)(cid:25506)月...」

### 2. PyMuPDFのPUA変換

PyMuPDFは高CIDをPrivate Use Area (PUA)文字に変換している。

**PUA→数字 マッピング:**
```
U+E88A = 0
U+E88B = 1
U+E88C = 2
U+E88D = 3
U+E88E = 4
U+E88F = 5
U+E890 = 6
U+E891 = 7
U+E892 = 8
U+E893 = 9
```

**変換式:** `数字 = PUAコードポイント - 0xE88A`

### 3. CID→数字 マッピング

pdfplumberで残存するCID番号の分析結果：

**DynaFont数字CID（DFHSMinchoRPro6N-W3フォント）:**
```
CID 25504 = 0
CID 25505 = 1
CID 25506 = 2
CID 25507 = 3
CID 25508 = 4
CID 25509 = 5
CID 25510 = 6
CID 25511 = 7（推測）
CID 25512 = 8
CID 25513 = 9（推測）
```

**変換式:** `数字 = CID - 25504`（CID 25504-25513の範囲）

### 4. その他のCID

| CID | フォント | 推測される用途 |
|-----|---------|--------------|
| 23075 | MFHSLine-W3 | 罫線・装飾文字 |
| 7962 | DFHSGothicRPro6N-W5 | ゴシック体文字 |
| 25165 | DFHSMinchoRPro6N-W3 | 不明（要調査） |
| 25524-25525 | DFHSMinchoRPro6N-W3 | 不明（要調査） |

### 5. pdfplumberの挙動

同じフォントでも処理方法により出力が異なる：

- `page.chars` プロパティ: PUA文字として出力（変換済み）
- `page.extract_text()` メソッド: CIDのまま残る場合がある

ヘッダー部分では`chars`がPUAを返すが、本文では`extract_text()`がCIDを返すケースがある。

## 解決策

### 方法1: PUA文字の変換（PyMuPDF出力向け）

```python
def convert_pua_digits(text: str) -> str:
    """PUA文字を数字に変換"""
    result = []
    for char in text:
        code = ord(char)
        if 0xE88A <= code <= 0xE893:
            result.append(str(code - 0xE88A))
        else:
            result.append(char)
    return ''.join(result)
```

### 方法2: CID文字列の変換（pdfplumber出力向け）

```python
import re

def convert_cid_digits(text: str) -> str:
    """(cid:XXXXX)形式を数字に変換"""
    def replace_cid(match):
        cid = int(match.group(1))
        if 25504 <= cid <= 25513:
            return str(cid - 25504)
        return match.group(0)  # 変換できない場合はそのまま

    return re.sub(r'\(cid:(\d+)\)', replace_cid, text)
```

## 今後の課題

1. **CID 25165, 25524, 25525** の正体を特定
2. **CID 23075**（罫線）の適切な処理方法
3. **CID 7962**（ゴシック体）の変換テーブル作成
4. DynaFont Pro 6N の完全なCIDマッピングテーブルの構築

## 結論

官報PDFの数字抽出問題は、DynaFontが独自のCID番号（25504-25513）を数字に割り当てていることが原因。標準のAdobe-Japan1-UCS2 CMapでは変換できないが、単純な計算式（CID - 25504）で数字に変換可能。

PyMuPDFはPUAへの変換を行うが表示できない。pdfplumberはCIDのまま出力。いずれの場合も、上記の変換処理を追加することで数字を正しく抽出できる。
