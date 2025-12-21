"""
CID→Unicode変換モジュール

Adobe-Japan1 CMapを使用してCID番号をUnicode文字に変換する。
"""

from __future__ import annotations

import re
from pathlib import Path
from functools import lru_cache


class CIDConverter:
    """CID→Unicode変換クラス"""

    # CID残存パターン: (cid:12345)
    CID_PATTERN = re.compile(r'\(cid:(\d+)\)')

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
        return self._cid_to_unicode.get(cid)

    def convert_text(self, text: str) -> str:
        """テキスト中の(cid:XXXXX)をUnicode文字に変換"""
        if not self._loaded:
            self.load_cmap()

        def replace_cid(match: re.Match) -> str:
            cid = int(match.group(1))
            unicode_char = self._cid_to_unicode.get(cid)
            if unicode_char:
                return unicode_char
            # 変換できない場合は元のまま
            return match.group(0)

        return self.CID_PATTERN.sub(replace_cid, text)

    def get_unconverted_cids(self, text: str) -> list[int]:
        """変換できなかったCID番号のリストを取得"""
        if not self._loaded:
            self.load_cmap()

        unconverted = []
        for match in self.CID_PATTERN.finditer(text):
            cid = int(match.group(1))
            if cid not in self._cid_to_unicode:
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
