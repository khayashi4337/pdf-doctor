"""
PDF診断コアモジュール

日本語PDFのテキスト抽出に関する問題を検出し、
適切な対処法を提案する。
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Optional


class DiagnosisLevel(Enum):
    """診断結果レベル"""
    OK = "ok"
    WARNING = "warning"
    ERROR = "error"
    
    @property
    def icon(self) -> str:
        return {
            DiagnosisLevel.OK: "✅",
            DiagnosisLevel.WARNING: "⚠️",
            DiagnosisLevel.ERROR: "❌",
        }[self]
    
    @property
    def label(self) -> str:
        return {
            DiagnosisLevel.OK: "正常",
            DiagnosisLevel.WARNING: "要注意",
            DiagnosisLevel.ERROR: "問題あり",
        }[self]


class ProblemType(Enum):
    """検出された問題の種類"""
    NO_TOUNICODE = "no_tounicode"           # ToUnicode CMapがない
    WRONG_TOUNICODE = "wrong_tounicode"     # ToUnicode CMapが間違っている（康熙部首問題）
    CID_REMAINING = "cid_remaining"         # CIDが残存している
    FONT_NOT_EMBEDDED = "font_not_embedded" # フォントが埋め込まれていない
    IDENTITY_ENCODING = "identity_encoding" # Identity-H/V エンコーディング
    VERTICAL_TEXT = "vertical_text"         # 縦書きテキスト検出


@dataclass
class FontInfo:
    """フォント情報"""
    name: str
    font_type: str
    encoding: str
    embedded: bool
    subset: bool
    has_tounicode: bool
    xref: int = 0
    
    @property
    def is_cid_font(self) -> bool:
        """CIDフォントかどうか"""
        return "CID" in self.font_type or "Type0" in self.font_type
    
    @property
    def is_identity_encoding(self) -> bool:
        """Identity-H/V エンコーディングかどうか"""
        return self.encoding and "Identity" in self.encoding


@dataclass
class Problem:
    """検出された問題"""
    problem_type: ProblemType
    level: DiagnosisLevel
    description: str
    font_name: Optional[str] = None
    details: Optional[str] = None
    recommendation: str = ""


@dataclass
class ExtractionTest:
    """テキスト抽出テスト結果"""
    extractor_name: str
    success: bool
    text_length: int
    cid_count: int
    cid_examples: list[str] = field(default_factory=list)
    kangxi_count: int = 0
    kangxi_examples: list[str] = field(default_factory=list)
    replacement_char_count: int = 0  # U+FFFD の数
    error_message: Optional[str] = None


@dataclass
class PDFDiagnosis:
    """PDF診断結果"""
    filepath: Path
    page_count: int
    fonts: list[FontInfo]
    problems: list[Problem]
    extraction_tests: list[ExtractionTest]
    overall_level: DiagnosisLevel = DiagnosisLevel.OK
    recommended_action: str = ""
    
    def __post_init__(self):
        """総合判定を計算"""
        self._calculate_overall()
    
    def _calculate_overall(self):
        """問題から総合判定を算出"""
        if not self.problems:
            self.overall_level = DiagnosisLevel.OK
            self.recommended_action = "テキスト抽出可能です。pdfplumber または PyMuPDF で抽出できます。"
            return
        
        has_error = any(p.level == DiagnosisLevel.ERROR for p in self.problems)
        has_warning = any(p.level == DiagnosisLevel.WARNING for p in self.problems)
        
        if has_error:
            self.overall_level = DiagnosisLevel.ERROR
            self._set_error_recommendation()
        elif has_warning:
            self.overall_level = DiagnosisLevel.WARNING
            self._set_warning_recommendation()
        else:
            self.overall_level = DiagnosisLevel.OK
            self.recommended_action = "テキスト抽出可能です。"
    
    def _set_error_recommendation(self):
        """エラー時の推奨アクションを設定"""
        problem_types = {p.problem_type for p in self.problems if p.level == DiagnosisLevel.ERROR}
        
        recommendations = []
        
        if ProblemType.CID_REMAINING in problem_types:
            recommendations.append(
                "CIDが残存しています。Adobe-Japan1 CMapリソースを使った後処理変換、"
                "またはVLM（Claude Vision等）によるOCRを推奨します。"
            )
        
        if ProblemType.NO_TOUNICODE in problem_types:
            recommendations.append(
                "ToUnicode CMapがありません。pdfminer.sixのCMap更新、"
                "またはcmap-resourcesによる後処理変換を試してください。"
            )
        
        if ProblemType.FONT_NOT_EMBEDDED in problem_types:
            recommendations.append(
                "フォントが埋め込まれていません。システムフォントに依存するため、"
                "環境によって結果が異なる可能性があります。"
            )
        
        self.recommended_action = " ".join(recommendations) if recommendations else "VLMによるOCRを推奨します。"
    
    def _set_warning_recommendation(self):
        """警告時の推奨アクションを設定"""
        problem_types = {p.problem_type for p in self.problems if p.level == DiagnosisLevel.WARNING}
        
        if ProblemType.WRONG_TOUNICODE in problem_types:
            self.recommended_action = (
                "康熙部首への誤変換が検出されました。抽出後に unicodedata.normalize('NFKC', text) "
                "で正規化するか、pdf-fix-tuc でPDFを修正してください。"
            )
        elif ProblemType.VERTICAL_TEXT in problem_types:
            self.recommended_action = (
                "縦書きテキストが検出されました。抽出ツールによっては読み順が乱れる可能性があります。"
            )
        else:
            self.recommended_action = "テキスト抽出は可能ですが、結果を確認してください。"


class PDFDoctor:
    """PDF診断クラス"""
    
    # 康熙部首の範囲
    KANGXI_RADICAL_RANGE = range(0x2F00, 0x2FD6)
    # CJK部首補助の範囲
    CJK_RADICAL_RANGE = range(0x2E80, 0x2EF4)
    # CIDパターン
    CID_PATTERN = re.compile(r'\(cid:(\d+)\)')
    
    def __init__(self, pdf_path: str | Path):
        self.pdf_path = Path(pdf_path)
        if not self.pdf_path.exists():
            raise FileNotFoundError(f"PDFファイルが見つかりません: {self.pdf_path}")
    
    def diagnose(self) -> PDFDiagnosis:
        """PDFを診断"""
        fonts = self._extract_font_info()
        problems = self._detect_problems(fonts)
        extraction_tests = self._run_extraction_tests()
        
        # 抽出テストからも問題を検出
        problems.extend(self._problems_from_extraction(extraction_tests))
        
        # ページ数を取得
        page_count = self._get_page_count()
        
        return PDFDiagnosis(
            filepath=self.pdf_path,
            page_count=page_count,
            fonts=fonts,
            problems=problems,
            extraction_tests=extraction_tests,
        )
    
    def _get_page_count(self) -> int:
        """ページ数を取得"""
        try:
            import fitz
            doc = fitz.open(self.pdf_path)
            count = len(doc)
            doc.close()
            return count
        except Exception:
            return 0
    
    def _extract_font_info(self) -> list[FontInfo]:
        """フォント情報を抽出"""
        fonts = []
        try:
            import fitz
            doc = fitz.open(self.pdf_path)
            
            seen = set()
            for page in doc:
                for font in page.get_fonts(full=True):
                    xref, ext, font_type, name, encoding, *_ = font
                    
                    # 重複排除
                    key = (name, font_type, encoding)
                    if key in seen:
                        continue
                    seen.add(key)
                    
                    # ToUnicode の有無を確認
                    has_tounicode = self._check_tounicode(doc, xref)
                    
                    fonts.append(FontInfo(
                        name=name or "(unknown)",
                        font_type=font_type or "(unknown)",
                        encoding=encoding or "",
                        embedded=bool(ext),
                        subset="+" in (name or ""),
                        has_tounicode=has_tounicode,
                        xref=xref,
                    ))
            
            doc.close()
        except Exception as e:
            # フォント情報取得に失敗しても続行
            pass
        
        return fonts
    
    def _check_tounicode(self, doc, xref: int) -> bool:
        """ToUnicode CMapの有無を確認"""
        try:
            font_dict = doc.xref_object(xref)
            return "ToUnicode" in font_dict
        except Exception:
            return False
    
    def _detect_problems(self, fonts: list[FontInfo]) -> list[Problem]:
        """フォント情報から問題を検出"""
        problems = []
        
        for font in fonts:
            # ToUnicode がない CID フォント
            if font.is_cid_font and not font.has_tounicode:
                problems.append(Problem(
                    problem_type=ProblemType.NO_TOUNICODE,
                    level=DiagnosisLevel.ERROR,
                    description=f"ToUnicode CMapがありません",
                    font_name=font.name,
                    details=f"フォントタイプ: {font.font_type}, エンコーディング: {font.encoding}",
                    recommendation="cmap-resourcesを使った後処理変換、またはVLM OCRを検討",
                ))
            
            # Identity エンコーディングで ToUnicode なし
            if font.is_identity_encoding and not font.has_tounicode:
                problems.append(Problem(
                    problem_type=ProblemType.IDENTITY_ENCODING,
                    level=DiagnosisLevel.ERROR,
                    description=f"Identity-H/V エンコーディングで ToUnicode がありません",
                    font_name=font.name,
                    recommendation="Adobe-Japan1 CMapマッピングが必要",
                ))
            
            # フォント未埋め込み
            if not font.embedded:
                problems.append(Problem(
                    problem_type=ProblemType.FONT_NOT_EMBEDDED,
                    level=DiagnosisLevel.WARNING,
                    description=f"フォントが埋め込まれていません",
                    font_name=font.name,
                    recommendation="システムフォントに依存します",
                ))
        
        return problems
    
    def _run_extraction_tests(self) -> list[ExtractionTest]:
        """各ライブラリでテキスト抽出をテスト"""
        tests = []
        
        # PyMuPDF
        tests.append(self._test_pymupdf())
        
        # pdfplumber
        tests.append(self._test_pdfplumber())
        
        # pdfminer.six
        tests.append(self._test_pdfminer())
        
        return tests
    
    def _test_pymupdf(self) -> ExtractionTest:
        """PyMuPDFでテスト"""
        try:
            import fitz
            doc = fitz.open(self.pdf_path)
            
            # 最初の数ページをテスト
            texts = []
            for i, page in enumerate(doc):
                if i >= 3:  # 最大3ページ
                    break
                texts.append(page.get_text())
            
            doc.close()
            text = "\n".join(texts)
            
            return self._analyze_extracted_text("PyMuPDF", text)
        except Exception as e:
            return ExtractionTest(
                extractor_name="PyMuPDF",
                success=False,
                text_length=0,
                cid_count=0,
                error_message=str(e),
            )
    
    def _test_pdfplumber(self) -> ExtractionTest:
        """pdfplumberでテスト"""
        try:
            import pdfplumber
            
            with pdfplumber.open(self.pdf_path) as pdf:
                texts = []
                for i, page in enumerate(pdf.pages):
                    if i >= 3:
                        break
                    text = page.extract_text() or ""
                    texts.append(text)
            
            text = "\n".join(texts)
            return self._analyze_extracted_text("pdfplumber", text)
        except Exception as e:
            return ExtractionTest(
                extractor_name="pdfplumber",
                success=False,
                text_length=0,
                cid_count=0,
                error_message=str(e),
            )
    
    def _test_pdfminer(self) -> ExtractionTest:
        """pdfminer.sixでテスト"""
        try:
            from pdfminer.high_level import extract_text
            
            # 最初の3ページのみ
            text = extract_text(self.pdf_path, page_numbers=[0, 1, 2])
            return self._analyze_extracted_text("pdfminer.six", text)
        except Exception as e:
            return ExtractionTest(
                extractor_name="pdfminer.six",
                success=False,
                text_length=0,
                cid_count=0,
                error_message=str(e),
            )
    
    def _analyze_extracted_text(self, extractor_name: str, text: str) -> ExtractionTest:
        """抽出テキストを分析"""
        # CID 残存チェック
        cid_matches = self.CID_PATTERN.findall(text)
        cid_examples = [f"(cid:{m})" for m in cid_matches[:5]]
        
        # 康熙部首チェック
        kangxi_chars = []
        for char in text:
            code = ord(char)
            if code in self.KANGXI_RADICAL_RANGE or code in self.CJK_RADICAL_RANGE:
                kangxi_chars.append(char)
        
        # 置換文字 (U+FFFD) チェック
        replacement_count = text.count('\ufffd')
        
        return ExtractionTest(
            extractor_name=extractor_name,
            success=True,
            text_length=len(text),
            cid_count=len(cid_matches),
            cid_examples=cid_examples,
            kangxi_count=len(kangxi_chars),
            kangxi_examples=list(set(kangxi_chars))[:10],
            replacement_char_count=replacement_count,
        )
    
    def _problems_from_extraction(self, tests: list[ExtractionTest]) -> list[Problem]:
        """抽出テスト結果から問題を検出"""
        problems = []
        
        for test in tests:
            if not test.success:
                continue
            
            # CID 残存
            if test.cid_count > 0:
                problems.append(Problem(
                    problem_type=ProblemType.CID_REMAINING,
                    level=DiagnosisLevel.ERROR,
                    description=f"{test.extractor_name}: CIDが {test.cid_count} 個残存",
                    details=f"例: {', '.join(test.cid_examples)}",
                    recommendation="cmap-resourcesでCID→Unicode変換が必要",
                ))
            
            # 康熙部首
            if test.kangxi_count > 0:
                problems.append(Problem(
                    problem_type=ProblemType.WRONG_TOUNICODE,
                    level=DiagnosisLevel.WARNING,
                    description=f"{test.extractor_name}: 康熙部首が {test.kangxi_count} 文字検出",
                    details=f"例: {', '.join(test.kangxi_examples)}",
                    recommendation="unicodedata.normalize('NFKC', text) で正規化",
                ))
        
        return problems
