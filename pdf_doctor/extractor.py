"""
テキスト抽出・後処理モジュール

複数ライブラリでの抽出と後処理（CID変換、正規化）を統合
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from .cid_converter import CIDConverter, get_converter


@dataclass
class ExtractionResult:
    """抽出結果"""
    text: str
    extractor: str
    cid_converted: int = 0      # 変換できたCID数
    cid_remaining: int = 0       # 残ったCID数
    kangxi_normalized: int = 0   # 正規化した康熙部首数
    unconverted_cids: list[int] = None

    def __post_init__(self):
        if self.unconverted_cids is None:
            self.unconverted_cids = []


class TextExtractor:
    """テキスト抽出・後処理クラス"""

    CID_PATTERN = re.compile(r'\(cid:(\d+)\)')
    KANGXI_RADICAL_RANGE = range(0x2F00, 0x2FD6)
    CJK_RADICAL_RANGE = range(0x2E80, 0x2EF4)

    def __init__(self, pdf_path: str | Path):
        self.pdf_path = Path(pdf_path)
        if not self.pdf_path.exists():
            raise FileNotFoundError(f"PDFファイルが見つかりません: {self.pdf_path}")
        self._converter = get_converter()

    def extract(
        self,
        extractor: Literal["auto", "pymupdf", "pdfplumber", "pdfminer"] = "auto",
        pages: list[int] | None = None,
        apply_cid_conversion: bool = True,
        apply_nfkc: bool = True,
    ) -> ExtractionResult:
        """
        テキストを抽出し、後処理を適用

        Args:
            extractor: 使用する抽出ライブラリ ("auto"で最適なものを自動選択)
            pages: 抽出するページ番号リスト (Noneで全ページ)
            apply_cid_conversion: CID→Unicode変換を適用
            apply_nfkc: NFKC正規化を適用
        """
        if extractor == "auto":
            extractor = self._select_best_extractor()

        # 抽出
        if extractor == "pymupdf":
            text = self._extract_pymupdf(pages)
        elif extractor == "pdfplumber":
            text = self._extract_pdfplumber(pages)
        elif extractor == "pdfminer":
            text = self._extract_pdfminer(pages)
        else:
            raise ValueError(f"Unknown extractor: {extractor}")

        # 後処理前のカウント
        cid_before = len(self.CID_PATTERN.findall(text))
        kangxi_before = self._count_kangxi(text)

        # CID変換
        cid_converted = 0
        unconverted_cids = []
        if apply_cid_conversion and cid_before > 0:
            text = self._converter.convert_text(text)
            cid_after = len(self.CID_PATTERN.findall(text))
            cid_converted = cid_before - cid_after
            unconverted_cids = self._converter.get_unconverted_cids(text)

        # NFKC正規化
        kangxi_normalized = 0
        if apply_nfkc:
            kangxi_after_before_nfkc = self._count_kangxi(text)
            text = unicodedata.normalize('NFKC', text)
            kangxi_after = self._count_kangxi(text)
            kangxi_normalized = kangxi_after_before_nfkc - kangxi_after

        cid_remaining = len(self.CID_PATTERN.findall(text))

        return ExtractionResult(
            text=text,
            extractor=extractor,
            cid_converted=cid_converted,
            cid_remaining=cid_remaining,
            kangxi_normalized=kangxi_normalized,
            unconverted_cids=unconverted_cids,
        )

    def _select_best_extractor(self) -> str:
        """最適な抽出ライブラリを選択"""
        # 簡易診断: PyMuPDFでCIDが残らなければPyMuPDF、残ればpdfplumberを試す
        try:
            text = self._extract_pymupdf([0])
            if "(cid:" not in text:
                return "pymupdf"
        except Exception:
            pass

        return "pdfplumber"

    def _extract_pymupdf(self, pages: list[int] | None) -> str:
        """PyMuPDFで抽出"""
        import fitz

        doc = fitz.open(self.pdf_path)
        texts = []

        page_nums = pages if pages else range(len(doc))
        for i in page_nums:
            if i < len(doc):
                texts.append(doc[i].get_text())

        doc.close()
        return "\n".join(texts)

    def _extract_pdfplumber(self, pages: list[int] | None) -> str:
        """pdfplumberで抽出"""
        import pdfplumber

        with pdfplumber.open(self.pdf_path) as pdf:
            texts = []
            page_nums = pages if pages else range(len(pdf.pages))
            for i in page_nums:
                if i < len(pdf.pages):
                    text = pdf.pages[i].extract_text() or ""
                    texts.append(text)

        return "\n".join(texts)

    def _extract_pdfminer(self, pages: list[int] | None) -> str:
        """pdfminer.sixで抽出"""
        from pdfminer.high_level import extract_text

        return extract_text(self.pdf_path, page_numbers=pages)

    def _count_kangxi(self, text: str) -> int:
        """康熙部首の数をカウント"""
        count = 0
        for char in text:
            code = ord(char)
            if code in self.KANGXI_RADICAL_RANGE or code in self.CJK_RADICAL_RANGE:
                count += 1
        return count


def extract_text(
    pdf_path: str | Path,
    extractor: str = "auto",
    pages: list[int] | None = None,
) -> str:
    """
    PDFからテキストを抽出（ショートカット関数）

    最適なライブラリを自動選択し、CID変換とNFKC正規化を適用
    """
    ex = TextExtractor(pdf_path)
    result = ex.extract(extractor=extractor, pages=pages)
    return result.text
