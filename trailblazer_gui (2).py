import os
import sys
import webbrowser
import tkinter as tk
from tkinter import ttk, messagebox

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
try:
    import map_utils
    import trail_logic as logic
except Exception as _err:
    _r = tk.Tk()
    _r.withdraw()
    messagebox.showerror(
        "Trailblazer can't start",
        "%s\n\nPut all of these files in the SAME folder as trailblazer_gui.py:\n"
        "  map_utils.py\n  trail_logic.py\n  trail_edit_funcs.py\n  db_funcs.py\n  .env\n\n"
        "This file is in:\n%s" % (_err, _HERE))
    sys.exit(1)

GREEN = "#1b5e20"
LIGHT_GREEN = "#e8f5e9"
MARKER_BLUE = "#1a73e8"
MARKER_RED = "#d93025"


class Database:

    def __init__(self):
        import db_funcs
        import trail_edit_funcs
        self._read = db_funcs
        self._edit = trail_edit_funcs

    def get_all_trails(self):
        if not self._read.db_host:
            raise RuntimeError("DB_HOST is missing. Make sure the .env file is in the same "
                               "folder as trailblazer_gui.py and has the database settings.")
        return self._read.get_all_trails()

    def get_comments(self, trail_id):
        return self._read.get_comments(trail_id)

    def add_comment(self, trail_id, comment, name):
        return self._edit.add_comment(trail_id, comment, name)

    def add_trail(self, values):
        return self._edit.add_trail(values)

    def update_trail(self, trail_id, values):
        return self._edit.update_trail(trail_id, values)

    def delete_trail(self, trail_id):
        return self._edit.delete_trail(trail_id)

    def get_trail_schema(self):
        return self._edit.get_trail_schema()

    def get_comment_limits(self):
        return self._edit.get_comment_limits()


class MapPanel:
    MARKER_RADIUS = 11
    CACHE_LIMIT = 300

    def __init__(self, parent, app, on_marker_click=None, numbered=True):
        self.app = app
        self.on_marker_click = on_marker_click
        self.numbered = numbered
        self.points = []
        self.selected_id = None
        self.center = map_utils.DEFAULT_CENTER
        self.zoom = map_utils.DEFAULT_ZOOM
        self.tiles = []
        self.message = ""
        self._cache = {}
        self._last_canvas_size = (0, 0)
        self._resize_job = None
        self.auto_fit = True

        self.frame = ttk.Frame(parent)
        self.frame.columnconfigure(0, weight=1)
        self.frame.rowconfigure(0, weight=1)
        self.canvas = tk.Canvas(self.frame, width=430, height=380, bg="#e8eaed",
                                highlightthickness=1, highlightbackground="#9aa0a6")
        self.canvas.grid(row=0, column=0, sticky="nsew")

        controls = ttk.Frame(self.frame)
        controls.grid(row=1, column=0, sticky="ew", pady=(4, 0))
        for text, command in (("+", self.zoom_in), ("\u2212", self.zoom_out),
                              ("\u25C0", lambda: self.pan(-0.33, 0)),
                              ("\u25B2", lambda: self.pan(0, -0.33)),
                              ("\u25BC", lambda: self.pan(0, 0.33)),
                              ("\u25B6", lambda: self.pan(0.33, 0)),
                              ("Fit all", self.fit)):
            ttk.Button(controls, text=text, width=(6 if len(text) > 1 else 3),
                       command=command).pack(side="left", padx=2)

        self.canvas.bind("<Configure>", self._on_configure)

    def _canvas_size(self):
        w, h = self.canvas.winfo_width(), self.canvas.winfo_height()
        if w < 60 or h < 60:
            w, h = 430, 380
        return w, h

    def _picture_size(self):
        return self._canvas_size()

    def _on_configure(self, event=None):
        size = self._canvas_size()
        if abs(size[0] - self._last_canvas_size[0]) < 8 and abs(size[1] - self._last_canvas_size[1]) < 8:
            return
        self._last_canvas_size = size
        if self._resize_job is not None:
            self.canvas.after_cancel(self._resize_job)
        self._resize_job = self.canvas.after(350, self._after_resize)

    def _after_resize(self):
        if self.auto_fit:
            self._fit()
        self.refresh()

    def set_points(self, points, selected_id=None, fit=True):
        self.points = list(points)
        self.selected_id = selected_id
        if fit:
            self._fit()
        self.refresh()

    def select(self, point_id):
        self.selected_id = point_id
        point = next((p for p in self.points if p["id"] == point_id), None)
        if point is not None:
            w, h = self._picture_size()
            px, py = map_utils.latlon_to_view(point["lat"], point["lon"], self.center[0],
                                              self.center[1], self.zoom, w, h)
            margin = 25
            if not (margin <= px <= w - margin and margin <= py <= h - margin):
                self.center = (point["lat"], point["lon"])
                self.auto_fit = False
                self.refresh()
                return
        self._draw()

    def _fit(self):
        self.auto_fit = True
        w, h = self._picture_size()
        lat, lon, zoom = map_utils.fit_view([(p["lat"], p["lon"]) for p in self.points], w, h)
        self.center, self.zoom = (lat, lon), zoom

    def fit(self):
        self._fit()
        self.refresh()

    def zoom_in(self):
        self.auto_fit = False
        self.zoom = min(map_utils.MAX_ZOOM, self.zoom + 1)
        self.refresh()

    def zoom_out(self):
        self.auto_fit = False
        self.zoom = max(map_utils.MIN_ZOOM, self.zoom - 1)
        self.refresh()

    def pan(self, fraction_x, fraction_y):
        self.auto_fit = False
        w, h = self._picture_size()
        self.center = map_utils.pan_center(self.center[0], self.center[1], self.zoom,
                                           fraction_x * w, fraction_y * h)
        self.refresh()

    def refresh(self):
        self._resize_job = None
        self._last_canvas_size = self._canvas_size()
        w, h = self._picture_size()
        self.tiles = []
        self.message = ""
        needed = map_utils.tiles_for_view(self.center[0], self.center[1], self.zoom, w, h)
        if any((z, x, y) not in self._cache for z, x, y, _, _ in needed):
            self._show_loading()
        for z, x, y, left, top in needed:
            data = self._cache.get((z, x, y))
            if data is None:
                try:
                    data = map_utils.png_to_base64(self.app.fetch_tile(z, x, y))
                except map_utils.MapError as err:
                    self.message = str(err)
                    break
                if len(self._cache) >= self.CACHE_LIMIT:
                    self._cache.pop(next(iter(self._cache)))
                self._cache[(z, x, y)] = data
            try:
                self.tiles.append((tk.PhotoImage(data=data), left, top))
            except tk.TclError:
                self.message = "Couldn't read the map picture."
        if self.message:
            self.tiles = []
        self._draw()

    def _show_loading(self):
        w, h = self._canvas_size()
        self.canvas.delete("all")
        self.canvas.create_text(w / 2, h / 2, text="Loading map...", fill="#5f6368")
        self.canvas.update_idletasks()

    def _draw(self):
        w, h = self._picture_size()
        self.canvas.delete("all")
        if self.tiles:
            for photo, left, top in self.tiles:
                self.canvas.create_image(left, top, anchor="nw", image=photo)
            self.canvas.create_text(w - 4, h - 4, anchor="se", text=map_utils.ATTRIBUTION,
                                    fill="#333333", font=("TkDefaultFont", 7))
        else:
            self.canvas.create_rectangle(0, 0, w, h, fill="#e8eaed", outline="")
            if self.message:
                self.canvas.create_text(w / 2, h / 2, text=self.message, fill="#5f6368",
                                        width=max(150, w - 60), justify="center")

        ordered = [p for p in self.points if p["id"] != self.selected_id]
        ordered += [p for p in self.points if p["id"] == self.selected_id]
        for p in ordered:
            px, py = map_utils.latlon_to_view(p["lat"], p["lon"], self.center[0],
                                              self.center[1], self.zoom, w, h)
            if 0 <= px <= w and 0 <= py <= h:
                self._draw_marker(p, px, py)

    def _draw_marker(self, point, x, y):
        selected = point["id"] == self.selected_id
        r = self.MARKER_RADIUS + (3 if selected else 0)
        tag = "marker%s" % point["id"]
        self.canvas.create_oval(x - r, y - r, x + r, y + r,
                                fill=(MARKER_RED if selected else MARKER_BLUE),
                                outline="white", width=2, tags=(tag, "marker"))
        if self.numbered and point["label"] != "":
            self.canvas.create_text(x, y, text=str(point["label"]), fill="white",
                                    font=("TkDefaultFont", 8, "bold"), tags=(tag, "marker"))
        self.canvas.tag_bind(tag, "<Button-1>", lambda e, pid=point["id"]: self._marker_clicked(pid))

    def _marker_clicked(self, point_id):
        self.selected_id = point_id
        self._draw()
        if self.on_marker_click:
            self.on_marker_click(point_id)


class TrailblazerApp:
    COLUMNS = (("num", "#", 34, "center", 34),
               ("name", "Name", 190, "w", 120),
               ("type", "Type", 85, "w", 60),
               ("surface", "Surface", 85, "w", 60),
               ("level", "Level", 75, "w", 50),
               ("length", "Length", 70, "e", 55),
               ("address", "Trailhead address", 240, "w", 120),
               ("more", "", 40, "center", 40))
    SORTABLE = {"name": "name", "type": "type", "surface": "surface",
                "level": "level", "length": "length", "address": "address"}

    def __init__(self, root, db, fetch_tile=None, geocode=None,
                 open_url=None, dialogs=None):
        self.root = root
        self.db = db
        self.fetch_tile = fetch_tile or map_utils.fetch_tile
        self.geocode = geocode or map_utils.geocode_address
        self.open_url = open_url or webbrowser.open
        self.dialogs = dialogs or messagebox

        self.trails = []
        self.shown = []
        self.by_id = {}
        self.iid_to_id = {}
        self.selected_id = None
        self.sort_key = "name"
        self.sort_asc = True
        self.type_vars = {}
        self.surface_vars = {}
        self._last_shown_ids = None
        self._syncing = False
        self.current_id = None
        self.form_mode = "add"
        self.form_trail_id = None
        self.form_return = "main"
        self.schema = None
        self.comment_limits = None

        root.title("Trailblazer")
        root.geometry("1280x760")
        root.minsize(1100, 650)

        self._build_styles()
        container = ttk.Frame(root)
        container.pack(fill="both", expand=True)
        container.rowconfigure(0, weight=1)
        container.columnconfigure(0, weight=1)
        self.pages = {}
        for name, builder in (("main", self._build_main), ("details", self._build_details),
                              ("form", self._build_form)):
            frame = ttk.Frame(container)
            frame.grid(row=0, column=0, sticky="nsew")
            builder(frame)
            self.pages[name] = frame
        self.show_page("main")
        self.root.bind("<Escape>", self._on_escape)

        self.root.update_idletasks()
        self.load_trails()

    def _build_styles(self):
        style = ttk.Style()
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure("Header.TFrame", background=GREEN)
        style.configure("Header.TLabel", background=GREEN, foreground="white")
        style.configure("Title.TLabel", background=GREEN, foreground="white",
                        font=("TkDefaultFont", 20, "bold"))
        style.configure("Big.TLabel", font=("TkDefaultFont", 18, "bold"))
        style.configure("Bold.TLabel", font=("TkDefaultFont", 10, "bold"))
        style.configure("Hint.TLabel", foreground="#5f6368", font=("TkDefaultFont", 8))
        style.configure("Error.TLabel", foreground="#b3261e")
        style.configure("Ok.TLabel", foreground=GREEN)
        style.configure("Treeview", rowheight=26)
        style.configure("Treeview.Heading", font=("TkDefaultFont", 10, "bold"))

    def show_page(self, name):
        self.current_page = name
        self.pages[name].tkraise()

    def _on_escape(self, event=None):
        if self.current_page != "main":
            self.show_page("main")

    def set_status(self, text, error=False):
        self.status_label.configure(text=text, style=("Error.TLabel" if error else "Ok.TLabel"))

    def _db_error(self, doing, err):
        self.dialogs.showerror("Database problem", "Couldn't %s.\n\n%s" % (doing, err))

    def selected_trail(self):
        return self.by_id.get(self.selected_id)

    def _build_main(self, page):
        page.columnconfigure(0, weight=1)
        page.rowconfigure(1, weight=1)

        header = ttk.Frame(page, style="Header.TFrame", padding=(14, 10))
        header.grid(row=0, column=0, sticky="ew")
        header.columnconfigure(2, weight=1)
        ttk.Label(header, text="Trailblazer", style="Title.TLabel").grid(row=0, column=0, padx=(0, 25))
        ttk.Label(header, text="Search:", style="Header.TLabel").grid(row=0, column=1, padx=(0, 6))
        self.search_var = tk.StringVar()
        self.search_var.trace_add("write", lambda *a: self.apply_filters())
        self.search_entry = ttk.Entry(header, textvariable=self.search_var, width=38)
        self.search_entry.grid(row=0, column=2, sticky="w")
        ttk.Button(header, text="Refresh", command=self.load_trails).grid(row=0, column=3, padx=6)

        body = ttk.Frame(page, padding=(10, 8, 10, 0))
        body.grid(row=1, column=0, sticky="nsew")
        body.columnconfigure(0, weight=3)
        body.columnconfigure(1, weight=2)
        body.rowconfigure(0, weight=1)

        left = ttk.Frame(body)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 10))
        left.columnconfigure(0, weight=1)
        left.rowconfigure(2, weight=1)

        filters = ttk.Frame(left)
        filters.grid(row=0, column=0, sticky="ew")
        filters.columnconfigure(0, weight=1)
        filters.columnconfigure(1, weight=1)
        self.type_box = ttk.LabelFrame(filters, text="Type", padding=(8, 2))
        self.type_box.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        self.surface_box = ttk.LabelFrame(filters, text="Surface", padding=(8, 2))
        self.surface_box.grid(row=0, column=1, sticky="nsew", padx=(0, 6))
        ttk.Button(filters, text="Clear filters", command=self.clear_filters).grid(row=0, column=2, sticky="n")

        self.count_label = ttk.Label(left, text="", style="Bold.TLabel")
        self.count_label.grid(row=1, column=0, sticky="w", pady=(8, 2))

        table = ttk.Frame(left)
        table.grid(row=2, column=0, sticky="nsew")
        table.columnconfigure(0, weight=1)
        table.rowconfigure(0, weight=1)
        ids = [c[0] for c in self.COLUMNS]
        self.tree = ttk.Treeview(table, columns=ids, show="headings", selectmode="browse")
        scroll = ttk.Scrollbar(table, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        scroll.grid(row=0, column=1, sticky="ns")
        for col_id, title, width, anchor, minwidth in self.COLUMNS:
            self.tree.heading(col_id, text=title,
                              command=(lambda c=col_id: self.sort_by(c)) if col_id in self.SORTABLE else "")
            self.tree.column(col_id, width=width, minwidth=minwidth, anchor=anchor,
                             stretch=(col_id in ("name", "address")))
        self.tree.tag_configure("odd", background="#f3f7f3")
        self.tree.bind("<<TreeviewSelect>>", self.on_tree_select)
        self.tree.bind("<Button-1>", self.on_tree_click)
        self.tree.bind("<Double-1>", self.on_tree_double_click)
        self.tree.bind("<Button-3>", self.on_tree_right_click)
        self.tree.bind("<Button-2>", self.on_tree_right_click)
        self.tree.bind("<Control-Button-1>", self.on_tree_right_click)

        self.row_menu = tk.Menu(self.root, tearoff=0)
        self.row_menu.add_command(label="View details", command=self.view_selected)
        self.row_menu.add_command(label="Add a comment...", command=self.comment_on_selected)
        self.row_menu.add_command(label="Edit location...", command=self.edit_selected)
        self.row_menu.add_command(label="Delete location...", command=self.delete_selected)
        self.row_menu.add_separator()
        self.row_menu.add_command(label="Open in Google Maps", command=self.open_selected_in_maps)

        self.map = MapPanel(body, self, on_marker_click=self.on_marker_click, numbered=True)
        self.map.frame.grid(row=0, column=1, sticky="nsew")

        bottom = ttk.Frame(page, padding=(12, 8))
        bottom.grid(row=2, column=0, sticky="ew")
        bottom.columnconfigure(0, weight=1)
        info = ttk.Frame(bottom)
        info.grid(row=0, column=0, sticky="w")
        self.selection_label = ttk.Label(info, text="Select a location to see its details here.",
                                         style="Bold.TLabel")
        self.selection_label.grid(row=0, column=0, sticky="w")
        self.status_label = ttk.Label(info, text="", style="Ok.TLabel")
        self.status_label.grid(row=1, column=0, sticky="w")
        buttons = ttk.Frame(bottom)
        buttons.grid(row=0, column=1, sticky="e")
        self.btn_view = ttk.Button(buttons, text="View details", command=self.view_selected)
        self.btn_edit = ttk.Button(buttons, text="Edit", command=self.edit_selected)
        self.btn_delete = ttk.Button(buttons, text="Delete", command=self.delete_selected)
        self.btn_add = ttk.Button(buttons, text="+ Add location", command=self.add_location)
        self.btn_view.grid(row=0, column=0, padx=3)
        self.btn_edit.grid(row=0, column=1, padx=3)
        self.btn_delete.grid(row=0, column=2, padx=3)
        ttk.Separator(buttons, orient="vertical").grid(row=0, column=3, sticky="ns", padx=8)
        self.btn_add.grid(row=0, column=4, padx=3)

    def load_trails(self, select_id=None):
        try:
            rows = self.db.get_all_trails()
            trails = [logic.row_to_trail(r) for r in rows]
        except Exception as err:
            self._db_error("load the locations from the database. Check your .env file and "
                           "internet connection, then press Refresh", err)
            self.set_status("Couldn't reach the database.", error=True)
            return False
        self.trails = trails
        self.by_id = {t["id"]: t for t in trails}
        if select_id is not None and select_id in self.by_id:
            self.selected_id = select_id
        elif self.selected_id not in self.by_id:
            self.selected_id = None
        self._build_filter_boxes()
        self._last_shown_ids = None
        self.apply_filters()
        return True

    def _build_filter_boxes(self):
        for box, store, key in ((self.type_box, self.type_vars, "type"),
                                (self.surface_box, self.surface_vars, "surface")):
            checked = {name for name, var in store.items() if var.get()}
            for child in box.winfo_children():
                child.destroy()
            store.clear()
            for i, value in enumerate(logic.unique_values(self.trails, key)):
                var = tk.BooleanVar(value=(value in checked))
                var.trace_add("write", lambda *a: self.apply_filters())
                store[value] = var
                ttk.Checkbutton(box, text=value, variable=var).grid(row=i // 3, column=i % 3,
                                                                    sticky="w", padx=(0, 8))

    def clear_filters(self):
        for store in (self.type_vars, self.surface_vars):
            for var in store.values():
                var.set(False)
        self.search_var.set("")
        self.apply_filters()

    def apply_filters(self):
        types = [v for v, var in self.type_vars.items() if var.get()]
        surfaces = [v for v, var in self.surface_vars.items() if var.get()]
        shown = logic.filter_trails(self.trails, self.search_var.get(), types, surfaces)
        self.shown = logic.sort_trails(shown, self.sort_key, self.sort_asc)
        if self.selected_id not in {t["id"] for t in self.shown}:
            self.selected_id = None
        self._fill_tree()
        self._update_headings()
        self._update_map()
        self._update_selection_ui()
        total = len(self.trails)
        self.count_label.configure(text="%d of %d locations" % (len(self.shown), total)
                                   if len(self.shown) != total else "%d locations" % total)

    def _fill_tree(self):
        self._syncing = True
        children = self.tree.get_children()
        if children:
            self.tree.delete(*children)
        self.iid_to_id = {}
        for i, t in enumerate(self.shown):
            iid = str(t["id"])
            self.iid_to_id[iid] = t["id"]
            self.tree.insert("", "end", iid=iid, tags=(("odd",) if i % 2 else ()),
                             values=(i + 1, t["name"], t["type"], t["surface"], t["level"] or "-",
                                     logic.format_length(t["length"]), t["address"], "\u22EF"))
        if self.selected_id is not None:
            iid = str(self.selected_id)
            self.tree.selection_set(iid)
            self.tree.see(iid)
        self._syncing = False

    def _update_headings(self):
        for col_id, title, *_ in self.COLUMNS:
            if col_id in self.SORTABLE:
                arrow = ""
                if self.SORTABLE[col_id] == self.sort_key:
                    arrow = " \u25B2" if self.sort_asc else " \u25BC"
                self.tree.heading(col_id, text=title + arrow)

    def _update_map(self):
        points = []
        for i, t in enumerate(self.shown):
            if t["lat"] is not None and t["lon"] is not None:
                points.append({"id": t["id"], "lat": t["lat"], "lon": t["lon"],
                               "label": i + 1 if i < 99 else ""})
        ids = tuple(sorted(p["id"] for p in points))
        refit = ids != self._last_shown_ids
        self._last_shown_ids = ids
        self.map.set_points(points, self.selected_id, fit=refit)

    def sort_by(self, column):
        key = self.SORTABLE[column]
        if self.sort_key == key:
            self.sort_asc = not self.sort_asc
        else:
            self.sort_key, self.sort_asc = key, True
        self.apply_filters()

    def _update_selection_ui(self):
        t = self.selected_trail()
        if t is None:
            self.selection_label.configure(text="Select a location to see its details here.")
            state = ["disabled"]
        else:
            self.selection_label.configure(text="%s   \u2014   %s" % (t["name"], logic.trail_summary(t)))
            state = ["!disabled"]
        for button in (self.btn_view, self.btn_edit, self.btn_delete):
            button.state(state)

    def on_tree_select(self, event=None):
        if self._syncing:
            return
        selection = self.tree.selection()
        self.selected_id = self.iid_to_id.get(selection[0]) if selection else None
        self._update_selection_ui()
        self.map.select(self.selected_id)

    def on_marker_click(self, trail_id):
        self.selected_id = trail_id
        self._syncing = True
        self.tree.selection_set(str(trail_id))
        self.tree.see(str(trail_id))
        self._syncing = False
        self._update_selection_ui()

    def _select_row_at(self, event):
        iid = self.tree.identify_row(event.y)
        if not iid:
            return None
        self.selected_id = self.iid_to_id.get(iid)
        self._syncing = True
        self.tree.selection_set(iid)
        self._syncing = False
        self._update_selection_ui()
        self.map.select(self.selected_id)
        return self.selected_id

    def on_tree_click(self, event):
        if self.tree.identify_region(event.x, event.y) != "cell":
            return None
        if self.tree.identify_column(event.x) != "#%d" % len(self.COLUMNS):
            return None
        if self._select_row_at(event) is None:
            return None
        self._popup_menu(event)
        return "break"

    def on_tree_right_click(self, event):
        if self._select_row_at(event) is not None:
            self._popup_menu(event)
        return "break"

    def on_tree_double_click(self, event):
        if self.tree.identify_region(event.x, event.y) == "cell" and \
                self.tree.identify_column(event.x) != "#%d" % len(self.COLUMNS):
            if self._select_row_at(event) is not None:
                self.view_selected()

    def _popup_menu(self, event):
        try:
            self.row_menu.tk_popup(event.x_root, event.y_root)
        finally:
            self.row_menu.grab_release()

    def view_selected(self):
        if self.selected_id is not None:
            self.show_details(self.selected_id)

    def comment_on_selected(self):
        if self.selected_id is not None:
            self.show_details(self.selected_id, focus_comment=True)

    def edit_selected(self):
        if self.selected_id is not None:
            self.open_form(self.selected_id, return_to="main")

    def delete_selected(self):
        if self.selected_id is not None:
            self.delete_location(self.selected_id)

    def open_selected_in_maps(self):
        t = self.selected_trail()
        if t is not None:
            self._open_maps(t)

    def _open_maps(self, trail, directions=False):
        if trail["lat"] is None or trail["lon"] is None:
            self.dialogs.showinfo("No coordinates", "This location doesn't have map coordinates yet.")
            return
        make_url = map_utils.maps_directions_url if directions else map_utils.maps_search_url
        self.open_url(make_url(trail["lat"], trail["lon"]))

    def add_location(self):
        self.open_form(None, return_to="main")

    def delete_location(self, trail_id):
        t = self.by_id.get(trail_id)
        if t is None:
            return
        sure = self.dialogs.askyesno(
            "Delete location",
            "Delete \"%s\"?\n\nIts comments and map segments will be deleted too.\n"
            "This can't be undone." % t["name"])
        if not sure:
            return
        try:
            self.db.delete_trail(trail_id)
        except Exception as err:
            self._db_error("delete \"%s\"" % t["name"], err)
            return
        if self.selected_id == trail_id:
            self.selected_id = None
        if self.current_id == trail_id:
            self.current_id = None
        self.load_trails()
        self.show_page("main")
        self.set_status("Deleted \"%s\"." % t["name"])

    def _build_details(self, page):
        page.columnconfigure(0, weight=1)
        page.rowconfigure(1, weight=1)

        header = ttk.Frame(page, style="Header.TFrame", padding=(14, 10))
        header.grid(row=0, column=0, sticky="ew")
        header.columnconfigure(1, weight=1)
        ttk.Button(header, text="\u2190 Back to results", command=lambda: self.show_page("main")
                   ).grid(row=0, column=0, padx=(0, 18))
        self.details_title = ttk.Label(header, text="", style="Title.TLabel")
        self.details_title.grid(row=0, column=1, sticky="w")
        ttk.Button(header, text="Edit", command=self.edit_current).grid(row=0, column=2, padx=3)
        ttk.Button(header, text="Delete", command=self.delete_current).grid(row=0, column=3, padx=3)

        body = ttk.Frame(page, padding=12)
        body.grid(row=1, column=0, sticky="nsew")
        body.columnconfigure(0, weight=3)
        body.columnconfigure(1, weight=2)
        body.rowconfigure(0, weight=1)

        left = ttk.Frame(body)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 12))
        left.columnconfigure(0, weight=1)
        left.rowconfigure(2, weight=1)

        info = ttk.Frame(left)
        info.grid(row=0, column=0, sticky="ew")
        info.columnconfigure(1, weight=1)
        self.detail_values = {}
        for i, (key, label) in enumerate((("type", "Type"), ("surface", "Surface"), ("level", "Level"),
                                          ("length", "Length"), ("address", "Trailhead address"),
                                          ("notes", "Amenities / notes"))):
            ttk.Label(info, text=label + ":", style="Bold.TLabel").grid(row=i, column=0, sticky="nw",
                                                                        padx=(0, 10), pady=2)
            value = ttk.Label(info, text="", wraplength=520, justify="left")
            value.grid(row=i, column=1, sticky="w", pady=2)
            self.detail_values[key] = value

        self.comments_header = ttk.Label(left, text="Comments", style="Bold.TLabel")
        self.comments_header.grid(row=1, column=0, sticky="w", pady=(14, 2))
        box = ttk.Frame(left)
        box.grid(row=2, column=0, sticky="nsew")
        box.columnconfigure(0, weight=1)
        box.rowconfigure(0, weight=1)
        self.comments_text = tk.Text(box, height=8, wrap="word", state="disabled", relief="solid",
                                     borderwidth=1, padx=8, pady=6)
        comment_scroll = ttk.Scrollbar(box, orient="vertical", command=self.comments_text.yview)
        self.comments_text.configure(yscrollcommand=comment_scroll.set)
        self.comments_text.grid(row=0, column=0, sticky="nsew")
        comment_scroll.grid(row=0, column=1, sticky="ns")
        self.comments_text.tag_configure("who", font=("TkDefaultFont", 10, "bold"))
        self.comments_text.tag_configure("when", foreground="#5f6368")
        self.comments_text.tag_configure("empty", foreground="#5f6368")

        form = ttk.LabelFrame(left, text="Add a comment", padding=8)
        form.grid(row=3, column=0, sticky="ew", pady=(10, 0))
        form.columnconfigure(1, weight=1)
        ttk.Label(form, text="Your name:").grid(row=0, column=0, sticky="w", pady=2)
        self.comment_name_var = tk.StringVar()
        self.comment_name_entry = ttk.Entry(form, textvariable=self.comment_name_var, width=30)
        self.comment_name_entry.grid(row=0, column=1, sticky="w", pady=2)
        ttk.Label(form, text="Comment:").grid(row=1, column=0, sticky="nw", pady=2)
        self.comment_box = tk.Text(form, height=3, wrap="word", relief="solid", borderwidth=1)
        self.comment_box.grid(row=1, column=1, sticky="ew", pady=2)
        row = ttk.Frame(form)
        row.grid(row=2, column=1, sticky="w", pady=(4, 0))
        ttk.Button(row, text="Post comment", command=self.post_comment).grid(row=0, column=0)
        self.comment_message = ttk.Label(row, text="", style="Ok.TLabel")
        self.comment_message.grid(row=0, column=1, padx=10)

        right = ttk.Frame(body)
        right.grid(row=0, column=1, sticky="nsew")
        right.columnconfigure(0, weight=1)
        right.rowconfigure(0, weight=1)
        self.details_map = MapPanel(right, self, numbered=False)
        self.details_map.frame.grid(row=0, column=0, sticky="nsew")
        links = ttk.Frame(right)
        links.grid(row=1, column=0, sticky="ew", pady=(8, 0))
        ttk.Button(links, text="Open in Google Maps", command=self.open_current_in_maps).grid(row=0, column=0, padx=(0, 6))
        ttk.Button(links, text="Get directions", command=self.directions_to_current).grid(row=0, column=1)

    def show_details(self, trail_id, focus_comment=False):
        t = self.by_id.get(trail_id)
        if t is None:
            return
        self.current_id = trail_id
        self.details_title.configure(text=t["name"])
        values = {"type": t["type"], "surface": t["surface"], "level": t["level"],
                  "length": logic.format_length(t["length"]), "address": t["address"],
                  "notes": t["notes"]}
        for key, label in self.detail_values.items():
            label.configure(text=values[key] or "-")
        self.comment_message.configure(text="")
        self.comment_box.delete("1.0", "end")
        self.load_comments()
        self.show_page("details")
        self.root.update_idletasks()
        if t["lat"] is not None and t["lon"] is not None:
            self.details_map.set_points([{"id": t["id"], "lat": t["lat"], "lon": t["lon"], "label": ""}],
                                        t["id"], fit=True)
        else:
            self.details_map.set_points([], None, fit=True)
        if focus_comment:
            (self.comment_name_entry if not self.comment_name_var.get().strip()
             else self.comment_box).focus_set()

    def load_comments(self):
        try:
            rows = list(self.db.get_comments(self.current_id))
        except Exception as err:
            rows = []
            self._db_error("load the comments", err)
        try:
            rows.sort(key=lambda r: r[2], reverse=True)
        except TypeError:
            pass
        self.comments_header.configure(text="Comments (%d)" % len(rows))
        widget = self.comments_text
        widget.configure(state="normal")
        widget.delete("1.0", "end")
        if not rows:
            widget.insert("end", "No comments yet. Be the first to share how this place is!", "empty")
        for comment, name, when in rows:
            when_text = when.strftime("%b %d, %Y") if hasattr(when, "strftime") else str(when or "")
            widget.insert("end", "%s" % name, "who")
            widget.insert("end", "   %s\n" % when_text, "when")
            widget.insert("end", "%s\n\n" % comment)
        widget.configure(state="disabled")

    def post_comment(self):
        if self.current_id is None:
            return
        if self.comment_limits is None:
            try:
                self.comment_limits = self.db.get_comment_limits()
            except Exception:
                self.comment_limits = {}
        name, text, error = logic.validate_comment(
            self.comment_name_var.get(), self.comment_box.get("1.0", "end"),
            self.comment_limits.get("name"), self.comment_limits.get("comment"))
        if error:
            self.comment_message.configure(text=error, style="Error.TLabel")
            return
        try:
            self.db.add_comment(self.current_id, text, name)
        except Exception as err:
            self._db_error("post your comment", err)
            return
        self.comment_box.delete("1.0", "end")
        self.load_comments()
        self.comment_message.configure(text="Comment posted. Thanks!", style="Ok.TLabel")

    def current_trail(self):
        return self.by_id.get(self.current_id)

    def edit_current(self):
        if self.current_id is not None:
            self.open_form(self.current_id, return_to="details")

    def delete_current(self):
        if self.current_id is not None:
            self.delete_location(self.current_id)

    def open_current_in_maps(self):
        t = self.current_trail()
        if t is not None:
            self._open_maps(t)

    def directions_to_current(self):
        t = self.current_trail()
        if t is not None:
            self._open_maps(t, directions=True)

    FORM_FIELDS = (("name", "Name *"), ("type", "Type *"), ("surface", "Surface *"),
                   ("level", "Level (difficulty)"), ("length", "Length (%s)" % logic.LENGTH_UNIT),
                   ("address", "Trailhead address *"))

    def _build_form(self, page):
        page.columnconfigure(0, weight=1)
        page.rowconfigure(1, weight=1)
        header = ttk.Frame(page, style="Header.TFrame", padding=(14, 10))
        header.grid(row=0, column=0, sticky="ew")
        self.form_title = ttk.Label(header, text="Add location", style="Title.TLabel")
        self.form_title.grid(row=0, column=0)

        body = ttk.Frame(page, padding=(30, 16))
        body.grid(row=1, column=0, sticky="nsew")
        body.columnconfigure(1, weight=1)
        self.form_vars = {}
        self.form_errors = {}
        self.form_hints = {}
        row = 0
        for key, label in self.FORM_FIELDS:
            ttk.Label(body, text=label + ":").grid(row=row, column=0, sticky="e", padx=(0, 10), pady=(6, 0))
            var = tk.StringVar()
            self.form_vars[key] = var
            if key == "address":
                line = ttk.Frame(body)
                line.grid(row=row, column=1, sticky="ew", pady=(6, 0))
                line.columnconfigure(0, weight=1)
                ttk.Entry(line, textvariable=var).grid(row=0, column=0, sticky="ew")
                ttk.Button(line, text="Find on map", command=self.find_on_map).grid(row=0, column=1, padx=(8, 0))
            else:
                ttk.Entry(body, textvariable=var, width=60).grid(row=row, column=1, sticky="w", pady=(6, 0))
            hint = ttk.Label(body, text="", style="Hint.TLabel")
            hint.grid(row=row + 1, column=1, sticky="w")
            self.form_hints[key] = hint
            error = ttk.Label(body, text="", style="Error.TLabel")
            error.grid(row=row + 1, column=2, sticky="w", padx=10)
            self.form_errors[key] = error
            row += 2

        ttk.Label(body, text="Trailhead coordinates *:").grid(row=row, column=0, sticky="e", padx=(0, 10), pady=(6, 0))
        coords = ttk.Frame(body)
        coords.grid(row=row, column=1, sticky="w", pady=(6, 0))
        self.form_vars["lat"] = tk.StringVar()
        self.form_vars["lon"] = tk.StringVar()
        ttk.Label(coords, text="Lat").grid(row=0, column=0)
        ttk.Entry(coords, textvariable=self.form_vars["lat"], width=14).grid(row=0, column=1, padx=(4, 12))
        ttk.Label(coords, text="Lon").grid(row=0, column=2)
        ttk.Entry(coords, textvariable=self.form_vars["lon"], width=14).grid(row=0, column=3, padx=4)
        self.form_hints["coords"] = ttk.Label(body, text="Filled in by \"Find on map\" (or typed in).",
                                              style="Hint.TLabel")
        self.form_hints["coords"].grid(row=row + 1, column=1, sticky="w")
        self.form_errors["lat"] = ttk.Label(body, text="", style="Error.TLabel")
        self.form_errors["lat"].grid(row=row + 1, column=2, sticky="w", padx=10)
        self.form_errors["lon"] = ttk.Label(body, text="", style="Error.TLabel")
        self.form_errors["lon"].grid(row=row + 2, column=2, sticky="w", padx=10)
        row += 3

        ttk.Label(body, text="Amenities *:").grid(row=row, column=0, sticky="ne", padx=(0, 10), pady=(6, 0))
        self.notes_box = tk.Text(body, height=3, width=60, wrap="word", relief="solid", borderwidth=1)
        self.notes_box.grid(row=row, column=1, sticky="w", pady=(6, 0))
        ttk.Label(body, text="e.g. Restrooms, parking, drinking water, picnic shelter, dog friendly",
                  style="Hint.TLabel").grid(row=row + 1, column=1, sticky="w")
        self.form_errors["notes"] = ttk.Label(body, text="", style="Error.TLabel")
        self.form_errors["notes"].grid(row=row + 1, column=2, sticky="w", padx=10)
        row += 2

        actions = ttk.Frame(body)
        actions.grid(row=row, column=1, sticky="w", pady=(18, 0))
        ttk.Button(actions, text="Save", command=self.save_form).grid(row=0, column=0, padx=(0, 8))
        ttk.Button(actions, text="Cancel", command=self.cancel_form).grid(row=0, column=1)
        self.form_message = ttk.Label(actions, text="", style="Error.TLabel")
        self.form_message.grid(row=0, column=2, padx=12)

    def open_form(self, trail_id, return_to="main"):
        self.form_mode = "add" if trail_id is None else "edit"
        self.form_trail_id = trail_id
        self.form_return = return_to
        self._load_schema()
        for key, var in self.form_vars.items():
            var.set("")
        self.notes_box.delete("1.0", "end")
        for label in list(self.form_errors.values()) + [self.form_message]:
            label.configure(text="")
        if trail_id is None:
            self.form_title.configure(text="Add location")
        else:
            t = self.by_id[trail_id]
            self.form_title.configure(text="Edit location")
            for key in ("name", "type", "surface", "level", "address"):
                self.form_vars[key].set(t[key])
            self.form_vars["length"].set("" if t["length"] is None else ("%g" % t["length"]))
            self.form_vars["lat"].set("" if t["lat"] is None else ("%.6f" % t["lat"]))
            self.form_vars["lon"].set("" if t["lon"] is None else ("%.6f" % t["lon"]))
            self.notes_box.insert("1.0", t["notes"])
        for key in ("type", "surface", "level"):
            allowed = (self.schema or {}).get("enums", {}).get(key)
            known = logic.unique_values(self.trails, key)
            if allowed:
                self.form_hints[key].configure(text="Allowed: " + ", ".join(allowed))
            elif known:
                self.form_hints[key].configure(text="Already used: " + ", ".join(known))
            else:
                self.form_hints[key].configure(text="")
        self.show_page("form")

    def _load_schema(self):
        if self.schema is None:
            try:
                self.schema = self.db.get_trail_schema()
            except Exception:
                self.schema = {}

    def _read_form(self):
        values = {key: var.get() for key, var in self.form_vars.items()}
        values["notes"] = self.notes_box.get("1.0", "end")
        return values

    def find_on_map(self):
        address = self.form_vars["address"].get()
        try:
            lat, lon, formatted = self.geocode(address)
        except map_utils.GeocodeError as err:
            self.form_message.configure(text=str(err), style="Error.TLabel")
            return False
        self.form_vars["lat"].set("%.6f" % lat)
        self.form_vars["lon"].set("%.6f" % lon)
        self.form_hints["coords"].configure(text="Found: " + formatted)
        self.form_message.configure(text="")
        for key in ("lat", "lon"):
            self.form_errors[key].configure(text="")
        return True

    def save_form(self):
        values = self._read_form()
        if not values["lat"].strip() and not values["lon"].strip() and values["address"].strip():
            if self.find_on_map():
                values = self._read_form()
        schema = self.schema or {}
        known = {k: logic.unique_values(self.trails, k) for k in ("type", "surface", "level")}
        clean, errors = logic.validate_trail_form(values, known, schema.get("enums"), schema.get("max_len"))
        for key, label in self.form_errors.items():
            label.configure(text=errors.get(key, ""))
        if errors:
            self.form_message.configure(text="Please fix the highlighted fields.", style="Error.TLabel")
            return False

        try:
            if self.form_mode == "add":
                new_id = self.db.add_trail(clean)
                message = "Added \"%s\"." % clean["name"]
            else:
                self.db.update_trail(self.form_trail_id, clean)
                new_id = self.form_trail_id
                message = "Saved changes to \"%s\"." % clean["name"]
        except Exception as err:
            self._db_error("save the location", err)
            return False

        self.load_trails(select_id=new_id)
        if self.form_return == "details" and self.form_mode == "edit":
            self.show_details(new_id)
        else:
            self.show_page("main")
        self.set_status(message)
        return True

    def cancel_form(self):
        if self.form_return == "details" and self.current_id in self.by_id:
            self.show_page("details")
        else:
            self.show_page("main")


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    os.chdir(here)
    import sys
    if here not in sys.path:
        sys.path.insert(0, here)
    try:
        from dotenv import load_dotenv
        load_dotenv(os.path.join(here, ".env"))
    except ImportError:
        pass
    root = tk.Tk()
    try:
        db = Database()
    except Exception as err:
        messagebox.showerror("Trailblazer", "Couldn't start the database layer:\n%s\n\n"
                             "Did you run: pip install -r requirements.txt ?" % err)
        return
    TrailblazerApp(root, db)
    root.mainloop()


if __name__ == "__main__":
    main()
