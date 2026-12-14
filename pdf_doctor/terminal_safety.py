"""
ターミナルに出す文字を安全にするための関数

PDF の中の文字（フォント名、抽出したテキストなど）やファイル名は、
読ませた PDF を作った人が自由に決められる。そのまま表示すると、
- Rich の書式（[link=...] など）として解釈され、偽のリンクが出たり、
  書式の閉じだけを入れられて MarkupError で落ちたりする
- エスケープシーケンスがターミナルに届き、タイトルの書き換えなどをされる
ので、表示の前にここを通す。
"""

from __future__ import annotations

import re

from rich.markup import escape

# 改行（\n）とタブ（\t）以外の制御文字。C0（0x00-0x1F）、DEL（0x7F）、C1（0x80-0x9F）。
# ESC（0x1B）や BEL（0x07）を含むので、エスケープシーケンスは働かなくなる。
_CONTROL_CHARACTERS_EXCEPT_NEWLINE_AND_TAB = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f]")


def strip_control_characters(text: str) -> str:
    """改行とタブ以外の制御文字を取り除く。

    Args:
        text: PDF などから来た、信用できない文字列。

    Returns:
        制御文字を取り除いた文字列。改行とタブは残す。
    """
    return _CONTROL_CHARACTERS_EXCEPT_NEWLINE_AND_TAB.sub("", text)


def markup_safe(value: object) -> str:
    """Rich の書式の中に埋め込んでも、書式として解釈されない文字列にする。

    Args:
        value: PDF やファイル名から来た、信用できない値（文字列以外は str() で変換）。

    Returns:
        制御文字を取り除き、Rich の書式の記号をエスケープした文字列。
    """
    return escape(strip_control_characters(str(value)))
