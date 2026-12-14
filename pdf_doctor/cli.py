"""
PDF Doctor CLI

日本語PDFのテキスト抽出可能性を診断するコマンドラインツール
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from rich.console import Console

from .diagnosis import PDFDoctor
from .report import print_diagnosis
from .extractor import TextExtractor
from .terminal_safety import markup_safe, strip_control_characters


def main():
    """メインエントリポイント"""
    parser = argparse.ArgumentParser(
        prog="pdf-doctor",
        description="日本語PDFのテキスト抽出可能性を診断します",
        epilog="例: pdf-doctor document.pdf",
    )
    
    parser.add_argument(
        "pdf_file",
        type=Path,
        help="診断するPDFファイル",
    )
    
    parser.add_argument(
        "-q", "--quiet",
        action="store_true",
        help="簡易出力モード（総合判定のみ）",
    )
    
    parser.add_argument(
        "--json",
        action="store_true",
        help="JSON形式で出力",
    )
    
    parser.add_argument(
        "-v", "--version",
        action="version",
        version="%(prog)s 0.1.0",
    )

    parser.add_argument(
        "-e", "--extract",
        action="store_true",
        help="テキストを抽出して出力（後処理適用）",
    )

    parser.add_argument(
        "--extractor",
        choices=["auto", "pymupdf", "pdfplumber", "pdfminer"],
        default="auto",
        help="抽出ライブラリを指定（デフォルト: auto）",
    )

    args = parser.parse_args()
    
    console = Console()
    
    # ファイル存在チェック
    if not args.pdf_file.exists():
        console.print(f"[red]エラー: ファイルが見つかりません: {markup_safe(args.pdf_file)}[/red]")
        sys.exit(1)
    
    if not args.pdf_file.suffix.lower() == ".pdf":
        console.print(f"[yellow]警告: PDFファイルではない可能性があります: {markup_safe(args.pdf_file)}[/yellow]")

    # 抽出モード
    if args.extract:
        try:
            extractor = TextExtractor(args.pdf_file)
            result = extractor.extract(extractor=args.extractor)

            # テキスト出力
            print(strip_control_characters(result.text))

            # 統計をstderrに出力
            if result.cid_converted > 0 or result.cid_remaining > 0:
                print(f"\n--- 抽出統計 ---", file=sys.stderr)
                print(f"CID変換成功: {result.cid_converted}", file=sys.stderr)
                print(f"CID残存: {result.cid_remaining}", file=sys.stderr)
                if result.unconverted_cids:
                    print(f"変換不可CID: {result.unconverted_cids}", file=sys.stderr)

            sys.exit(0 if result.cid_remaining == 0 else 1)

        except Exception as e:
            console.print(f"[red]抽出エラー: {markup_safe(e)}[/red]")
            sys.exit(1)

    try:
        # 診断実行
        doctor = PDFDoctor(args.pdf_file)
        diagnosis = doctor.diagnose()
        
        if args.json:
            # JSON出力
            import json
            from dataclasses import asdict
            
            def serialize(obj):
                if hasattr(obj, "value"):  # Enum
                    return obj.value
                if isinstance(obj, Path):
                    return str(obj)
                return obj
            
            data = asdict(diagnosis)
            console.print_json(json.dumps(data, default=serialize, ensure_ascii=False))
        
        elif args.quiet:
            # 簡易出力
            level = diagnosis.overall_level
            console.print(f"{level.icon} {level.label}: {markup_safe(args.pdf_file.name)}")
            
            if diagnosis.problems:
                for problem in diagnosis.problems[:3]:
                    console.print(f"  - {markup_safe(problem.description)}")
        
        else:
            # フル出力
            print_diagnosis(diagnosis, console)
        
        # 終了コード
        if diagnosis.overall_level.value == "error":
            sys.exit(2)
        elif diagnosis.overall_level.value == "warning":
            sys.exit(1)
        else:
            sys.exit(0)
    
    except Exception as e:
        console.print(f"[red]エラー: {markup_safe(e)}[/red]")
        sys.exit(1)


if __name__ == "__main__":
    main()
