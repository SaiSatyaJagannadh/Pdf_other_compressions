"""Tool registry. Each tool is rendered by a module here with a render() function."""
from __future__ import annotations

from dataclasses import dataclass

CATEGORIES = ("Workflows", "Organize PDF", "Optimize PDF", "Convert PDF", "Edit PDF", "PDF Security")
FLOW, ORGANIZE, OPTIMIZE, CONVERT, EDIT, SECURITY = CATEGORIES

ORANGE, GREEN, BLUE, RUST, LEAF, GOLD, PLUM, NAVY, SLATE = (
    "#DE5833", "#4F8A2B", "#3F68B0", "#CF4A22", "#2B8048", "#94790A", "#98507F", "#2C6699", "#4A5068")


@dataclass(frozen=True)
class Tool:
    """A card on the home screen."""

    slug: str
    name: str
    description: str
    icon: str  # Material Symbols name, or a short UPPERCASE label such as "W"
    color: str
    category: str
    needs: tuple[str, ...] = ()
    module: str = ""  # defaults to the slug

    @property
    def path(self) -> str:
        """Importable module path."""
        return f"tools.{self.module or self.slug}"


TOOLS: tuple[Tool, ...] = (
    Tool("merge", "Merge PDF", "Combine several PDFs in the order you want.", "call_merge", ORANGE, ORGANIZE),
    Tool("split", "Split PDF", "Split by ranges, every few pages, or into single pages.",
         "call_split", ORANGE, ORGANIZE),
    Tool("compress", "Compress PDF", "Make PDFs smaller, or fit them under a size limit.",
         "compress", GREEN, OPTIMIZE, ("gs",)),
    Tool("pdf_to_word", "PDF to Word", "Turn a PDF into an editable .docx document.", "W", BLUE, CONVERT),
    Tool("pdf_to_powerpoint", "PDF to PowerPoint", "Turn pages into slides with editable text.",
         "P", RUST, CONVERT),
    Tool("pdf_to_excel", "PDF to Excel", "Pull the tables of a PDF into a spreadsheet.", "X", LEAF, CONVERT),
    Tool("word_to_pdf", "Word to PDF", "Convert DOC and DOCX documents to PDF.",
         "W", BLUE, CONVERT, ("soffice",), "office_to_pdf"),
    Tool("powerpoint_to_pdf", "PowerPoint to PDF", "Convert PPT and PPTX slideshows to PDF.",
         "P", RUST, CONVERT, ("soffice",), "office_to_pdf"),
    Tool("excel_to_pdf", "Excel to PDF", "Convert XLS and XLSX spreadsheets to PDF.",
         "X", LEAF, CONVERT, ("soffice",), "office_to_pdf"),
    Tool("edit", "Edit PDF", "Add text, images, highlights and boxes to any page.", "edit_document", PLUM, EDIT),
    Tool("pdf_to_image", "PDF to JPG", "Save every page as a JPG or PNG image.", "JPG", GOLD, CONVERT),
    Tool("image_to_pdf", "JPG to PDF", "Turn JPG and PNG images into one PDF.", "image", GOLD, CONVERT),
    Tool("sign", "Sign PDF", "Draw, type or upload your signature and place it.", "signature", NAVY, EDIT),
    Tool("watermark", "Watermark", "Stamp text or an image over every page.", "approval", PLUM, EDIT),
    Tool("rotate", "Rotate PDF", "Turn all pages, or only some, in one or many files.",
         "rotate_right", PLUM, ORGANIZE),
    Tool("html_to_pdf", "HTML to PDF", "Convert an HTML file or pasted HTML code to PDF.", "HTML", GOLD, CONVERT),
    Tool("unlock", "Unlock PDF", "Remove a password you know.", "lock_open", NAVY, SECURITY),
    Tool("protect", "Protect PDF", "Encrypt PDFs with a password.", "lock", NAVY, SECURITY),
    Tool("organize", "Organize PDF", "Reorder, rotate, delete or extract pages.", "grid_view", ORANGE, ORGANIZE),
    Tool("pdf_to_pdfa", "PDF to PDF/A", "Convert to the ISO format for long-term archiving.",
         "archive", NAVY, CONVERT, ("tesseract", "gs")),
    Tool("repair", "Repair PDF", "Recover a damaged PDF that will not open.", "build", GREEN, OPTIMIZE),
    Tool("page_numbers", "Page numbers", "Number the pages. Pick position, size and start.",
         "format_list_numbered", PLUM, EDIT),
    Tool("scan", "Scan to PDF", "Photograph pages with your camera and save one PDF.",
         "photo_camera", ORANGE, ORGANIZE),
    Tool("ocr", "OCR PDF", "Make a scanned PDF searchable and selectable.",
         "document_scanner", GREEN, OPTIMIZE, ("tesseract", "gs")),
    Tool("compare", "Compare PDF", "See what changed between two versions, side by side.",
         "compare", NAVY, SECURITY),
    Tool("redact", "Redact PDF", "Permanently remove sensitive text and areas.", "ink_eraser", NAVY, SECURITY),
    Tool("crop", "Crop PDF", "Trim margins or keep only a selected area.", "crop", PLUM, EDIT),
    Tool("forms", "Fill PDF forms", "Fill in the fields of a PDF form and lock them.", "list_alt", PLUM, EDIT),
    Tool("pdf_to_markdown", "PDF to Markdown", "Get headings, lists and tables as Markdown.",
         "MD", SLATE, CONVERT),
    Tool("extract", "Extract text or images", "Pull the text or the pictures out of a PDF.",
         "text_snippet", SLATE, CONVERT),
    Tool("metadata", "Edit metadata", "Change or remove title, author and keywords.", "sell", SLATE, EDIT),
    Tool("workflow", "Create a workflow", "Run several tools on your files in one go.",
         "account_tree", SLATE, FLOW),
)
BY_SLUG: dict[str, Tool] = {tool.slug: tool for tool in TOOLS}
