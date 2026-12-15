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
    # 化けた文字を掃除したテキスト。text には掃除の前の文字を残す。
    cleaned_text: str = ""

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

    # 化けた文字の掃除の表（化けた文字 → 置きかえる文字）
    #
    # 官報の DynaFont と罫線フォントは、Adobe-Japan1 の範囲外の CID を使い、ToUnicode も持たない。
    # PyMuPDF は Unicode が分からないとき、CID の番号をそのまま文字コードにして返す
    # （TEXT_CID_FOR_UNKNOWN_UNICODE）。たとえば CID 25524（㈠）は U+63B4 の「掴」になる。
    # どの字も本物の漢字としても出てくるので、字だけで決めず、
    # _clean_unmapped_characters() で化けたと確かめた文字にだけ使う。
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
        header_text = ' '.join(b.cleaned_text for b in header_blocks)
        header_text = self._cleanup_text(header_text)

        # セクション構築
        sections = []

        # 上部（目次等 - 右から左）
        if upper_blocks:
            upper_blocks.sort(key=lambda b: -b.cx)
            upper_text = '\n'.join(
                b.cleaned_text for b in upper_blocks if len(b.text.strip()) > 2
            )
            upper_text = self._cleanup_text(upper_text)
            sections.append(('目次・告示一覧', upper_text))

        # 下部（本文 - 右から左、上から下）
        if lower_blocks:
            lower_blocks.sort(key=lambda b: (-b.cx, b.cy))
            lower_text = '\n'.join(
                b.cleaned_text for b in lower_blocks if len(b.text.strip()) > 2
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
        page_blocks = page.get_text('blocks')
        unmapped_blocks = self._get_blocks_without_cid_fallback(page, page_blocks)

        for block, unmapped_block in zip(page_blocks, unmapped_blocks):
            x0, y0, x1, y1, text, block_no, block_type = block

            # テキストブロックのみ
            if block_type != 0:
                continue

            # テキスト処理
            # 1文字ずつ見比べるので、文字数が変わりうる処理より先に掃除する
            cleaned_text = self._clean_unmapped_characters(text, unmapped_block[4])
            text = self.converter.convert_pua_digits(text.replace('\n', ''))
            cleaned_text = self.converter.convert_pua_digits(cleaned_text.replace('\n', ''))

            if text.strip():
                blocks.append(TextBlock(
                    x0=x0, y0=y0, x1=x1, y1=y1,
                    text=text,
                    cleaned_text=cleaned_text,
                ))

        return blocks

    def _get_blocks_without_cid_fallback(self, page: fitz.Page, page_blocks: list) -> list:
        """
        Unicode が分からない文字を U+FFFD のままにして、ブロックを読み直す

        Args:
            page: 読むページ
            page_blocks: 既定の設定で読んだブロック

        Returns:
            list: page_blocks と同じ並びのブロック。読み直しが要らないときや、
                見比べられないとき（ブロックの数が合わない、PyMuPDF が古くて
                このフラグが無い）は page_blocks をそのまま返す
                （化けた証拠が無いことになり、何も掃除されない）
        """
        # 表の字が1つも無いページでは、2回目の読み取りを省く
        if not any(wrong in block[4] for block in page_blocks for wrong in self.PUA_CLEANUP):
            return page_blocks

        # PyMuPDF 1.23 の初めの版には、このフラグが無い
        cid_fallback_flag = getattr(fitz, 'TEXT_CID_FOR_UNKNOWN_UNICODE', None)
        if cid_fallback_flag is None:
            return page_blocks

        flags = fitz.TEXTFLAGS_BLOCKS & ~cid_fallback_flag
        unmapped_blocks = page.get_text('blocks', flags=flags)
        return unmapped_blocks if len(unmapped_blocks) == len(page_blocks) else page_blocks

    def _clean_unmapped_characters(self, text: str, unmapped_text: str) -> str:
        """
        化けた文字だけを PUA_CLEANUP で置きかえる

        Args:
            text: 既定の設定で読んだテキスト（分からない文字は CID の番号の文字になる）
            unmapped_text: 同じ場所を、分からない文字を U+FFFD のままにして読んだテキスト

        Returns:
            str: 掃除したテキスト。文字数が合わず見比べられないときは text のまま
                （化けた字が残るほうが、本物の漢字を消すより害が小さいため）
        """
        if len(text) != len(unmapped_text):
            return text
        return ''.join(
            self.PUA_CLEANUP.get(char, char) if unmapped_char == '\ufffd' else char
            for char, unmapped_char in zip(text, unmapped_text)
        )

    def _cleanup_text(self, text: str) -> str:
        """空白と空行を整理する（化けた文字の掃除は、ブロックを読むときに済ませてある）"""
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
