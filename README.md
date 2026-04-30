# One-Click-Print-WRTS

Windows one-click printing utility for File Explorer workflows.
This version prints only WRT-related PDFs, in pink tray settings.

This project prints all supported files from one folder (non-recursive), either:
- by passing a folder path,
- by choosing a folder from a picker dialog,
- or by setting a default folder in the script.

## Included files

- `one_click_print_wrts.py` - main script.
- `Run One-Click Print.bat` - launcher you can double-click, run from cmd, or drag/drop a folder onto.
- `Install Context Menu (Show More Options).bat` - adds a File Explorer empty-space right-click entry.
- `Uninstall Context Menu (Show More Options).bat` - removes that entry.
- `requirements.txt` - Python dependencies.

## Setup

1. Install Python 3.11+ (Windows).
2. In this project folder:
   - `python -m pip install -r requirements.txt`
3. Open `one_click_print_wrts.py` and set:
   - `PRINT_FOLDER` to your usual folder.
   - `PRINTER_NAME` to your exact Windows printer queue name, or keep `None` for default printer.

## Usage

### Option A: Double-click the batch file

- `Run One-Click Print.bat`

### Option B: Drag and drop a folder onto the batch file

- Explorer will pass that folder path automatically.

### Option C: Run from terminal

- `python one_click_print_wrts.py "D:\Jobs\Today"`
- `python one_click_print_wrts.py --pick`

### Optional environment variable

- PowerShell (current session):
  - `$env:ONE_CLICK_PRINT_FOLDER = "D:\Jobs\Today"`
  - `python .\one_click_print_wrts.py`

### Option D: Add to Explorer "Show more options" (automatic installer)

1. Run:
   - `Run One-Click Print.bat --install-context`
2. In File Explorer, open any folder.
3. Right-click on empty space in the folder.
4. Click `Show more options`.
5. Click `ONE-CLICK-PRINT-WRTS`.

To remove it later, run:
- `Run One-Click Print.bat --uninstall-context`

No manual registry editing is required anymore.

## Notes

- Only WRT-related PDFs are printed (`writeup`, `wrt`, `cam`, `multi`, `2nd op`, `wickman`, `dav`, `davenport`).
- Non-matching files are ignored.
- This script is intended for Windows only.