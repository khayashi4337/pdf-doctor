"""
診断レポート出力モジュール

Rich ライブラリを使った美しいターミナル出力
"""

from __future__ import annotations

from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text
from rich import box

from .diagnosis import PDFDiagnosis, DiagnosisLevel, ProblemType, FontInfo, ExtractionTest


class ReportGenerator:
    """診断レポート生成クラス"""
    
    def __init__(self, console: Console | None = None):
        self.console = console or Console()
    
    def print_report(self, diagnosis: PDFDiagnosis):
        """診断レポートを出力"""
        self._print_header(diagnosis)
        self._print_overall(diagnosis)
        self._print_fonts(diagnosis)
        self._print_extraction_tests(diagnosis)
        self._print_problems(diagnosis)
        self._print_recommendation(diagnosis)
    
    def _print_header(self, diagnosis: PDFDiagnosis):
        """ヘッダー出力"""
        self.console.print()
        self.console.print(Panel(
            f"[bold blue]{diagnosis.filepath.name}[/bold blue]\n"
            f"ページ数: {diagnosis.page_count}",
            title="📋 PDF Doctor 診断レポート",
            border_style="blue",
        ))
    
    def _print_overall(self, diagnosis: PDFDiagnosis):
        """総合判定出力"""
        level = diagnosis.overall_level
        
        style_map = {
            DiagnosisLevel.OK: ("green", "bold green"),
            DiagnosisLevel.WARNING: ("yellow", "bold yellow"),
            DiagnosisLevel.ERROR: ("red", "bold red"),
        }
        
        border_style, text_style = style_map[level]
        
        self.console.print()
        self.console.print(Panel(
            f"[{text_style}]{level.icon} {level.label}[/{text_style}]",
            title="総合判定",
            border_style=border_style,
        ))
    
    def _print_fonts(self, diagnosis: PDFDiagnosis):
        """フォント情報テーブル出力"""
        if not diagnosis.fonts:
            return
        
        self.console.print()
        table = Table(
            title="🔤 フォント情報",
            box=box.ROUNDED,
            show_header=True,
            header_style="bold cyan",
        )
        
        table.add_column("フォント名", style="white")
        table.add_column("タイプ", style="dim")
        table.add_column("埋込", justify="center")
        table.add_column("ToUnicode", justify="center")
        table.add_column("エンコーディング", style="dim")
        
        for font in diagnosis.fonts:
            embedded_icon = "✅" if font.embedded else "❌"
            tounicode_icon = "✅" if font.has_tounicode else "❌"
            
            # 問題があるフォントをハイライト
            name_style = "white"
            if font.is_cid_font and not font.has_tounicode:
                name_style = "red"
            elif not font.embedded:
                name_style = "yellow"
            
            table.add_row(
                Text(font.name, style=name_style),
                font.font_type,
                embedded_icon,
                tounicode_icon,
                font.encoding or "-",
            )
        
        self.console.print(table)
    
    def _print_extraction_tests(self, diagnosis: PDFDiagnosis):
        """抽出テスト結果テーブル出力"""
        if not diagnosis.extraction_tests:
            return
        
        self.console.print()
        table = Table(
            title="🧪 テキスト抽出テスト (最大3ページ)",
            box=box.ROUNDED,
            show_header=True,
            header_style="bold cyan",
        )
        
        table.add_column("ライブラリ", style="white")
        table.add_column("結果", justify="center")
        table.add_column("文字数", justify="right")
        table.add_column("CID残存", justify="right")
        table.add_column("康熙部首", justify="right")
        table.add_column("U+FFFD", justify="right")
        
        for test in diagnosis.extraction_tests:
            if test.success:
                result_icon = "✅"
                result_style = "green"
            else:
                result_icon = "❌"
                result_style = "red"
            
            # 問題がある場合のスタイル
            cid_style = "red bold" if test.cid_count > 0 else "dim"
            kangxi_style = "yellow bold" if test.kangxi_count > 0 else "dim"
            fffd_style = "red" if test.replacement_char_count > 0 else "dim"
            
            table.add_row(
                test.extractor_name,
                Text(result_icon, style=result_style),
                str(test.text_length) if test.success else "-",
                Text(str(test.cid_count), style=cid_style) if test.success else Text("-"),
                Text(str(test.kangxi_count), style=kangxi_style) if test.success else Text("-"),
                Text(str(test.replacement_char_count), style=fffd_style) if test.success else Text("-"),
            )
        
        self.console.print(table)
        
        # CID/康熙部首の例を表示
        for test in diagnosis.extraction_tests:
            if test.cid_examples:
                self.console.print(f"  [dim]{test.extractor_name} CID例:[/dim] {', '.join(test.cid_examples)}")
            if test.kangxi_examples:
                chars = ', '.join(test.kangxi_examples)
                self.console.print(f"  [dim]{test.extractor_name} 康熙部首例:[/dim] {chars}")
    
    def _print_problems(self, diagnosis: PDFDiagnosis):
        """検出された問題リスト出力"""
        if not diagnosis.problems:
            self.console.print()
            self.console.print("[green]✅ 問題は検出されませんでした[/green]")
            return
        
        self.console.print()
        self.console.print("[bold]⚡ 検出された問題[/bold]")
        self.console.print()
        
        # 問題をレベルでソート（ERROR優先）
        sorted_problems = sorted(
            diagnosis.problems,
            key=lambda p: (p.level != DiagnosisLevel.ERROR, p.level != DiagnosisLevel.WARNING),
        )
        
        for i, problem in enumerate(sorted_problems, 1):
            style = {
                DiagnosisLevel.ERROR: "red",
                DiagnosisLevel.WARNING: "yellow",
                DiagnosisLevel.OK: "green",
            }[problem.level]
            
            self.console.print(f"  [{style}]{problem.level.icon}[/{style}] {problem.description}")
            
            if problem.font_name:
                self.console.print(f"     [dim]フォント: {problem.font_name}[/dim]")
            
            if problem.details:
                self.console.print(f"     [dim]{problem.details}[/dim]")
    
    def _print_recommendation(self, diagnosis: PDFDiagnosis):
        """推奨アクション出力"""
        self.console.print()
        
        level = diagnosis.overall_level
        border_style = {
            DiagnosisLevel.OK: "green",
            DiagnosisLevel.WARNING: "yellow",
            DiagnosisLevel.ERROR: "red",
        }[level]
        
        self.console.print(Panel(
            diagnosis.recommended_action,
            title="💡 推奨アクション",
            border_style=border_style,
        ))
        
        # 追加のヒント
        if level == DiagnosisLevel.ERROR:
            self._print_error_hints(diagnosis)
        elif level == DiagnosisLevel.WARNING:
            self._print_warning_hints(diagnosis)
    
    def _print_error_hints(self, diagnosis: PDFDiagnosis):
        """エラー時の追加ヒント"""
        problem_types = {p.problem_type for p in diagnosis.problems}
        
        self.console.print()
        self.console.print("[bold]📚 参考情報[/bold]")
        
        if ProblemType.CID_REMAINING in problem_types or ProblemType.NO_TOUNICODE in problem_types:
            self.console.print("""
  [cyan]CID→Unicode変換:[/cyan]
    1. Adobe cmap-resources を使用:
       https://github.com/adobe-type-tools/cmap-resources
    
    2. 後処理コード例:
       [dim]import re
       def replace_cid(text, cid2unicode):
           return re.sub(r'\\(cid:(\\d+)\\)', 
               lambda m: cid2unicode.get(int(m.group(1)), m.group(0)), text)[/dim]
    
    3. VLM (Vision Language Model) によるOCR:
       - Claude Vision API
       - GPT-4V
       - Google Gemini
""")
        
        if ProblemType.FONT_NOT_EMBEDDED in problem_types:
            self.console.print("""
  [cyan]フォント未埋め込み対策:[/cyan]
    - PDFを作成し直す（フォント埋め込みオプションを有効化）
    - システムに必要なフォントをインストール
""")
    
    def _print_warning_hints(self, diagnosis: PDFDiagnosis):
        """警告時の追加ヒント"""
        problem_types = {p.problem_type for p in diagnosis.problems}
        
        if ProblemType.WRONG_TOUNICODE in problem_types:
            self.console.print()
            self.console.print("[bold]📚 康熙部首問題の解決方法[/bold]")
            self.console.print("""
  [cyan]方法1: 抽出後にNFKC正規化[/cyan]
    [dim]import unicodedata
    normalized = unicodedata.normalize('NFKC', text)[/dim]
  
  [cyan]方法2: pdf-fix-tuc でPDF修正[/cyan]
    https://github.com/trueroad/pdf-fix-tuc
""")


def print_diagnosis(diagnosis: PDFDiagnosis, console: Console | None = None):
    """診断レポートを出力（ショートカット関数）"""
    generator = ReportGenerator(console)
    generator.print_report(diagnosis)
