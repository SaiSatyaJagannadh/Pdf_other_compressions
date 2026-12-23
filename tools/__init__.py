"""Tool registry. Each tool is a module here with a render() function."""
from __future__ import annotations

from dataclasses import dataclass

# category -> (accent colour, card background)
CATEGORIES: dict[str, tuple[str, str]] = {
    "Optimize": ("#1E7F4F", "#E4F4EB"),
    "Organize": ("#C9361F", "#FDEAE6"),
    "Convert": ("#1F5FBF", "#E5EEFB"),
    "Edit": ("#7A3FB0", "#F1E8FA"),
    "Security": ("#3C4A66", "#E7EAF1"),
}


@dataclass(frozen=True)
class Tool:
    """A card on the home screen. `slug` is also the module name."""

    slug: str
    name: str
    description: str
    icon: str  # Material Symbols name
    category: str
    needs: tuple[str, ...] = ()


TOOLS: tuple[Tool, ...] = (
    Tool("compress", "Compress PDF", "Make a PDF smaller, or fit it under a size limit.",
         "compress", "Optimize", ("gs",)),
    Tool("ocr", "OCR PDF", "Make a scanned PDF searchable and selectable.",
         "document_scanner", "Optimize", ("tesseract", "gs")),
    Tool("repair", "Repair PDF", "Recover a damaged PDF that will not open.", "build", "Optimize"),
    Tool("merge", "Merge PDF", "Combine several PDFs in the order you want.", "call_merge", "Organize"),
    Tool("split", "Split PDF", "Split by ranges, every few pages, or into single pages.",
         "call_split", "Organize"),
    Tool("organize", "Organize pages", "Reorder, rotate, delete or extract pages.",
         "grid_view", "Organize"),
    Tool("rotate", "Rotate PDF", "Turn all pages, or only some of them.", "rotate_right", "Organize"),
    Tool("pdf_to_image", "PDF to JPG / PNG", "Save every page as an image.", "image", "Convert"),
    Tool("image_to_pdf", "JPG / PNG to PDF", "Turn photos and scans into one PDF.",
         "picture_as_pdf", "Convert"),
    Tool("pdf_to_word", "PDF to Word", "Convert a PDF into an editable .docx file.",
         "description", "Convert"),
    Tool("office_to_pdf", "Office to PDF", "Convert Word, PowerPoint or Excel files to PDF.",
         "article", "Convert", ("soffice",)),
    Tool("extract", "Extract text / images", "Pull the text or the pictures out of a PDF.",
         "text_snippet", "Convert"),
    Tool("page_numbers", "Page numbers", "Add page numbers where you want them.",
         "format_list_numbered", "Edit"),
    Tool("watermark", "Watermark", "Stamp text or an image over every page.",
         "branding_watermark", "Edit"),
    Tool("metadata", "Edit metadata", "Change or remove title, author, subject and keywords.",
         "sell", "Edit"),
    Tool("protect", "Protect PDF", "Encrypt a PDF with a password.", "lock", "Security"),
    Tool("unlock", "Unlock PDF", "Remove a password you know.", "lock_open", "Security"),
)
BY_SLUG: dict[str, Tool] = {tool.slug: tool for tool in TOOLS}
