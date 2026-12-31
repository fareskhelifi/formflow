"""Launch the developer calibration viewer for a registered PDF and YAML template."""

import argparse
from pathlib import Path

from formflow.calibration.session import CalibrationSession
from formflow.document import PdfRenderError


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pdf", type=Path, required=True, help="Blank reference PDF")
    parser.add_argument("--template", type=Path, required=True, help="Marker-only or existing template YAML")
    parser.add_argument("--dpi", type=int, default=150, help="Source rendering DPI (default 150)")
    parser.add_argument("--output", type=Path, help="Suggested destination for saved YAML")
    args = parser.parse_args()
    try:
        session = CalibrationSession.open(args.pdf, args.template, dpi=args.dpi)
    except (OSError, ValueError, PdfRenderError, RuntimeError) as error:
        parser.error(str(error))

    try:
        from tkinter import TclError, Tk
        from formflow.calibration.viewer import CalibrationViewer
    except ImportError as error:
        parser.error(f"Install Python with Tcl/Tk and Pillow ImageTk support: {error}")
    try:
        root = Tk()
    except TclError as error:
        parser.error(f"A graphical desktop with Tk is required: {error}")
    root.title(f"FormFlow calibration  ·  {args.pdf.name}  ·  {args.template.name}")
    CalibrationViewer(root, session, output=args.output)
    root.mainloop()


if __name__ == "__main__":
    main()
