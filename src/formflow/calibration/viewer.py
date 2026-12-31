"""Optional Tkinter interface for a headless calibration session."""

import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk

from PIL import Image, ImageTk

from formflow.calibration.dialogs import QuestionDialog
from formflow.calibration.session import CalibrationSession
from formflow.calibration.viewport import Point, ViewportTransform, fit_zoom
from formflow.config import QuestionType
from formflow.regions.preview import RegionKey


class CalibrationViewer:
    """Present one reference page at a time. All template changes go through the session."""

    def __init__(self, root: tk.Tk, session: CalibrationSession, *, output: Path | None = None) -> None:
        self.root = root
        self.session = session
        self.output = output or session.editable_path
        self.page = 0
        self.selected: RegionKey | None = None
        self._keys: dict[str, RegionKey] = {}
        self._drag: Point | None = None
        self._zoom = 1.0
        self._offset = (0, 0)
        self._display_size = session.size
        self._photo = None
        self._crop_photo = None
        self._overlay = tk.BooleanVar(root, True)
        root.geometry("1160x800")
        root.minsize(910, 650)
        root.protocol("WM_DELETE_WINDOW", self._close)
        self._layout()
        self._refresh_list()
        self._status()

    def _layout(self) -> None:
        bar = ttk.Frame(self.root, padding=8)
        bar.pack(fill="x")
        self.prev = ttk.Button(bar, text="Previous", command=lambda: self._navigate(self.page - 1))
        self.prev.pack(side="left")
        self.page_label = ttk.Label(bar, width=15, anchor="center")
        self.page_label.pack(side="left")
        self.next = ttk.Button(bar, text="Next", command=lambda: self._navigate(self.page + 1))
        self.next.pack(side="left")
        ttk.Button(bar, text="Fit", command=self._fit).pack(side="left", padx=(16, 2))
        ttk.Button(bar, text="−", width=4, command=lambda: self._resize(self._zoom / 1.25)).pack(side="left")
        self.zoom_label = ttk.Label(bar, width=7, anchor="center")
        self.zoom_label.pack(side="left")
        ttk.Button(bar, text="+", width=4, command=lambda: self._resize(self._zoom * 1.25)).pack(side="left")
        ttk.Checkbutton(bar, text="Show regions", variable=self._overlay, command=self._render).pack(
            side="left", padx=12,
        )
        self.review = ttk.Button(bar, text="Mark page reviewed", command=self._review)
        self.review.pack(side="right")

        footer = ttk.Frame(self.root, padding=8)
        footer.pack(side="bottom", fill="x")
        self.state = ttk.Label(footer)
        self.state.pack(side="left")
        for label, command in (
            ("Confirm & save", lambda: self._save(confirm=True)),
            ("Save as…", lambda: self._save(choose=True)),
            ("Save", self._save),
            ("Validate", self._validate),
        ):
            ttk.Button(footer, text=label, command=command).pack(side="right", padx=3)

        panel = ttk.Frame(self.root, padding=(12, 4))
        panel.pack(side="right", fill="y")
        ttk.Label(panel, text="Questions and options", font=("TkDefaultFont", 11, "bold")).pack(anchor="w")
        ttk.Label(panel, text="Select a row, then drag to draw or redraw.").pack(anchor="w", pady=5)
        listing = ttk.Frame(panel)
        listing.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(listing, columns=("type",), selectmode="browse", height=7)
        self.tree.heading("#0", text="ID")
        self.tree.heading("type", text="Type / status")
        self.tree.column("#0", width=145)
        self.tree.column("type", width=120)
        self.tree.tag_configure("missing", foreground="#B72539")
        scroll = ttk.Scrollbar(listing, command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.tree.pack(fill="both", expand=True)
        self.tree.bind("<<TreeviewSelect>>", self._select)
        self.tree.bind("<Double-1>", lambda event: self._edit())
        actions = ttk.Frame(panel)
        actions.pack(fill="x", pady=6)
        for index, (label, command) in enumerate((
            ("Add question", self._question_dialog), ("Add option", self._add_option),
            ("Edit ID / details", self._edit), ("Clear box", self._clear),
            ("Remove", self._remove), ("Inspect crop", self._inspect),
        )):
            actions.columnconfigure(index % 2, weight=1)
            ttk.Button(actions, text=label, command=command).grid(
                row=index // 2, column=index % 2, sticky="ew", padx=2, pady=2,
            )
        self.crop_label = ttk.Label(panel, text="Clean crop")
        self.crop_label.pack(anchor="w")
        self.crop_canvas = tk.Canvas(panel, width=280, height=126, background="#E7EBF0", highlightthickness=0)
        self.crop_canvas.pack(fill="x", pady=5)

        viewport = ttk.Frame(self.root)
        viewport.pack(fill="both", expand=True)
        viewport.columnconfigure(0, weight=1)
        viewport.rowconfigure(0, weight=1)
        self.canvas = tk.Canvas(viewport, background="#364150", cursor="crosshair", highlightthickness=0)
        vertical = ttk.Scrollbar(viewport, command=self.canvas.yview)
        horizontal = ttk.Scrollbar(viewport, orient="horizontal", command=self.canvas.xview)
        self.canvas.configure(xscrollcommand=horizontal.set, yscrollcommand=vertical.set)
        self.canvas.grid(row=0, column=0, sticky="nsew")
        vertical.grid(row=0, column=1, sticky="ns")
        horizontal.grid(row=1, column=0, sticky="ew")
        self.canvas.bind("<Configure>", self._position)
        self.canvas.bind("<ButtonPress-1>", self._press)
        self.canvas.bind("<B1-Motion>", self._motion)
        self.canvas.bind("<ButtonRelease-1>", self._release)
        self.canvas.bind("<MouseWheel>", lambda e: self.canvas.yview_scroll(-1 if e.delta > 0 else 1, "units"))
        self.root.bind("<Escape>", lambda event: self._cancel_drag())

    def _refresh_list(self) -> None:
        self._keys.clear()
        self.tree.delete(*self.tree.get_children())
        for question in self.session.questions:
            if question.page != self.page:
                continue
            row = self.tree.insert(
                "", "end", text=question.id, open=True, values=(question.type.value,),
                tags=("missing",) if question.region is None else (),
            )
            self._keys[row] = question.id, None
            for option in question.options:
                child = self.tree.insert(
                    row, "end", text=option.id, values=("Draw box" if option.region is None else "Drawn",),
                    tags=("missing",) if option.region is None else (),
                )
                self._keys[child] = question.id, option.id
        for row, key in self._keys.items():
            if self.selected == key:
                self.tree.selection_set(row)
                self.tree.see(row)
                break

    def _select(self, event=None) -> None:
        rows = self.tree.selection()
        key = self._keys.get(rows[0]) if rows else None
        if key != self.selected:
            self.selected = key
            self._render()

    def _navigate(self, index: int, selected: RegionKey | None = None) -> None:
        if index != self.page:
            self.canvas.xview_moveto(0)
            self.canvas.yview_moveto(0)
        self.page = index
        self.selected = selected
        self._refresh_list()
        self._render()

    def _status(self) -> None:
        self.page_label.configure(text=f"Page {self.page + 1} of {self.session.page_count}")
        self.prev.configure(state="normal" if self.page else "disabled")
        self.next.configure(state="normal" if self.page + 1 < self.session.page_count else "disabled")
        self.zoom_label.configure(text=f"{self._zoom:.0%}")
        reviewed = self.session.reviewed_pages
        self.review.configure(text="Page reviewed ✓" if self.page in reviewed else "Mark page reviewed")
        status = "Confirmed" if self.session.confirmed else "Draft"
        changed = "  ·  Unsaved changes" if self.session.dirty else ""
        self.state.configure(text=f"{status}  ·  Reviewed {len(reviewed)}/{self.session.page_count}{changed}")

    def _render(self) -> None:
        self._cancel_drag()
        page = self.session.preview(self.page, self.selected) if self._overlay.get() else self.session.clean_page(self.page)
        resized = page.resize(self._display_size, Image.Resampling.LANCZOS)
        self.canvas.delete("page")
        self._photo = ImageTk.PhotoImage(resized, master=self.root)
        self.canvas.create_image(0, 0, image=self._photo, anchor="nw", tags="page")
        self._position()
        self._status()
        self._thumbnail()

    def _position(self, event=None) -> None:
        if self._photo is None:
            # Windows can report a 1 x 1 canvas until the first real layout event.
            if event is not None:
                self._fit()
            return
        self._cancel_drag()
        width, height = self._display_size
        area = max(width + 32, self.canvas.winfo_width()), max(height + 32, self.canvas.winfo_height())
        self._offset = (area[0] - width) // 2, (area[1] - height) // 2
        self.canvas.coords("page", *self._offset)
        self.canvas.configure(scrollregion=(0, 0, *area))

    def _fit(self) -> None:
        zoom = fit_zoom(self.session.size, (self.canvas.winfo_width(), self.canvas.winfo_height()))
        if zoom is not None:
            self._resize(zoom)

    def _resize(self, zoom: float) -> None:
        width, height = self.session.size
        old_width, old_height = self._display_size
        cx = (self.canvas.canvasx(self.canvas.winfo_width() / 2) - self._offset[0]) / old_width
        cy = (self.canvas.canvasy(self.canvas.winfo_height() / 2) - self._offset[1]) / old_height
        self._zoom = min(max(zoom, 0.05), 2.0, (20_000_000 / (width * height)) ** 0.5)
        w, h = max(1, round(width * self._zoom)), max(1, round(height * self._zoom))
        self._display_size = (w, h)
        self._render()
        if w + 32 > self.canvas.winfo_width():
            self.canvas.xview_moveto((16 + cx * w - self.canvas.winfo_width() / 2) / (w + 32))
        if h + 32 > self.canvas.winfo_height():
            self.canvas.yview_moveto((16 + cy * h - self.canvas.winfo_height() / 2) / (h + 32))

    def _transform(self) -> ViewportTransform:
        return ViewportTransform(
            self.session.size, self._display_size, self._offset,
            (self.canvas.canvasx(0), self.canvas.canvasy(0)),
        )

    def _press(self, event: tk.Event) -> None:
        if self.selected is None:
            self._hint("Add or select a question or option before drawing.")
            return
        # Anchor in canvas coordinates so scrolling mid-drag keeps the first edge fixed.
        self._drag = self.canvas.canvasx(event.x), self.canvas.canvasy(event.y)

    def _motion(self, event: tk.Event) -> None:
        if self._drag:
            x, y = self._drag
            self.canvas.delete("drag")
            self.canvas.create_rectangle(
                x, y,
                self.canvas.canvasx(event.x), self.canvas.canvasy(event.y),
                outline="#00D5EB", width=2, dash=(6, 3), tags="drag",
            )

    def _cancel_drag(self) -> None:
        self._drag = None
        self.canvas.delete("drag")

    def _release(self, event: tk.Event) -> None:
        start = self._drag
        self._cancel_drag()
        if start is None or self.selected is None:
            return
        try:
            view = self._transform()
            origin = start[0] - view.scroll[0], start[1] - view.scroll[1]
            bounds = view.selection(origin, (event.x, event.y))
            self.session.set_bounds(self.selected, bounds)
        except ValueError as error:
            self._hint(str(error))
            return
        self._navigate(self.page, self.selected)

    def _thumbnail(self) -> None:
        self.crop_canvas.delete("all")
        self.crop_label.configure(text="Clean crop")
        if not self.selected:
            return
        try:
            image = self.session.crop(self.selected)
        except ValueError:
            self.crop_label.configure(text="Redraw this box at a larger size")
            return
        if image is None:
            self.crop_label.configure(text="Drag on the page to draw this box")
            return
        self.crop_label.configure(text=f"Clean crop  ·  {image.width} × {image.height} px")
        scale = min(268 / image.width, 114 / image.height)
        size = max(1, round(image.width * scale)), max(1, round(image.height * scale))
        self._crop_photo = ImageTk.PhotoImage(image.resize(size), master=self.root)
        self.crop_canvas.create_image(140, 63, image=self._crop_photo)

    def _inspect(self) -> None:
        if not self.selected:
            return self._hint("Select a question or option first.")
        try:
            crop = self.session.crop(self.selected)
        except ValueError as error:
            return self._hint(str(error))
        if crop is None:
            return self._hint("Draw this box first.")
        window = tk.Toplevel(self.root)
        window.title("Clean canonical crop")
        crop.thumbnail((window.winfo_screenwidth() - 100, window.winfo_screenheight() - 140))
        photo = ImageTk.PhotoImage(crop, master=window)
        label = ttk.Label(window, image=photo)
        label.image = photo
        label.pack(padx=10, pady=10)

    def _question_dialog(self, edit: bool = False) -> None:
        question = self.session.question(self.selected[0]) if edit and self.selected else None
        identifier = QuestionDialog(self.root, self.session, self.page, question).result
        if identifier:
            self._navigate(self.session.question(identifier).page, (identifier, None))

    def _add_option(self, previous: str | None = None) -> None:
        if not self.selected:
            return self._hint("Select a multiple-choice question first.")
        question = self.session.question(self.selected[0])
        if previous is None and question.type is not QuestionType.MULTIPLE_CHOICE:
            return self._hint("Scale boxes are created automatically. Add options to multiple-choice questions.")
        name = simpledialog.askstring("Option", "Option ID", initialvalue=previous or "", parent=self.root)
        if name is None:
            return
        try:
            self.session.put_option(question.id, name, previous_id=previous)
        except ValueError as error:
            return self._hint(str(error))
        self._navigate(self.page, (question.id, name))

    def _edit(self) -> None:
        if self.selected is None:
            self._hint("Select a question or option first.")
        elif self.selected[1] is None:
            self._question_dialog(edit=True)
        else:
            self._add_option(self.selected[1])

    def _clear(self) -> None:
        if self.selected:
            self.session.set_bounds(self.selected, None)
            self._navigate(self.page, self.selected)

    def _remove(self) -> None:
        if not self.selected:
            return
        key = self.selected
        if key[1] and self.session.question(key[0]).type is QuestionType.SCALE:
            self._clear()
        elif messagebox.askyesno("Remove entry?", f"Remove {key[1] or key[0]} and its geometry?", parent=self.root):
            self.session.remove(key)
            self._navigate(self.page, (key[0], None) if key[1] else None)

    def _hint(self, message: str) -> None:
        messagebox.showinfo("Calibration", message, parent=self.root)

    def _review(self) -> None:
        try:
            self.session.review_page(self.page)
        except ValueError as error:
            return self._hint(str(error))
        self._status()

    def _validate(self) -> None:
        try:
            draft = self.session.validate()
        except ValueError as error:
            return self._hint(str(error))
        self._hint(f"Valid draft with {len(draft.questions)} questions. Review every page before confirming.")

    def _save(self, *, choose: bool = False, confirm: bool = False) -> None:
        target = self.output
        if choose or target is None:
            filename = filedialog.asksaveasfilename(
                parent=self.root, title="Save calibration YAML", defaultextension=".yaml",
                filetypes=[("YAML", "*.yaml *.yml")], confirmoverwrite=False,
                initialfile=target.name if target else "calibrated.yaml",
            )
            if not filename:
                return
            target = Path(filename)
        overwrite = target.resolve() == self.session.editable_path
        if target.exists() and not overwrite:
            return self._hint("This file is protected. Use Save as to choose a new file, or reopen it for editing.")
        state = "confirmed layout" if confirm or self.session.confirmed else "draft"
        action = "Replace" if overwrite else "Create"
        if (confirm or overwrite) and not messagebox.askyesno(
            "Confirm save", f"{action} {target} with the current {state}?", parent=self.root,
        ):
            return
        try:
            if confirm:
                self.session.confirm()
            self.output = self.session.save(target, overwrite=overwrite).path
        except (ValueError, OSError) as error:
            self._status()
            return self._hint(str(error))
        self._status()
        self._hint(f"Saved {state} to {self.output}")

    def _close(self) -> None:
        if not self.session.dirty or messagebox.askyesno(
            "Unsaved changes", "Discard unsaved calibration changes?", parent=self.root,
        ):
            self.root.destroy()
