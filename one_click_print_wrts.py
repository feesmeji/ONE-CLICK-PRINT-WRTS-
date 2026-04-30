"""
One-click print: print ONLY WRT-related PDFs in pink.

Windows workflow
----------------
- PDFs: SumatraPDF (-print-settings) is used when available.
- Only WRT-related filenames are printed.
- Everything else is ignored.

WRT filename keywords (stem = name without .pdf)
------------------------------------------------
Printed in pink when stem matches any of:
  - contains \"writeup\"
  - token \"wrt\"
  - token \"cam\"
  - token \"multi\"
  - contains/has tokens for \"2nd op\"
  - token \"wickman\"
  - token \"dav\"
  - token \"davenport\"

Choosing a folder
-----------------
- Pass a path on the command line: ``python one_click_print_wrts.py "D:\\Jobs\\Today"``
- Or set env ``ONE_CLICK_PRINT_FOLDER`` to a directory path for that session.
- Or use ``--pick`` to open a folder dialog (no path typed).
- If none of the above, ``PRINT_FOLDER`` in this file is used (your usual default).

The batch file forwards arguments, so you can drop a folder onto it or run
``Run One-Click Print.bat "C:\\path\\to\\folder"``.
"""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
import time
from pathlib import Path

# --- User configuration -------------------------------------------------------

# Default folder when you do not pass a path, env, or --pick (not subfolders).
PRINT_FOLDER = Path(r"C:\path\to\your\print-queue-folder")

# None = Windows default printer; otherwise exact name from Settings → Printers.
PRINTER_NAME: str | None = "TOSHIBA e-STUDIO3518a NEW"

# SumatraPDF: https://www.sumatrapdfreader.org/download-free-pdf-viewer
# Common installs:
SUMATRA_CANDIDATES = [
    Path(os.environ.get("ProgramFiles", r"C:\Program Files"))
    / "SumatraPDF"
    / "SumatraPDF.exe",
    Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"))
    / "SumatraPDF"
    / "SumatraPDF.exe",
    Path.home() / "AppData" / "Local" / "SumatraPDF" / "SumatraPDF.exe",
]

# Sumatra -print-settings for pink tray output.
PDF_SETTINGS_TRAY2_PINK = "fit,portrait,simplex,bin=3"
PINK_COPY_COUNT = 1
# If True, pink PDFs ignore ``bin=`` and use the printer queue default paper source.
PINK_USE_PRINTER_DEFAULT_SOURCE = False

# Optional fallback queue routing for pink jobs only.
USE_PDF_QUEUE_ROUTING = False
PDF_QUEUE_PINK: str | None = None

# If True, only .pdf files in the folder are considered (typical for keyword routing).
PRINT_ONLY_PDF = True

# PDF print engine:
# - "sumatra": uses SumatraPDF with ``-print-settings`` (fast, explicit bin control).
# - "shell": uses your default PDF app (e.g., Adobe) for better rendering quality.
PDF_PRINT_ENGINE = "sumatra"

# Used for image printing when PRINT_ONLY_PDF is False (kept for compatibility).
PRINT_SETTINGS = PDF_SETTINGS_TRAY2_PINK

# Also print these extensions with the image path (GDI + DEVMODE).
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".gif", ".webp"}

# When PRINT_ONLY_PDF is False, these extra types are included (ShellExecute).
EXTRA_EXTENSIONS = {".pdf", ".txt", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx"}

# Seconds to wait after ShellExecute print (association may spawn a slow app).
SHELLEXECUTE_PRINT_DELAY_SEC = 3.0

# ------------------------------------------------------------------------------


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:  #UI elements 
    """Parse CLI arguments for folder selection and help."""
    parser = argparse.ArgumentParser(  # This helps the user understand the script and its options when doing -h
        description="Print PDFs from one folder with tray routing (see script keywords and PDF_SETTINGS_*).",
    )
    parser.add_argument(
        "folder",
        nargs="?", #optional arguments, if user provides path, folder becomes path, else the script will do nothing but wont crash
        default=None, 
        metavar="FOLDER",
        help="Folder to print (optional). Overrides ONE_CLICK_PRINT_FOLDER and PRINT_FOLDER.",
    )
    parser.add_argument(
        "--pick",
        action="store_true",
        help="Open a folder picker dialog instead of using a path (ignored if FOLDER is given).",
    )
    parser.add_argument(
        "--run",
        action="store_true",
        help=argparse.SUPPRESS,
    )
    return parser.parse_args(argv)
#
# This function is used to pick a folder from a folder dialog
def pick_folder_dialog() -> Path | None:
    """Show a native folder dialog; return the chosen directory or None if cancelled."""
    import tkinter as tk
    from tkinter import filedialog

    root = tk.Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    chosen = filedialog.askdirectory(title="Choose folder to print")
    root.destroy()
    if not chosen:
        return None
    return Path(chosen).resolve()

# This function is used to resolve the print folder from the command line, environment variable, or folder dialog
def resolve_print_folder(cli_folder: str | None, use_pick: bool) -> Path:
    """Decide which directory to print: CLI, then env, then --pick, then ``PRINT_FOLDER``.

    Raises:
        FileNotFoundError: If the resolved path is not an existing directory.
    """
    if cli_folder:
        raw = cli_folder.strip().strip('"')
        folder = Path(raw).expanduser().resolve()
    elif os.environ.get("ONE_CLICK_PRINT_FOLDER"):
        raw = os.environ["ONE_CLICK_PRINT_FOLDER"].strip().strip('"')
        folder = Path(raw).expanduser().resolve()
    elif use_pick:
        picked = pick_folder_dialog()
        if picked is None:
            raise FileNotFoundError("No folder selected in the dialog.")
        folder = picked
    else:
        folder = Path(PRINT_FOLDER).expanduser().resolve()

    if not folder.is_dir():
        raise FileNotFoundError(f"Not a directory: {folder}")
    return folder


def resolve_printer_name() -> str:
    """Return the target printer name: ``PRINTER_NAME`` if set, else Windows default.

    Uses ``win32print.GetDefaultPrinter()`` when ``PRINTER_NAME`` is ``None`` so jobs
    go to whatever printer is currently default in Settings.
    """
    if PRINTER_NAME:
        return PRINTER_NAME
    import win32print

    return win32print.GetDefaultPrinter()


def find_sumatra() -> Path | None:
    """Locate ``SumatraPDF.exe`` by checking each path in ``SUMATRA_CANDIDATES``.

    Sumatra is used to print PDFs with ``-print-settings`` (tray/bin and color).
    Returns the first path that exists as a file, or ``None`` if not installed.
    """
    for p in SUMATRA_CANDIDATES:
        if p.is_file():
            return p
    return None


def _sumatra_settings_without_bin(settings: str) -> str:
    """Return print settings with any ``bin=...`` token removed."""
    tokens = [t.strip() for t in settings.split(",") if t.strip()]
    filtered = [t for t in tokens if not t.lower().startswith("bin=")]
    return ",".join(filtered)


def _queue_routing_ready() -> bool:
    """Return True only when queue routing is enabled and pink queue name is set."""
    if not USE_PDF_QUEUE_ROUTING:
        return False
    return bool(PDF_QUEUE_PINK)


def _stem_tokens(stem: str) -> list[str]:
    """Split a filename stem (no extension) into lowercase alphanumeric tokens.

    Underscores, hyphens, and spaces become separators so ``line_ins_4401`` yields
    ``ins`` as its own token for keyword rules (avoids matching inside long words).
    """
    return [t for t in re.split(r"[^a-zA-Z0-9]+", stem.lower()) if t]  #seperates filename into tokens like line ins 4401 seperately


def is_wrt_related(stem: str) -> bool:
    """Return True when filename stem looks like a WRT/writeup job."""
    s = stem.lower()
    toks = set(_stem_tokens(stem))
    return (
        "writeup" in s
        or "wrt" in toks
        or "cam" in toks
        or "multi" in toks
        or "wickman" in toks
        or "dav" in toks
        or "davenport" in toks
        or "2nd op" in s
        or ("2nd" in toks and "op" in toks)
    )


def pink_rule_settings(base_printer: str) -> tuple[str, str, str, int]:
    """Return print settings/printer metadata for pink WRT prints."""
    pink_settings = (
        _sumatra_settings_without_bin(PDF_SETTINGS_TRAY2_PINK)
        if PINK_USE_PRINTER_DEFAULT_SOURCE
        else PDF_SETTINGS_TRAY2_PINK
    )
    if _queue_routing_ready():
        return (
            pink_settings,
            "pink queue (wrt-related)",
            str(PDF_QUEUE_PINK),
            PINK_COPY_COUNT,
        )
    return (pink_settings, "pink tray (wrt-related)", base_printer, PINK_COPY_COUNT)


def print_pdf_sumatra(
    pdf_path: Path, printer: str, sumatra: Path, print_settings: str
) -> None:
    """Print one PDF with SumatraPDF using the given tray/color ``print_settings``.

    Runs Sumatra in silent mode: ``-print-to`` the named printer and
    ``-print-settings`` (e.g. ``color,bin=2``). Raises ``RuntimeError`` if the
    process exits non-zero.

    Args:
        pdf_path: Path to the PDF file.
        printer: Windows printer name exactly as shown in the Printers list.
        sumatra: Path to ``SumatraPDF.exe``.
        print_settings: Sumatra comma-separated settings string for this job.
    """
    args = [
        str(sumatra),
        "-silent",
        "-print-to",
        printer,
        "-print-settings",
        print_settings,
        str(pdf_path.resolve()),
    ]
    r = subprocess.run(args, capture_output=True, text=True, timeout=120)
    if r.returncode != 0:
        err = (r.stderr or r.stdout or "").strip()
        raise RuntimeError(
            f"SumatraPDF failed ({r.returncode}) for {pdf_path.name}: {err or 'no output'}"
        )


def print_image_devmode(image_path: Path, printer_name: str) -> None:
    """Print a raster image via a printer device context and the driver's DEVMODE.

    Opens the printer, copies its ``DEVMODE``, sets color vs monochrome and paper
    source (``bin=``) parsed from ``PRINT_SETTINGS``, then draws the image scaled
    to fit the printable area and centered on the page. Used when
    ``PRINT_ONLY_PDF`` is False for png/jpg/… files.

    Args:
        image_path: Path to an image file Pillow can open.
        printer_name: Windows printer name.
    """
    import win32con
    import win32gui
    import win32print
    import win32ui
    from PIL import Image, ImageWin

    # Parse PRINT_SETTINGS for color + bin= (Sumatra-style hints).
    settings = {p.strip().lower() for p in PRINT_SETTINGS.split(",") if p.strip()}
    use_color = "monochrome" not in settings and "gray" not in settings
    tray_bin: int | None = None
    for token in settings:
        if token.startswith("bin="):
            try:
                tray_bin = int(token.split("=", 1)[1])
            except ValueError:
                pass

    hprinter = win32print.OpenPrinter(printer_name)
    try:
        info = win32print.GetPrinter(hprinter, 2)
        devmode = info["pDevMode"]
        if devmode is None:
            raise RuntimeError(
                "Printer returned no DEVMODE; try another driver or use PDF + Sumatra."
            )
        devmode.Fields = devmode.Fields | win32con.DM_COLOR
        devmode.Color = (
            win32con.DMCOLOR_COLOR if use_color else win32con.DMCOLOR_MONOCHROME
        )
        if tray_bin is not None:
            devmode.Fields = devmode.Fields | win32con.DM_DEFAULTSOURCE
            devmode.DefaultSource = tray_bin

        hdc = win32gui.CreateDC(None, printer_name, devmode)
        try:
            dc = win32ui.CreateDCFromHandle(hdc)
            try:
                printable_area = dc.GetDeviceCaps(win32con.HORZRES), dc.GetDeviceCaps(
                    win32con.VERTRES
                )
                printer_size = dc.GetDeviceCaps(win32con.PHYSICALWIDTH), dc.GetDeviceCaps(
                    win32con.PHYSICALHEIGHT
                )
                offset_x = dc.GetDeviceCaps(win32con.PHYSICALOFFSETX)
                offset_y = dc.GetDeviceCaps(win32con.PHYSICALOFFSETY)

                img = Image.open(image_path)
                if img.mode not in ("RGB", "L"):
                    img = img.convert("RGB")

                ratios = [
                    printable_area[0] / img.size[0],
                    printable_area[1] / img.size[1],
                ]
                scale = min(ratios)
                new_w = int(img.size[0] * scale)
                new_h = int(img.size[1] * scale)
                img = img.resize((new_w, new_h), Image.Resampling.LANCZOS)

                x = offset_x + (printer_size[0] - new_w) // 2
                y = offset_y + (printer_size[1] - new_h) // 2

                dc.StartDoc(image_path.name)
                try:
                    dc.StartPage()
                    dib = ImageWin.Dib(img)
                    dib.draw(dc.GetHandleOutput(), (x, y, x + new_w, y + new_h))
                    dc.EndPage()
                finally:
                    dc.EndDoc()
            finally:
                dc.DeleteDC()
        finally:
            win32gui.DeleteDC(hdc)
    finally:
        win32print.ClosePrinter(hprinter)


def print_via_shell_execute(path: Path) -> None:
    """Ask Windows to print a file using its default associated application.

    Uses ``ShellExecute`` with the ``print`` verb (window hidden). Tray and color
    follow the app/driver defaults, not the script's PDF keyword rules—used as
    fallback when Sumatra is missing or for non-PDF types like Word.
    """
    import win32api
    import win32con

    win32api.ShellExecute(
        0,
        "print",
        str(path.resolve()),
        None,
        ".",
        win32con.SW_HIDE,
    )


def print_via_shell_execute_on_printer(path: Path, printer_name: str) -> None:
    """Print via default app on a specific queue by temporarily changing default printer."""
    import win32print

    original = win32print.GetDefaultPrinter()
    try:
        if original != printer_name:
            win32print.SetDefaultPrinter(printer_name)
        print_via_shell_execute(path)
    finally:
        if original != printer_name:
            try:
                win32print.SetDefaultPrinter(original)
            except Exception:
                # Best effort restore; avoid masking the original print error.
                pass


def collect_files(folder: Path) -> list[Path]:
    """List files in ``folder`` (not subfolders) whose extension should be printed.

    If ``PRINT_ONLY_PDF`` is True, only ``.pdf`` files are returned. Otherwise
    includes ``IMAGE_EXTENSIONS`` and ``EXTRA_EXTENSIONS``, sorted by name.

    Args:
        folder: Directory to scan (typically ``PRINT_FOLDER``).

    Returns:
        Sorted list of file paths to process.
    """
    if PRINT_ONLY_PDF:
        exts = {".pdf"}
    else:
        exts = set(IMAGE_EXTENSIONS)
        exts.update(EXTRA_EXTENSIONS)
    files: list[Path] = []
    for p in sorted(folder.iterdir(), key=lambda x: x.name.lower()):
        if not p.is_file():
            continue
        if p.suffix.lower() in exts:
            files.append(p)
    return files

def create_scaled_pdf(input_path: Path, scale: float) -> Path:
    import fitz  # PyMuPDF
    import tempfile

    doc = fitz.open(input_path)
    new_doc = fitz.open()

    for page in doc:
        rect = page.rect

        # scale dimensions manually
        new_width = rect.width * scale
        new_height = rect.height * scale

        new_page = new_doc.new_page(width=rect.width, height=rect.height)

        # center the scaled content
        x_offset = (rect.width - new_width) / 2
        y_offset = (rect.height - new_height) / 2

        new_rect = fitz.Rect(
            x_offset,
            y_offset,
            x_offset + new_width,
            y_offset + new_height,
        )

        new_page.show_pdf_page(
            new_rect,   # where to place it
            doc,
            page.number
        )

    out_path = Path(tempfile.gettempdir()) / (input_path.stem + "_scaled_temp.pdf")

    new_doc.save(out_path)
    new_doc.close()
    doc.close()

    return out_path

def main() -> int:
    """Script entry: validate environment, gather files, print each with the right path.

    Parses arguments to get the print folder (see ``resolve_print_folder``), then
    resolves the printer, finds Sumatra (warns if missing), collects candidates,
    and for each PDF prints only WRT-related jobs in pink. Prints status lines and
    returns 0 on success, 1 on fatal setup errors or any per-file failure.
    """
    if sys.platform != "win32":
        print("This script is intended for Windows.", file=sys.stderr)
        return 1

    args = parse_args()
    try:
        print_folder = resolve_print_folder(args.folder, args.pick)
    except FileNotFoundError as e:
        print(str(e), file=sys.stderr)
        print(
            "Usage: python one_click_print_wrts.py [FOLDER]   or   set ONE_CLICK_PRINT_FOLDER   or   --pick",
            file=sys.stderr,
        )
        return 1

    try:
        printer = resolve_printer_name()
    except Exception as e:
        print(f"Could not resolve printer: {e}", file=sys.stderr)
        return 1

    files = collect_files(print_folder)
    if not files:
        print(f"No matching files in {print_folder}")
        return 0

    sumatra = find_sumatra()
    if PDF_PRINT_ENGINE == "sumatra" and not sumatra:
        print(
            "Warning: SumatraPDF not found. PDFs will use ShellExecute (tray/color may not apply).\n"
            "Install SumatraPDF or add its path to SUMATRA_CANDIDATES.",
            file=sys.stderr,
        )

    print(f"Printer: {printer}")
    print(f"Folder:  {print_folder.resolve()}")
    print(f"Files:   {len(files)}")
    print(f"PDF engine: {PDF_PRINT_ENGINE!r}")
    print(f"Pink settings: {PDF_SETTINGS_TRAY2_PINK!r}")
    if _queue_routing_ready():
        print(f"PDF queue routing: pink={PDF_QUEUE_PINK!r}")
    elif USE_PDF_QUEUE_ROUTING:
        print(
            "PDF queue routing requested, but pink queue name is empty; "
            "falling back to bin= tray routing on PRINTER_NAME.",
            file=sys.stderr,
        )
    print()

    errors: list[str] = []
    for path in files:
        ext = path.suffix.lower()
        try:
            if ext == ".pdf":
                if not is_wrt_related(path.stem):
                    print(f"  SKIP         {path.name} (not wrt-related)")
                    continue
                settings, label, target_printer, copies = pink_rule_settings(printer)
                if PDF_PRINT_ENGINE == "sumatra" and sumatra:
                    for _ in range(copies):
                        print_pdf_sumatra(path, target_printer, sumatra, settings)
                    print(
                        f"  OK (Sumatra) {path.name} → {label} x{copies} on {target_printer} [{settings}]"
                    )
                else:
                    for _ in range(copies):
                        print_via_shell_execute_on_printer(path, target_printer)
                    print(
                        f"  OK (shell)   {path.name} → {label} x{copies} on {target_printer}",
                    )
                    time.sleep(SHELLEXECUTE_PRINT_DELAY_SEC)
            else:
                print(f"  SKIP         {path.name} (unsupported type)")
        except Exception as e:
            msg = f"{path.name}: {e}"
            errors.append(msg)
            print(f"  FAIL         {msg}", file=sys.stderr)

    if errors:
        print(f"\nFinished with {len(errors)} error(s).", file=sys.stderr)
        return 1
    print("\nDone.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())