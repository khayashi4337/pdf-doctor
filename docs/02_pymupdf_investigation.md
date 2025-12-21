# PyMuPDF 内部CID処理の調査結果

## 調査日
2024-12-22

## 調査対象
- 官報PDF: `sample/20251219h016130001.pdf`
- PyMuPDF (MuPDF) のCID→Unicode変換メカニズム

---

## 1. MuPDFの組み込みCMapフォールバック機構

### ソースコード分析

MuPDFは `source/pdf/pdf-font.c` で以下のフォールバック処理を実装:

```c
// ToUnicode CMapがない場合、システムCMapをロード
if (!strcmp(collection, "Adobe-CNS1"))
    fontdesc->to_ttf_cmap = pdf_load_system_cmap(ctx, "Adobe-CNS1-UCS2");
else if (!strcmp(collection, "Adobe-GB1"))
    fontdesc->to_ttf_cmap = pdf_load_system_cmap(ctx, "Adobe-GB1-UCS2");
else if (!strcmp(collection, "Adobe-Japan1"))
    fontdesc->to_ttf_cmap = pdf_load_system_cmap(ctx, "Adobe-Japan1-UCS2");
else if (!strcmp(collection, "Adobe-Japan2"))
    fontdesc->to_ttf_cmap = pdf_load_system_cmap(ctx, "Adobe-Japan2-UCS2");
else if (!strcmp(collection, "Adobe-Korea1"))
    fontdesc->to_ttf_cmap = pdf_load_system_cmap(ctx, "Adobe-Korea1-UCS2");
```

### 組み込みCMapファイル

MuPDFは `resources/cmaps/` に71個のCMapファイルを内蔵:
- `Adobe-Japan1-UCS2` - 日本語CID→Unicode変換
- `Adobe-CNS1-UCS2` - 繁体字中国語
- `Adobe-GB1-UCS2` - 簡体字中国語
- `Adobe-Korea1-UCS2` - 韓国語
- 各種エンコーディング用CMap (90ms-RKSJ-H, UniJIS-* など)

参照: https://github.com/ArtifexSoftware/mupdf/tree/master/resources/cmaps

---

## 2. 官報PDFのフォント構造

### CIDSystemInfo (ROS: Registry-Ordering-Supplement)

| フォント名 | Registry | Ordering | Supplement |
|-----------|----------|----------|------------|
| DFHSMinchoRPro6N-W3 | Adobe | Japan1 | 6 |
| DFHSGothicRPro6N-W5 | Adobe | Japan1 | 6 |
| MFHSLine-W3 | Adobe | Npb1 | 6 |
| 一部フォント | Adobe | Identity | 6 |

### ToUnicode CMapの有無

| xref | フォント | ToUnicode |
|------|---------|-----------|
| 10 | DFHSMinchoRPro6N-W3-Identity-H | なし |
| 11 | DFHSMinchoRPro6N-W3-Identity-V | なし |
| 12 | DFHSMinchoRPro6N-W3-Identity-V | なし |
| 13 | DFHSGothicRPro6N-W5-Identity-H | なし |
| 14 | DFHSGothicRPro6N-W5-Identity-V | なし |
| 16 | DFHSMinchoRPro6N-W3-Identity-H | **あり** |
| 17 | MFHSLine-W3-Identity-H | **あり** |
| 23 | MFHSLine-W3-Identity-V | なし |

---

## 3. 重要な発見: PyMuPDFも完璧ではない

### 抽出テスト結果比較

| ライブラリ | 文字数 | CID残存 | 特記事項 |
|-----------|--------|---------|---------|
| PyMuPDF | 3396 | 0 | ヘッダー日付の数字が欠落 |
| pdfplumber | 3795 | 40 | CID残存あり |
| pdfminer.six | 3971 | 40 | CID残存あり |

### 具体的な問題箇所

**ヘッダー部分:**
- 期待: `令和六年十二月十九日`
- PyMuPDF: `令和年月日` ← 数字（六/十二/十九）が欠落
- pdfplumber: `(cid:25508)(cid:25507)(cid:25505)(cid:25504)...`

**本文の日付:**
- PyMuPDF: `令和七年十二月十九日` ← 正常に抽出

---

## 4. CID番号の範囲問題

### Adobe-Japan1-7の範囲
- 標準範囲: CID 0 〜 23059

### 検出されたCID番号

| CID | 範囲内/外 | 推定される文字 |
|-----|----------|--------------|
| 7962 | 範囲内 | 不明 |
| 23075 | **範囲外** | 不明 |
| 25504 | **範囲外** | おそらく数字 |
| 25505 | **範囲外** | おそらく数字 |
| 25507 | **範囲外** | おそらく数字 |
| 25508 | **範囲外** | おそらく数字 |
| 25512 | **範囲外** | 不明 |
| 25524 | **範囲外** | 不明 |
| 25525 | **範囲外** | 不明 |

### 範囲外CIDの原因（推測）

1. **フォント独自のCID拡張**: DynaFont (DFHSMinchoRPro6N) が独自のCID番号を使用
2. **GIDとCIDの混同**: Identity encodingではGlyph IDがそのままCIDとして扱われる
3. **Supplement 6特有**: Adobe-Japan1-6には追加グリフがある可能性

---

## 5. 技術的参照

### MuPDFソースコード
- フォント処理: https://github.com/ArtifexSoftware/mupdf/blob/master/source/pdf/pdf-font.c
- CMapロード: https://github.com/ArtifexSoftware/mupdf/blob/master/source/pdf/pdf-cmap-load.c
- Unicode変換: https://github.com/Ernest0x/mupdf/blob/master/pdf/pdf_unicode.c

### Adobe CMap Resources
- リポジトリ: https://github.com/adobe-type-tools/cmap-resources
- Adobe-Japan1-7: https://github.com/adobe-type-tools/cmap-resources/tree/master/Adobe-Japan1-7
- cid2code.txt (CID→Unicode変換表): 32カラムのタブ区切りファイル

### 関連Issue
- PyMuPDF #530: CMap/ToUnicode編集による文字マッピング修正
- PyMuPDF #365: Unicode 65533 (U+FFFD) 問題

---

## 6. PDF Doctor への実装提案

### 優先度高
1. **cmap-resources統合**: Adobe-Japan1-UCS2相当のCID→Unicode変換テーブルを組み込む
2. **範囲外CID対応**: フォント埋め込み情報からマッピングを解析

### 優先度中
3. **GID→CID変換**: Identity encoding時のマッピング処理
4. **フォント別対応**: DynaFont等の独自CID体系への対応

### 優先度低
5. **VLMフォールバック**: 変換不能な文字はVision APIでOCR

---

## 7. 結論

PyMuPDFが他のライブラリより優れている理由は、**組み込みのAdobe-Japan1-UCS2 CMap**によるフォールバック機構にある。ただし、以下の制限がある:

1. **標準CID範囲のみ対応**: CID 0-23059以外は変換できない
2. **フォント独自拡張に未対応**: DynaFont等の独自CIDは変換失敗
3. **Identity encoding問題**: GIDがそのまま使われるケースで問題

PDF Doctorでワンストップ解決を実現するには、PyMuPDFの限界を超える**カスタムCID変換機構**が必要。
