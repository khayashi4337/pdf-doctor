"""
PDF Doctor - 日本語PDFテキスト抽出診断ツール

Japanese PDF text extraction diagnosis tool
"""

from .diagnosis import (
    PDFDoctor,
    PDFDiagnosis,
    DiagnosisLevel,
    ProblemType,
    FontInfo,
    Problem,
    ExtractionTest,
)
from .report import print_diagnosis, ReportGenerator
from .cid_converter import CIDConverter, convert_cid_text, get_converter
from .extractor import TextExtractor, ExtractionResult, extract_text
from .vertical_extractor import (
    VerticalTextExtractor,
    TextBlock,
    ExtractedPage,
    extract_vertical_text,
)

__version__ = "0.1.0"
__all__ = [
    # Diagnosis
    "PDFDoctor",
    "PDFDiagnosis",
    "DiagnosisLevel",
    "ProblemType",
    "FontInfo",
    "Problem",
    "ExtractionTest",
    # Report
    "print_diagnosis",
    "ReportGenerator",
    # CID Converter
    "CIDConverter",
    "convert_cid_text",
    "get_converter",
    # Text Extractor
    "TextExtractor",
    "ExtractionResult",
    "extract_text",
    # Vertical Text Extractor
    "VerticalTextExtractor",
    "TextBlock",
    "ExtractedPage",
    "extract_vertical_text",
]
