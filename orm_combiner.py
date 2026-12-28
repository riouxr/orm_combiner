#!/usr/bin/env python3
"""
ORM Texture Combiner
Combines three texture maps into a single ORM texture:
- Red channel from AO/Occlusion map
- Green channel from Roughness map
- Blue channel from Metallic map

Automatically detects common texture suffixes (case-insensitive) and UDIM tiles.
Output names are built from an editable prefix, name and per-map suffix.
"""

import os
import re
import shutil
import tkinter as tk
from collections import Counter
from tkinter import ttk, messagebox

from PIL import Image
from tkinterdnd2 import DND_FILES, TkinterDnD

APP_TITLE = "ORM Texture Combiner"

# ── palette, shared with BB_SpriteSheet_Maker ───────────────────────────────
DARK = "#26262a"            # window
PANEL = "#303036"           # header and naming fields
CARD = "#1c1c1f"            # list and text entries
BORDER = "#45454c"
ACCENT = "#4aa3ff"
SELECTED = "#2f6fae"
PRIMARY = "#2a78c8"         # main action button
PRIMARY_HOVER = "#3489dc"
BUTTON = "#3a3a40"
HOVER = "#46464e"
BUTTON_OFF = "#2b2b2f"
DISABLED = "#77777d"
TEXT = "#dedee2"
BRIGHT = "#ffffff"
MUTED = "#9a9aa0"
GREEN = "#7ddc7d"
RED = "#ff8f8f"
YELLOW = "#d6a93a"

UI = ("Segoe UI", 9)
UI_SMALL = ("Segoe UI", 8)
UI_BOLD = ("Segoe UI", 9, "bold")
UI_TITLE = ("Segoe UI", 14, "bold")

# ── texture detection ───────────────────────────────────────────────────────
IMAGE_EXTENSIONS = ('.png', '.jpg', '.jpeg', '.tga', '.tiff')
OUTPUT_FOLDER = "Converted"

# Checked in this order; matching is case-insensitive.
MAP_SUFFIXES = {
    'AO': ['_ao', '_o', '_occ', '_occlusion', '_ambientocclusion'],
    'ROUGH': ['_rough', '_r', '_roughness', '_gloss', '_glossiness'],
    'METAL': ['_metal', '_met', '_m', '_metallic', '_metalness'],
    'ALBEDO': ['_albedo', '_basecolor', '_bc', '_diffuse', '_color', '_col', '_alb'],
    'NORMAL': ['_normal', '_normalmap', '_norm', '_nrm', '_n'],
    'HEIGHT': ['_height', '_displacement', '_disp', '_displace', '_h', '_d'],
}
MAP_TYPES = tuple(MAP_SUFFIXES)
ORM_TYPES = ('AO', 'ROUGH', 'METAL')

# A UDIM tile at the end of a name. ".1001" is the standard form. "_1001" is
# limited to 1xxx so that resolutions such as _2048 and _4096 are left alone.
UDIM_PATTERN = re.compile(r'(?:\.([1-9]\d{3})|_(1\d{3}))$')


def split_udim(name):
    """('Grid_M.1001') -> ('Grid_M', '1001', False); no tile -> (name, None, False).

    The last value is True for "_1024", which could also be a resolution.
    """
    match = UDIM_PATTERN.search(name)
    if match:
        tile = match.group(1) or match.group(2)
        if int(tile) >= 1001:
            return name[:match.start()], tile, match.group(0) == '_1024'
    return name, None, False


def _strip_albedo_suffix(name):
    """Drop a leftover albedo suffix from generator naming like T_foo_BC_NORM."""
    for suffix in MAP_SUFFIXES['ALBEDO']:
        if name.lower().endswith(suffix):
            return name[:-len(suffix)]
    return name


def _split_map_suffix(name):
    """Return (map type, name without its suffix). No known suffix means albedo."""
    for map_type, suffixes in MAP_SUFFIXES.items():
        for suffix in suffixes:
            if name.lower().endswith(suffix):
                base = name[:-len(suffix)]
                return map_type, base if map_type == 'ALBEDO' else _strip_albedo_suffix(base)
    return 'ALBEDO', name


def parse_filename(filename, udim=True):
    """Return (map type, base name, UDIM tile or None, tile is ambiguous).

    The tile may follow the map suffix (Grid_M.1001) or precede it (Grid.1001_M).
    """
    name = os.path.splitext(filename)[0]
    tile, ambiguous = None, False
    if udim:
        name, tile, ambiguous = split_udim(name)
    map_type, base = _split_map_suffix(name)
    if udim and not tile:
        base, tile, ambiguous = split_udim(base)
        if tile and map_type != 'ALBEDO':
            base = _strip_albedo_suffix(base)
    if base.lower().startswith('t_'):
        base = base[2:]
    return map_type, base, tile, ambiguous


def build_groups(paths):
    """Sort files into sets: {(base name, tile or None): {map type: path}}."""
    parsed = [(path, parse_filename(os.path.basename(path))) for path in paths]
    # "_1024" is only a tile when the same texture also has unmistakable tiles.
    udim_bases = {base for _, (_, base, tile, ambiguous) in parsed if tile and not ambiguous}
    groups = {}
    for path, (map_type, base, tile, ambiguous) in parsed:
        if ambiguous and base not in udim_bases:
            map_type, base, tile, _ = parse_filename(os.path.basename(path), udim=False)
        if base.strip():
            groups.setdefault((base, tile), {})[map_type] = path
    return groups


# ── output naming ───────────────────────────────────────────────────────────
DEFAULT_PREFIX = "T_"
DEFAULT_NAME = "*"
DEFAULT_SUFFIXES = {'ORM': "_ORM", 'ALBEDO': "_BC", 'NORMAL': "_N", 'HEIGHT': "_D"}
ILLEGAL_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


class Naming:
    """prefix + name + suffix, then the UDIM tile and extension."""

    def __init__(self, prefix=DEFAULT_PREFIX, name=DEFAULT_NAME, suffixes=None):
        self.prefix = prefix
        self.name = name.strip() or "*"
        self.suffixes = {**DEFAULT_SUFFIXES, **(suffixes or {})}

    def error(self):
        """Return why these names cannot be used, or None."""
        parts = [self.prefix, self.name.replace("*", ""), *self.suffixes.values()]
        bad = sorted(set(ILLEGAL_CHARS.findall("".join(parts))))
        if bad:
            return "Not allowed in file names:  " + "  ".join(bad)
        return None

    def filename(self, base, tile, output, ext):
        # Don't double a prefix the source already has ("SM_" + "SM_Rock").
        # Only when it ends in a separator: "T" must not eat into "Table".
        prefix = self.prefix
        if (prefix and not prefix[-1].isalnum() and len(base) > len(prefix)
                and base.lower().startswith(prefix.lower())):
            base = base[len(prefix):]
        stem = prefix + self.name.replace("*", base) + self.suffixes[output]
        return stem + (f".{tile}" if tile else "") + ext


def orm_complete(group):
    return all(t in group for t in ORM_TYPES)


def plan_outputs(key, group, naming):
    """List what a set produces as (output type, full output path)."""
    base, tile = key
    source = next(group[t] for t in MAP_TYPES if t in group)
    folder = os.path.join(os.path.dirname(source), OUTPUT_FOLDER)
    outputs = []
    if any(t in group for t in ORM_TYPES):
        outputs.append(('ORM', os.path.join(folder, naming.filename(base, tile, 'ORM', '.png'))))
    for map_type in ('ALBEDO', 'NORMAL', 'HEIGHT'):
        if map_type in group:
            ext = os.path.splitext(group[map_type])[1]
            outputs.append((map_type, os.path.join(
                folder, naming.filename(base, tile, map_type, ext))))
    return outputs


def find_collisions(paths):
    """Return the normalised paths that more than one output would write to."""
    counts = Counter(os.path.normcase(p) for p in paths)
    return {p for p, n in counts.items() if n > 1}


def combine_orm(group, output_path):
    """Pack the red channel of AO, roughness and metallic into RGB. Missing maps are black."""
    channels = []
    for map_type in ORM_TYPES:
        if map_type in group:
            with Image.open(group[map_type]) as img:
                channels.append(img.convert('RGB').getchannel(0))
        else:
            channels.append(None)
    sizes = {c.size for c in channels if c is not None}
    if len(sizes) > 1:
        raise ValueError("Size mismatch")
    size = sizes.pop()
    channels = [c if c is not None else Image.new('L', size, 0) for c in channels]
    Image.merge('RGB', channels).save(output_path, 'PNG')


# ── UI ──────────────────────────────────────────────────────────────────────
class FlatButton(tk.Label):
    """Label styled as a button, so it can be coloured like the rest of the UI."""

    def __init__(self, parent, text, command, primary=False):
        self._command = command
        self._primary = primary
        self._enabled = True
        super().__init__(parent, text=f"  {text}  ",
                         font=UI_BOLD if primary else UI, pady=5)
        self.bind("<Button-1>", lambda _e: self._enabled and self._command())
        self.bind("<Enter>", self._enter)
        self.bind("<Leave>", lambda _e: self._paint())
        self._paint()

    def _enter(self, _event):
        if self._enabled:
            self.configure(bg=PRIMARY_HOVER if self._primary else HOVER)

    def _paint(self):
        if not self._enabled:
            self.configure(bg=BUTTON_OFF, fg=DISABLED, cursor="")
        elif self._primary:
            self.configure(bg=PRIMARY, fg=BRIGHT, cursor="hand2")
        else:
            self.configure(bg=BUTTON, fg=TEXT, cursor="hand2")

    def set_enabled(self, on):
        self._enabled = bool(on)
        self._paint()


class ORMCombiner:
    COLUMNS = (('AO', "AO"), ('ROUGH', "ROUGH"), ('METAL', "METAL"),
               ('ALBEDO', "ALBEDO"), ('NORMAL', "NORMAL"), ('HEIGHT', "HEIGHT"))

    def __init__(self, root):
        self.root = root
        root.title(APP_TITLE)
        root.geometry("1020x720")
        root.minsize(900, 560)
        root.configure(bg=DARK)

        self.paths = []     # every accepted file, in the order it was added
        self.groups = {}    # see build_groups

        self.ignore_missing = tk.BooleanVar(value=False)
        self.prefix = tk.StringVar(value=DEFAULT_PREFIX)
        self.name = tk.StringVar(value=DEFAULT_NAME)
        self.suffixes = {k: tk.StringVar(value=v) for k, v in DEFAULT_SUFFIXES.items()}

        self._style()
        self._build_header()
        self._build_naming()
        self._build_footer()
        self._build_list()

        for var in (self.ignore_missing, self.prefix, self.name, *self.suffixes.values()):
            var.trace_add("write", lambda *_: self.refresh())

        root.drop_target_register(DND_FILES)
        root.dnd_bind('<<Drop>>', self.on_drop)
        self.refresh()

    # -- layout --------------------------------------------------------------

    def _style(self):
        style = ttk.Style(self.root)
        style.theme_use("clam")   # the only stock theme that takes these colours
        style.configure("BB.Treeview", background=CARD, fieldbackground=CARD,
                        foreground=TEXT, borderwidth=0, relief="flat",
                        bordercolor=CARD, lightcolor=CARD, darkcolor=CARD,
                        rowheight=22, font=UI)
        style.map("BB.Treeview", background=[("selected", SELECTED)],
                  foreground=[("selected", BRIGHT)])
        style.configure("BB.Treeview.Heading", background=PANEL, foreground=MUTED,
                        relief="flat", borderwidth=0, padding=(6, 5), font=UI_SMALL)
        style.map("BB.Treeview.Heading", background=[("active", HOVER)])
        style.configure("BB.Vertical.TScrollbar", background=BORDER, troughcolor=DARK,
                        bordercolor=DARK, lightcolor=BORDER,
                        darkcolor=BORDER, arrowcolor=MUTED, borderwidth=0, relief="flat")
        style.map("BB.Vertical.TScrollbar",
                  background=[("active", ACCENT), ("pressed", ACCENT)])

    @staticmethod
    def _label(parent, text="", bg=PANEL, fg=MUTED, font=UI_SMALL, **kw):
        return tk.Label(parent, text=text, bg=bg, fg=fg, font=font, **kw)

    def _field(self, parent, text, var, width, padx=(0, 12)):
        """A small caption with its entry underneath."""
        box = tk.Frame(parent, bg=PANEL)
        box.pack(side="left", padx=padx)
        self._label(box, text).pack(anchor="w")
        tk.Entry(box, textvariable=var, width=width, bg=CARD, fg=TEXT,
                 insertbackground=TEXT, relief="flat", bd=0, highlightthickness=1,
                 highlightbackground=BORDER, highlightcolor=ACCENT, font=UI).pack(ipady=3)

    def _build_header(self):
        header = tk.Frame(self.root, bg=PANEL, height=56)
        header.pack(fill="x")
        header.pack_propagate(False)
        dot = tk.Canvas(header, width=10, height=10, bg=PANEL, highlightthickness=0)
        dot.pack(side="left", padx=(22, 9))
        dot.create_oval(0, 0, 10, 10, fill=ACCENT, outline="")
        self._label(header, APP_TITLE, fg=TEXT, font=UI_TITLE).pack(side="left")
        self.count_label = self._label(header)
        self.count_label.pack(side="right", padx=22)

    def _build_naming(self):
        panel = tk.Frame(self.root, bg=PANEL, padx=22)
        panel.pack(fill="x")
        row = tk.Frame(panel, bg=PANEL)
        row.pack(fill="x")
        self._field(row, "Prefix", self.prefix, 12)
        self._field(row, "Name   (* = detected name)", self.name, 28, padx=(0, 28))
        for output, caption in (('ORM', "ORM suffix"), ('ALBEDO', "Albedo suffix"),
                                ('NORMAL', "Normal suffix"), ('HEIGHT', "Height suffix")):
            self._field(row, caption, self.suffixes[output], 12)
        self.example_label = self._label(panel, anchor="w")
        self.example_label.pack(fill="x", pady=(8, 10))
        tk.Frame(self.root, bg=ACCENT, height=2).pack(fill="x")

    def _build_list(self):
        wrap = tk.Frame(self.root, bg=DARK)
        wrap.pack(fill="both", expand=True, padx=22, pady=(14, 0))
        scrollbar = ttk.Scrollbar(wrap, orient="vertical", style="BB.Vertical.TScrollbar")
        scrollbar.pack(side="right", fill="y", padx=(6, 0))
        card = tk.Frame(wrap, bg=CARD, highlightbackground=BORDER, highlightthickness=2)
        card.pack(side="left", fill="both", expand=True)

        self.tree = ttk.Treeview(card, style="BB.Treeview", show="tree headings",
                                 columns=[c for c, _ in self.COLUMNS] + ["output"],
                                 yscrollcommand=scrollbar.set)
        scrollbar.configure(command=self.tree.yview)
        self.tree.heading("#0", text="TEXTURE SET", anchor="w")
        self.tree.column("#0", width=230, minwidth=120)
        for column, caption in self.COLUMNS:
            self.tree.heading(column, text=caption)
            self.tree.column(column, width=62, anchor="center", stretch=False)
        self.tree.heading("output", text="OUTPUT", anchor="w")
        self.tree.column("output", width=300, minwidth=150)
        for tag, colour in (("ready", GREEN), ("incomplete", YELLOW), ("conflict", RED)):
            self.tree.tag_configure(tag, foreground=colour)
        self.tree.pack(fill="both", expand=True)

        # Empty-state hint, shown over the list while it has no rows.
        self.empty_hint = tk.Frame(card, bg=CARD)
        self._label(self.empty_hint, "⬇", CARD, ACCENT, ("Segoe UI", 28)).pack()
        self._label(self.empty_hint, "Drop texture files or folders here",
                    CARD, TEXT, UI_BOLD).pack(pady=(4, 2))
        self._label(self.empty_hint, "AO, roughness, metallic, albedo, normal, height.  "
                                     "UDIM tiles are detected.", CARD).pack()

    def _build_footer(self):
        footer = tk.Frame(self.root, bg=DARK)
        footer.pack(side="bottom", fill="x", padx=22, pady=14)
        self.combine_btn = FlatButton(footer, "Combine All Textures",
                                      self.combine_all_textures, primary=True)
        self.combine_btn.pack(side="right")
        FlatButton(footer, "Clear", self.clear_all).pack(side="right", padx=(0, 8))
        tk.Checkbutton(footer, text="Process incomplete sets (missing maps are black)",
                       variable=self.ignore_missing, bg=DARK, fg=MUTED,
                       activebackground=DARK, activeforeground=TEXT, selectcolor=CARD,
                       font=UI, bd=0, highlightthickness=0,
                       cursor="hand2").pack(side="right", padx=(0, 16))
        self.status_label = self._label(footer, "Ready. Drop files to begin.", DARK, font=UI)
        self.status_label.pack(side="left")

    # -- files ---------------------------------------------------------------

    def on_drop(self, event):
        self.add_paths(self.root.tk.splitlist(event.data))

    def add_paths(self, dropped):
        found = []
        for path in dropped:
            path = path.strip('{}')   # Windows sometimes leaves the braces on
            if os.path.isdir(path):
                for folder, subfolders, filenames in os.walk(path):
                    # Our own output would otherwise come back in as a source.
                    subfolders[:] = [s for s in subfolders if s != OUTPUT_FOLDER]
                    found += [os.path.join(folder, f) for f in filenames
                              if f.lower().endswith(IMAGE_EXTENSIONS)]
            elif os.path.isfile(path):
                found.append(path)
        if not found:
            return
        # A re-dropped file moves to the end, so the latest drop wins its slot.
        self.paths = [p for p in self.paths if p not in set(found)] + found
        self.groups = build_groups(self.paths)
        self.status_label.config(text=f"Added {len(found)} file(s).")
        self.refresh()

    def clear_all(self):
        self.paths = []
        self.groups = {}
        self.status_label.config(text="Cleared. Ready to drop files.")
        self.refresh()

    # -- preview -------------------------------------------------------------

    def naming(self):
        return Naming(self.prefix.get(), self.name.get(),
                      {k: v.get() for k, v in self.suffixes.items()})

    def processable(self):
        return {key: group for key, group in self.groups.items()
                if self.ignore_missing.get() or orm_complete(group)}

    def refresh(self):
        """Redraw the list, the example names and the button for the current settings."""
        naming = self.naming()
        error = naming.error()
        todo = self.processable()
        plans = {key: plan_outputs(key, group, naming) for key, group in self.groups.items()}
        collisions = find_collisions(p for key in todo for _, p in plans[key])

        def tag_for(key):
            if key in todo and any(os.path.normcase(p) in collisions for _, p in plans[key]):
                return "conflict"
            return "ready" if orm_complete(self.groups[key]) else "incomplete"

        closed = {self.tree.item(i, "text") for i in self.tree.get_children()
                  if self.tree.get_children(i) and not self.tree.item(i, "open")}
        self.tree.delete(*self.tree.get_children())

        sets = {}
        for base, tile in sorted(self.groups, key=lambda k: (k[0].lower(), k[0], k[1] or "")):
            sets.setdefault(base, []).append(tile)

        for base, tiles in sets.items():
            parent = ""
            if tiles != [None]:
                keys = [(base, t) for t in tiles]
                tags = {tag_for(k) for k in keys}
                worst = next(t for t in ("conflict", "incomplete", "ready") if t in tags)
                counts = [sum(t in self.groups[k] for k in keys) for t, _ in self.COLUMNS]
                title = f"{base}  ({len(tiles)} tile{'s' if len(tiles) != 1 else ''})"
                parent = self.tree.insert(
                    "", "end", text=title, open=title not in closed, tags=(worst,),
                    values=[f"{n}/{len(tiles)}" if n else "" for n in counts] + [""])
            for tile in tiles:
                key = (base, tile)
                group = self.groups[key]
                marks = ["✓" if t in group else ("✗" if t in ORM_TYPES else "")
                         for t, _ in self.COLUMNS]
                if key in todo:
                    output = ",  ".join(os.path.basename(p) for _, p in plans[key])
                else:
                    output = "skipped, incomplete"
                self.tree.insert(parent, "end", text=(tile or "no tile") if parent else base,
                                 values=marks + [output], tags=(tag_for(key),))

        if self.groups:
            self.empty_hint.place_forget()
        else:
            self.empty_hint.place(relx=0.5, rely=0.5, anchor="center")

        if error:
            self.example_label.config(text=error, fg=RED)
        elif collisions:
            self.example_label.config(
                fg=RED, text="Several files would get the same name. Add * to the name, "
                             "or make the suffixes different.")
        else:
            base, tile = next(iter(todo or self.groups), ("Wood", None))
            names = [naming.filename(base, tile, output, ".png") for output in DEFAULT_SUFFIXES]
            self.example_label.config(text="Example:  " + "    ".join(names), fg=MUTED)

        self.count_label.config(
            text=f"{len(self.paths)} files   {len(sets)} texture sets" if self.paths else "")
        self.combine_btn.set_enabled(todo and not error and not collisions)

    # -- processing ----------------------------------------------------------

    def combine_all_textures(self):
        """Write the ORM textures and copy albedo/normal/height under their new names."""
        naming = self.naming()
        todo = self.processable()
        skipped = [key for key in self.groups if key not in todo]
        if skipped:
            names = [".".join(filter(None, key)) for key in skipped]
            if not messagebox.askyesno(
                    "Incomplete Sets Detected",
                    f"Found {len(names)} incomplete ORM set(s):\n" + "\n".join(names[:5])
                    + ("\n..." if len(names) > 5 else "")
                    + f"\n\nContinue with {len(todo)} complete set(s)?"):
                return

        done, partial, errors = Counter(), 0, []
        for index, (key, group) in enumerate(todo.items(), 1):
            self.status_label.config(text=f"Processing {index}/{len(todo)}...")
            self.root.update_idletasks()
            for output, path in plan_outputs(key, group, naming):
                try:
                    os.makedirs(os.path.dirname(path), exist_ok=True)
                    if output == 'ORM':
                        combine_orm(group, path)
                        partial += not orm_complete(group)
                    else:
                        shutil.copy2(group[output], path)
                    done[output] += 1
                except Exception as e:
                    errors.append(f"{os.path.basename(path)}: {e}")

        lines = [f"Created {done['ORM']} ORM texture(s)"
                 + (f", {partial} with missing channels" if partial else "")]
        for output, caption in (('ALBEDO', "albedo"), ('NORMAL', "normal"), ('HEIGHT', "height")):
            if done[output]:
                lines.append(f"Copied and renamed {done[output]} {caption} map(s)")
        lines.append(f"\nSaved to the '{OUTPUT_FOLDER}' subfolder(s)")
        self.status_label.config(
            text=f"Done. {sum(done.values())} file(s) written, {len(errors)} error(s).")
        if errors:
            lines.append(f"\n{len(errors)} error(s):\n" + "\n".join(errors[:10]))
            if len(errors) > 10:
                lines.append(f"... and {len(errors) - 10} more")
            messagebox.showwarning("Batch Complete with Errors", "\n".join(lines))
        else:
            messagebox.showinfo("Batch Complete", "\n".join(lines))


def main():
    root = TkinterDnD.Tk()
    ORMCombiner(root)
    root.mainloop()


if __name__ == "__main__":
    main()
