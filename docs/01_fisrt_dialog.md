## PDF Doctor プロジェクト背景資料

### 解決したい課題

日本語PDF（特に官報などの公的文書）(sample/20251219h016130001.pdf)からテキストを抽出しようとすると、以下の問題が発生する：

```
期待: "令和六年十二月十九日"
実際: "令和(cid:25508)年(cid:25507)月(cid:25505)日"  ← CID番号が残る
または: "⾒る" ← 「見」が康熙部首「⾒」に化ける
```

### 問題の根本原因

```
┌─────────────────────────────────────────────────────────────┐
│                    PDFの内部構造                            │
├─────────────────────────────────────────────────────────────┤
│  描画命令: <09C4> Tj  ←「CID+2500番のグリフを描画せよ」     │
│                                                             │
│  フォント埋め込み: あり → 画面表示はOK                      │
│                                                             │
│  ToUnicode CMap: なし or 間違っている → テキスト抽出NG     │
└─────────────────────────────────────────────────────────────┘
```

PDFは「見た目」を保証するフォーマットであり、「テキストの意味」は二の次。ToUnicode CMap（CID番号→Unicode変換表）が：
- **ない場合**: `(cid:12345)` がそのまま出力される
- **間違っている場合**: 康熙部首（U+2F00-2FD5）に誤変換される

### 問題の3パターン

| パターン | ToUnicode CMap | 症状 | 対処法 |
|----------|----------------|------|--------|
| A: 正常 | 正しくある | 正常抽出 | そのまま使える |
| B: 間違い | あるが誤り | 康熙部首化け | NFKC正規化 or pdf-fix-tuc |
| C: 欠落 | ない | `(cid:XXXXX)` | CMap後処理 or VLM OCR |

官報は**パターンC**（ToUnicode CMapがない）。

### なぜ診断ツールが必要か

1. **問題の切り分けが難しい**: どのパターンか判断するには内部構造の知識が必要
2. **ライブラリごとに結果が異なる**: PyMuPDF/pdfplumber/pdfminer.sixで挙動が違う
3. **対処法が複数ある**: 問題パターンによって最適解が異なる
4. **日本語特化の情報が少ない**: 英語圏のツールは日本語CID問題を考慮していない

### PDF Doctorの設計思想

```
入力: PDF → 診断 → レポート + 推奨アクション
                    ├── フォント情報（ToUnicode有無等）
                    ├── 抽出テスト（3ライブラリ比較）
                    ├── 問題検出（CID残存、康熙部首等）
                    └── 対処法の提案
```

### 現在の実装状況

**完了:**
- 基本的な診断フレームワーク
- PyMuPDF/pdfplumber/pdfminer.sixでの抽出テスト
- CID残存・康熙部首・U+FFFD検出
- Rich による美しいターミナル出力
- CLI (`pdf-doctor file.pdf`)

**未実装・改善候補:**
1. **CID→Unicode自動変換機能**: cmap-resources (Adobe-Japan1) を使った後処理
2. **フォント詳細分析**: Registry/Ordering/Supplement (ROS) の確認
3. **縦書き検出**: Identity-V の適切な処理
4. **PDF修復提案**: pdf-fix-tuc 呼び出し連携
5. **VLMフォールバック**: CID残存時にClaude Vision APIで補完
6. **バッチ処理**: ディレクトリ一括診断
7. **レポート出力**: HTML/Markdown形式

### 技術的な参考情報

**重要リソース:**
- [adobe-type-tools/cmap-resources](https://github.com/adobe-type-tools/cmap-resources) - CID↔Unicode変換表
- [trueroad/pdf-fix-tuc](https://github.com/trueroad/pdf-fix-tuc) - ToUnicode CMap修正ツール
- [NTT Tech Conference #5 資料](https://www.slideshare.net/slideshow/pdfcidgid/243481295) - CID/GID問題の詳細解説

**Adobe-Japan1 CID体系:**
```
cmap-resources/Adobe-Japan1-7/cid2code.txt
  CID番号 → Unicode のマッピング
  例: 1887 → 898B (「見」)
```

**康熙部首問題の具体例:**
```
正しい文字        誤変換先           Unicode
見 (U+898B)  →  ⾒ (U+2F92)    康熙部首
高 (U+9AD8)  →  ⾼ (U+2FBC)    康熙部首
長 (U+9577)  →  ⾧ (U+2FA7)    康熙部首
```

### 官報PDFでの実測結果

```
ライブラリ      CID残存  備考
PyMuPDF         0       ← 最良（独自CMap処理あり？）
pdfplumber      40      pdfminer.six依存
pdfminer.six    40      CMap更新で改善可能性あり
```

### 今後の展開案

1. **短期**: CID後処理変換機能の追加
2. **中期**: VLM連携によるハイブリッドOCR
3. **長期**: PyPI公開、日本語PDF処理のデファクト診断ツール化