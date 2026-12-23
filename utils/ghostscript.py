"""Ghostscript wrapper for PDF compression."""
from __future__ import annotations

from utils.errors import BAD_PDF, UserError
from utils.system import find, run
from utils.temp import temp_dir

TIMEOUT = 600


def _quality_params(quality: int) -> str:
    """PostScript that applies a JPEG quality (1-100) to colour and gray images."""
    # Ghostscript takes a QFactor; this is libjpeg's quality -> scale formula.
    factor = 50 / quality if quality < 50 else max(2 - quality / 50, 0.02)
    jpeg = f"<< /QFactor {factor:.3f} /Blend 1 /HSamples [2 1 1 2] /VSamples [2 1 1 2] >>"
    return (
        "<< /AutoFilterColorImages false /AutoFilterGrayImages false "
        "/ColorImageFilter /DCTEncode /GrayImageFilter /DCTEncode "
        f"/ColorImageDict {jpeg} /GrayImageDict {jpeg} >> setdistillerparams"
    )


def compress(
    data: bytes, setting: str, dpi: int, quality: int | None = None, gray: bool = False
) -> bytes:
    """Rewrite a PDF with pdfwrite. `setting` is screen, ebook or printer."""
    with temp_dir() as tmp:
        src, dst = tmp / "in.pdf", tmp / "out.pdf"
        src.write_bytes(data)
        cmd = [
            find("gs") or "gs", "-sDEVICE=pdfwrite", "-dSAFER", "-dBATCH", "-dNOPAUSE", "-dQUIET",
            f"-dPDFSETTINGS=/{setting}", "-dCompatibilityLevel=1.5",
            "-dDetectDuplicateImages=true", "-dPassThroughJPEGImages=false",
            "-dDownsampleColorImages=true", "-dDownsampleGrayImages=true",
            "-dColorImageDownsampleType=/Bicubic", "-dGrayImageDownsampleType=/Bicubic",
            "-dColorImageDownsampleThreshold=1.1", "-dGrayImageDownsampleThreshold=1.1",
            f"-dColorImageResolution={dpi}", f"-dGrayImageResolution={dpi}",
            f"-dMonoImageResolution={max(dpi * 2, 150)}",
            f"-sOutputFile={dst}",
        ]
        if gray:
            cmd += ["-sColorConversionStrategy=Gray", "-dProcessColorModel=/DeviceGray"]
        if quality is not None:
            cmd += ["-c", _quality_params(quality), "-f"]
        code, _ = run([*cmd, str(src)], tmp, TIMEOUT)
        if code != 0 or not dst.exists() or dst.stat().st_size == 0:
            raise UserError(BAD_PDF)
        return dst.read_bytes()
