"""
CID→Unicode変換モジュール

Adobe-Japan1 CMapを使用してCID番号をUnicode文字に変換する。
DynaFont独自CID（数字）およびPUA文字の変換にも対応。
"""

from __future__ import annotations

import re
from pathlib import Path
from functools import lru_cache


class CIDConverter:
    """CID→Unicode変換クラス"""

    # CID残存パターン: (cid:12345)
    CID_PATTERN = re.compile(r'\(cid:(\d+)\)')

    # DynaFont独自CID→数字マッピング（官報PDFで使用）
    # DFHSMinchoRPro6N-W3, DFHSGothicRPro6N-W5 フォント
    DYNAFONT_DIGIT_CID_BASE = 25504  # CID 25504 = '0', 25513 = '9'

    # PUA（Private Use Area）→数字マッピング
    # PyMuPDFがDynaFont CIDを変換した結果
    PUA_DIGIT_BASE = 0xE88A  # U+E88A = '0', U+E893 = '9'

    # DynaFont特殊文字マッピング（官報PDF固有）
    DYNAFONT_SPECIAL_CID = {
        25165: '▷',  # 目次マーカー（右向き白三角）
        25524: '㈠',  # 括弧付き漢数字「一」
        25525: '㈡',  # 括弧付き漢数字「二」
    }

    def __init__(self):
        self._cid_to_unicode: dict[int, str] = {}
        self._loaded = False

    def load_cmap(self, cmap_path: Path | None = None) -> None:
        """CMapファイルを読み込む"""
        if cmap_path is None:
            # デフォルトのCMapファイル
            cmap_path = Path(__file__).parent / "data" / "Adobe-Japan1-UCS2.cmap"

        if not cmap_path.exists():
            raise FileNotFoundError(f"CMapファイルが見つかりません: {cmap_path}")

        self._parse_cmap(cmap_path)
        self._loaded = True

    def _parse_cmap(self, cmap_path: Path) -> None:
        """CMapファイルをパース"""
        content = cmap_path.read_text(encoding='utf-8', errors='ignore')

        # bfchar セクションをパース: <CID> <Unicode>
        bfchar_pattern = re.compile(
            r'beginbfchar\s*(.*?)\s*endbfchar',
            re.DOTALL
        )

        for match in bfchar_pattern.finditer(content):
            section = match.group(1)
            # 各行: <XXXX> <YYYY>
            for line in section.strip().split('\n'):
                line = line.strip()
                if not line or line.startswith('%'):
                    continue
                parts = re.findall(r'<([0-9a-fA-F]+)>', line)
                if len(parts) >= 2:
                    try:
                        cid = int(parts[0], 16)
                        unicode_val = int(parts[1], 16)
                        # 有効なUnicode範囲のみ (0x0000-0x10FFFF)
                        if 0 <= unicode_val <= 0x10FFFF:
                            self._cid_to_unicode[cid] = chr(unicode_val)
                    except (ValueError, OverflowError):
                        continue

        # bfrange セクションをパース: <CID_start> <CID_end> <Unicode_start>
        bfrange_pattern = re.compile(
            r'beginbfrange\s*(.*?)\s*endbfrange',
            re.DOTALL
        )

        for match in bfrange_pattern.finditer(content):
            section = match.group(1)
            for line in section.strip().split('\n'):
                line = line.strip()
                if not line or line.startswith('%'):
                    continue
                parts = re.findall(r'<([0-9a-fA-F]+)>', line)
                if len(parts) >= 3:
                    try:
                        cid_start = int(parts[0], 16)
                        cid_end = int(parts[1], 16)
                        unicode_start = int(parts[2], 16)

                        for i, cid in enumerate(range(cid_start, cid_end + 1)):
                            unicode_val = unicode_start + i
                            if 0 <= unicode_val <= 0x10FFFF:
                                self._cid_to_unicode[cid] = chr(unicode_val)
                    except (ValueError, OverflowError):
                        continue

    def convert_cid(self, cid: int) -> str | None:
        """CID番号をUnicode文字に変換"""
        if not self._loaded:
            self.load_cmap()

        # 1. 標準CMapで変換を試みる
        if cid in self._cid_to_unicode:
            return self._cid_to_unicode[cid]

        # 2. DynaFont数字CID (25504-25513 → '0'-'9')
        if self.DYNAFONT_DIGIT_CID_BASE <= cid <= self.DYNAFONT_DIGIT_CID_BASE + 9:
            return str(cid - self.DYNAFONT_DIGIT_CID_BASE)

        # 3. DynaFont特殊文字（▷, ㈠, ㈡など）
        if cid in self.DYNAFONT_SPECIAL_CID:
            return self.DYNAFONT_SPECIAL_CID[cid]

        return None

    def convert_text(self, text: str) -> str:
        """テキスト中の(cid:XXXXX)をUnicode文字に変換"""
        if not self._loaded:
            self.load_cmap()

        def replace_cid(match: re.Match) -> str:
            cid = int(match.group(1))
            unicode_char = self.convert_cid(cid)
            if unicode_char:
                return unicode_char
            # 変換できない場合は元のまま
            return match.group(0)

        # 1. CID文字列を変換
        result = self.CID_PATTERN.sub(replace_cid, text)

        # 2. PUA文字を数字に変換
        result = self.convert_pua_digits(result)

        return result

    def convert_pua_digits(self, text: str) -> str:
        """PUA文字（U+E88A-U+E893）を数字に変換"""
        result = []
        for char in text:
            code = ord(char)
            if self.PUA_DIGIT_BASE <= code <= self.PUA_DIGIT_BASE + 9:
                result.append(str(code - self.PUA_DIGIT_BASE))
            else:
                result.append(char)
        return ''.join(result)

    def get_unconverted_cids(self, text: str) -> list[int]:
        """変換できなかったCID番号のリストを取得"""
        if not self._loaded:
            self.load_cmap()

        unconverted = []
        for match in self.CID_PATTERN.finditer(text):
            cid = int(match.group(1))
            if self.convert_cid(cid) is None:
                unconverted.append(cid)
        return list(set(unconverted))

    @property
    def cid_count(self) -> int:
        """登録されているCID数"""
        if not self._loaded:
            self.load_cmap()
        return len(self._cid_to_unicode)

    @property
    def cid_range(self) -> tuple[int, int]:
        """CID番号の範囲"""
        if not self._loaded:
            self.load_cmap()
        if not self._cid_to_unicode:
            return (0, 0)
        return (min(self._cid_to_unicode.keys()), max(self._cid_to_unicode.keys()))


@lru_cache(maxsize=1)
def get_converter() -> CIDConverter:
    """シングルトンのCIDConverterを取得"""
    converter = CIDConverter()
    converter.load_cmap()
    return converter


def convert_cid_text(text: str) -> str:
    """テキスト中のCIDをUnicodeに変換（ショートカット関数）"""
    return get_converter().convert_text(text)
