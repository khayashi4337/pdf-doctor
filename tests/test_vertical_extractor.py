"""縦書き抽出の、化けた文字の掃除のテスト

官報と同じ構造（Adobe-Japan1、Identity-H/V、ToUnicode なし）の PDF を、CID を直接指定して作る。
フォントは埋め込まない。実物の官報 PDF は、リポジトリに入れていないので使わない。
"""

import fitz
import pytest

from pdf_doctor import CIDConverter, VerticalTextExtractor

MINCHO = "DFHSMinchoRPro6N-W3"
RULED_LINE = "MFHSLine-W3"
HEADER_Y = 800  # PDF の座標（下が 0）。上から約 42pt で、ヘッダー領域に入る
UPPER_Y = 700
LOWER_Y = 350


def to_cids(text):
    """文字列を、標準の Adobe-Japan1 の CID のリストにする。"""
    converter = CIDConverter()
    converter.load_cmap()
    cid_by_char = {}
    for cid, char in converter._cid_to_unicode.items():
        cid_by_char.setdefault(char, cid)
    return [cid_by_char[char] for char in text]


def write_pdf(path, runs):
    """
    CID を直接指定した1ページの PDF を書く。

    Args:
        path: 書き出す場所
        runs: (フォント名, "Identity-H" か "Identity-V", x, y, CID のリスト) のリスト
    """
    fonts = sorted({(name, encoding) for name, encoding, *_ in runs})
    font_objects = [
        f"<< /Type /Font /Subtype /Type0 /BaseFont /{name} /Encoding /{encoding} /DescendantFonts ["
        f"<< /Type /Font /Subtype /CIDFontType0 /BaseFont /{name} /DW 1000 "
        "/CIDSystemInfo << /Registry (Adobe) /Ordering (Japan1) /Supplement 6 >> "
        f"/FontDescriptor << /Type /FontDescriptor /FontName /{name} /Flags 4 "
        "/FontBBox [0 -200 1000 900] /ItalicAngle 0 /Ascent 880 /Descent -120 "
        "/CapHeight 700 /StemV 80 >> >>] >>"
        for name, encoding in fonts
    ]
    content = "\n".join(
        f"BT /F{fonts.index((name, encoding))} 10 Tf 1 0 0 1 {x} {y} Tm "
        f"<{''.join(f'{cid:04x}' for cid in cids)}> Tj ET"
        for name, encoding, x, y, cids in runs
    )
    # オブジェクト 1〜4 は固定なので、フォントは 5 番から始まる
    resources = " ".join(f"/F{index} {index + 5} 0 R" for index in range(len(fonts)))
    objects = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R "
        f"/Resources << /Font << {resources} >> >> >>",
        f"<< /Length {len(content)} >>\nstream\n{content}\nendstream",
        *font_objects,
    ]
    body, offsets = "%PDF-1.5\n", []
    for number, definition in enumerate(objects, start=1):
        offsets.append(len(body))
        body += f"{number} 0 obj\n{definition}\nendobj\n"
    table = "".join(f"{offset:010d} 00000 n \n" for offset in offsets)
    path.write_bytes(
        f"{body}xref\n0 {len(objects) + 1}\n0000000000 65535 f \n{table}"
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
        f"startxref\n{len(body)}\n%%EOF\n".encode("ascii")
    )


@pytest.fixture
def extract(tmp_path):
    """CID の並びから PDF を作り、1ページ目の抽出結果を返す関数。"""

    def run(*runs):
        path = tmp_path / "page.pdf"
        write_pdf(path, runs)
        with VerticalTextExtractor(path) as extractor:
            return extractor.extract_page(0)

    return run


@pytest.mark.parametrize(
    "text",
    [
        *["DX推進", "採用する", "探す方法", "才能がある", "掴む手", "掠奪品", "掣肘する"],
        *VerticalTextExtractor.PUA_CLEANUP,
    ],
)
def test_real_kanji_are_kept(extract, text):
    """標準の CID で書かれた本物の漢字は、表にある字でも、そのまま残る。"""
    # 短いブロックを捨てる処理に当たらないよう、前後に文字を足す
    page = extract((MINCHO, "Identity-V", 500, LOWER_Y, to_cids(f"本文{text}以上")))
    assert page.sections == [("本文", f"本文{text}以上")]


@pytest.mark.parametrize("garbled, cleaned", VerticalTextExtractor.PUA_CLEANUP.items())
def test_out_of_range_cids_are_cleaned(extract, garbled, cleaned):
    """範囲外の CID から化けた文字は、これまでどおり掃除される（元の目的）。"""
    font = RULED_LINE if garbled == "娣" else MINCHO
    # 化けた字の文字コードは、元の CID の番号と同じ
    cids = to_cids("告示") + [ord(garbled)] + to_cids("一覧")
    page = extract((font, "Identity-V", 500, UPPER_Y, cids))
    assert page.sections == [("目次・告示一覧", f"告示{cleaned}一覧")]
    assert garbled in page.raw_blocks[0].text


def test_same_character_real_and_garbled_in_one_column(extract):
    """1列の中に、本物の「推」と化けた「推」が並んでいても、化けたほうだけを消す。"""
    cids = [25165, *to_cids("DX推進"), 25512, 25524, *to_cids("採用"), 25505]
    page = extract((MINCHO, "Identity-V", 500, LOWER_Y, cids))
    assert page.sections == [("本文", "DX推進㈠採用")]


def test_header(extract):
    """横書きのヘッダーでも、本物は残り、化けたものは消える。"""
    page = extract((MINCHO, "Identity-H", 60, HEADER_Y, to_cids("採用官報") + [25505, 25506]))
    assert page.header == "採用官報"


def test_text_is_kept_when_comparison_is_impossible(tmp_path):
    """2回の読み取りの文字数が合わないときは、化けた証拠が無いので、何も消さない。"""
    extractor = VerticalTextExtractor(tmp_path / "unused.pdf")
    assert extractor._clean_unmapped_characters("推進", "�") == "推進"


def test_text_is_kept_when_pymupdf_has_no_flag(extract, monkeypatch):
    """フラグの無い古い PyMuPDF では、見分けられないので、落ちずに全部の字を残す。"""
    monkeypatch.delattr(fitz, "TEXT_CID_FOR_UNKNOWN_UNICODE")
    page = extract((MINCHO, "Identity-V", 500, LOWER_Y, to_cids("DX推進") + [25512]))
    assert page.sections == [("本文", "DX推進推")]
