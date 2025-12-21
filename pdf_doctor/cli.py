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
    
    args = parser.parse_args()
    
    console = Console()
    
    # ファイル存在チェック
    if not args.pdf_file.exists():
        console.print(f"[red]エラー: ファイルが見つかりません: {args.pdf_file}[/red]")
        sys.exit(1)
    
    if not args.pdf_file.suffix.lower() == ".pdf":
        console.print(f"[yellow]警告: PDFファイルではない可能性があります: {args.pdf_file}[/yellow]")
    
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
            console.print(f"{level.icon} {level.label}: {args.pdf_file.name}")
            
            if diagnosis.problems:
                for problem in diagnosis.problems[:3]:
                    console.print(f"  - {problem.description}")
        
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
        console.print(f"[red]エラー: {e}[/red]")
        sys.exit(1)


if __name__ == "__main__":
    main()
