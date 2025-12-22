"""
縦書きPDFテキスト抽出モジュール

官報などの縦書き日本語PDFから、読み順を考慮してテキストを抽出する。
PyMuPDFのブロック検出を使用し、右から左、上から下の順で連結する。
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import fitz

from .cid_converter import CIDConverter


@dataclass
class TextBlock:
    """テキストブロック"""
    x0: float
    y0: float
    x1: float
    y1: float
    text: str

    @property
    def cx(self) -> float:
        """中心X座標"""
        return (self.x0 + self.x1) / 2

    @property
    def cy(self) -> float:
        """中心Y座標"""
        return (self.y0 + self.y1) / 2

    @property
    def width(self) -> float:
        return self.x1 - self.x0

    @property
    def height(self) -> float:
        return self.y1 - self.y0


@dataclass
class ExtractedPage:
    """抽出されたページ"""
    page_number: int
    header: str
    sections: list[tuple[str, str]]  # (section_name, text)
    raw_blocks: list[TextBlock]


class VerticalTextExtractor:
    """縦書きPDFテキスト抽出クラス"""

    # デフォルトの領域境界（官報用）
    DEFAULT_HEADER_Y = 60
    DEFAULT_MID_Y = 430

    # PyMuPDFが誤変換するPUA文字のマッピング
    PUA_CLEANUP = {
        '掠': '',  # ページ番号記号
        '掣': '',
        '掤': '',
        '掦': '',
        '採': '',
        '推': '',
        '探': '',
        '掴': '㈠',  # 括弧付き漢数字（誤変換を修正）
        '掵': '㈡',
        '才': '',   # 特殊マーカー
        '娣': '',   # 罫線
    }

    def __init__(self, pdf_path: str | Path):
        self.pdf_path = Path(pdf_path)
        self.converter = CIDConverter()
        self._doc: fitz.Document | None = None

    def __enter__(self):
        self._doc = fitz.open(self.pdf_path)
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        if self._doc:
            self._doc.close()
            self._doc = None

    def extract_page(
        self,
        page_num: int = 0,
        header_y: float | None = None,
        mid_y: float | None = None,
    ) -> ExtractedPage:
        """
        ページからテキストを抽出

        Args:
            page_num: ページ番号（0始まり）
            header_y: ヘッダー領域の下端Y座標
            mid_y: 上部/下部の境界Y座標

        Returns:
            ExtractedPage: 抽出結果
        """
        if self._doc is None:
            raise RuntimeError("Use 'with' statement or call open() first")

        header_y = header_y or self.DEFAULT_HEADER_Y
        mid_y = mid_y or self.DEFAULT_MID_Y

        page = self._doc[page_num]
        blocks = self._extract_blocks(page)

        # 領域で分割
        header_blocks = [b for b in blocks if b.y0 < header_y]
        upper_blocks = [b for b in blocks if header_y <= b.y0 < mid_y]
        lower_blocks = [b for b in blocks if b.y0 >= mid_y]

        # ヘッダー（横書き - 左から右）
        header_blocks.sort(key=lambda b: b.x0)
        header_text = ' '.join(b.text for b in header_blocks)
        header_text = self._cleanup_text(header_text)

        # セクション構築
        sections = []

        # 上部（目次等 - 右から左）
        if upper_blocks:
            upper_blocks.sort(key=lambda b: -b.cx)
            upper_text = '\n'.join(
                b.text for b in upper_blocks if len(b.text.strip()) > 2
            )
            upper_text = self._cleanup_text(upper_text)
            sections.append(('目次・告示一覧', upper_text))

        # 下部（本文 - 右から左、上から下）
        if lower_blocks:
            lower_blocks.sort(key=lambda b: (-b.cx, b.cy))
            lower_text = '\n'.join(
                b.text for b in lower_blocks if len(b.text.strip()) > 2
            )
            lower_text = self._cleanup_text(lower_text)
            sections.append(('本文', lower_text))

        return ExtractedPage(
            page_number=page_num,
            header=header_text,
            sections=sections,
            raw_blocks=blocks,
        )

    def extract_all_text(
        self,
        page_num: int = 0,
        include_header: bool = True,
    ) -> str:
        """
        ページから全テキストを連結して抽出

        Args:
            page_num: ページ番号
            include_header: ヘッダーを含めるか

        Returns:
            str: 抽出されたテキスト
        """
        result = self.extract_page(page_num)

        parts = []
        if include_header and result.header:
            parts.append(result.header)

        for section_name, text in result.sections:
            parts.append(text)

        return '\n\n'.join(parts)

    def _extract_blocks(self, page: fitz.Page) -> list[TextBlock]:
        """ページからテキストブロックを抽出"""
        blocks = []

        for block in page.get_text('blocks'):
            x0, y0, x1, y1, text, block_no, block_type = block

            # テキストブロックのみ
            if block_type != 0:
                continue

            # テキスト処理
            text = text.replace('\n', '')
            text = self.converter.convert_pua_digits(text)

            if text.strip():
                blocks.append(TextBlock(
                    x0=x0, y0=y0, x1=x1, y1=y1,
                    text=text,
                ))

        return blocks

    def _cleanup_text(self, text: str) -> str:
        """テキストのクリーンアップ"""
        # PUA誤変換文字を修正
        for wrong, correct in self.PUA_CLEANUP.items():
            text = text.replace(wrong, correct)

        # 連続する空白を整理
        import re
        text = re.sub(r'[ 　]+', ' ', text)
        text = re.sub(r'\n{3,}', '\n\n', text)

        return text.strip()


def extract_vertical_text(
    pdf_path: str | Path,
    page_num: int = 0,
    output_format: Literal['text', 'structured'] = 'text',
) -> str | ExtractedPage:
    """
    縦書きPDFからテキストを抽出（ショートカット関数）

    Args:
        pdf_path: PDFファイルパス
        page_num: ページ番号
        output_format: 'text'で連結テキスト、'structured'で構造化データ

    Returns:
        str | ExtractedPage: 抽出結果
    """
    with VerticalTextExtractor(pdf_path) as extractor:
        if output_format == 'structured':
            return extractor.extract_page(page_num)
        else:
            return extractor.extract_all_text(page_num)
