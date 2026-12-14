"""Native editor UI for the schema-v1 PowerPoint converter."""
import base64
import io
import os
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from tkinter.scrolledtext import ScrolledText
from uuid import uuid4

from office import export_pptx, new_project, new_text, read_docx, read_project, save_project


class EditorPanel(ttk.Frame):
    def __init__(self, master):
        super().__init__(master, padding=8)
        root = Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".local" / "share")
        self.state = root / "SlideDocStudioDesktop" / "workspace.json.gz"
        self.status = tk.StringVar(value="端末内の作業領域")
        try:
            self.project = read_project(self.state) if self.state.exists() else new_project()
        except (ValueError, OSError):
            self.status.set("前回の保存を開けません。上書きを避けるため、自動保存先を分けました。")
            self.state = self.state.with_name("recovered-workspace.json.gz")
            self.project = new_project()
        self.slide = self.element = self.doc_index = 0
        self.timer = self.animation = None
        self.drawing = None
        self.busy = False
        bar = ttk.Frame(self)
        bar.pack(fill="x")
        for label, command in (("開く…", self.open), ("バックアップ…", self.backup),
                               ("PPTX出力…", self.output), ("＋スライド", self.add_slide),
                               ("＋画像／GIF", self.add_gif), ("＋テキスト", self.add_text)):
            ttk.Button(bar, text=label, command=command).pack(side="left", padx=2)
        self.preset = tk.StringVar()
        selector = ttk.Combobox(bar, values=("4:3", "16:9"), textvariable=self.preset, width=6, state="readonly")
        selector.pack(side="right")
        selector.bind("<<ComboboxSelected>>", self.resize)
        columns = ttk.Panedwindow(self, orient="horizontal")
        columns.pack(fill="both", expand=True, pady=6)
        left = ttk.Frame(columns, padding=3)
        center = ttk.Frame(columns, padding=3)
        right = ttk.Frame(columns, padding=3)
        columns.add(left, weight=0)
        columns.add(center, weight=3)
        columns.add(right, weight=2)
        ttk.Label(left, text="スライド").pack(anchor="w")
        self.slides = tk.Listbox(left, width=12, exportselection=False)
        self.slides.pack(fill="both", expand=True)
        self.slides.bind("<<ListboxSelect>>", self.slide_chosen)
        self.canvas = tk.Canvas(center, background="#e7edeb", highlightthickness=0, height=260)
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<Configure>", lambda _: self.draw())
        self.items = ttk.Combobox(center, state="readonly")
        self.items.pack(fill="x", pady=(6, 0))
        self.items.bind("<<ComboboxSelected>>", self.item_chosen)
        self.text = ScrolledText(center, height=4, width=30, wrap="word")
        self.text.pack(fill="x")
        self.text.bind("<<Modified>>", self.edit)
        ttk.Label(right, text="文書・メモ").pack(anchor="w")
        ttk.Button(right, text="Word本文を取り込む…", command=self.word).pack(anchor="w")
        self.docs = ttk.Combobox(right, state="readonly")
        self.docs.pack(fill="x", pady=4)
        self.docs.bind("<<ComboboxSelected>>", self.doc_chosen)
        self.notes = ScrolledText(right, width=24, height=8, wrap="word")
        self.notes.pack(fill="both", expand=True)
        self.notes.bind("<<Modified>>", self.edit)
        ttk.Label(self, textvariable=self.status, wraplength=700).pack(anchor="w")
        self.refresh()

    def elements(self):
        return self.project["deck"]["slides"][self.slide]["elements"]

    def selected(self):
        return self.elements()[self.element] if self.element < len(self.elements()) else None

    def change(self):
        if self.timer is not None:
            self.after_cancel(self.timer)
        self.timer = self.after(400, self.flush)

    def flush(self):
        if self.timer is not None:
            self.after_cancel(self.timer)
            self.timer = None
        try:
            save_project(self.project, self.state)
        except (ValueError, OSError) as error:
            self.status.set(f"自動保存できませんでした: {error}")
            return False
        return True

    def set_box(self, widget, text, enabled=True):
        widget.configure(state="normal")
        widget.delete("1.0", "end")
        widget.insert("1.0", text)
        widget.edit_modified(False)
        if not enabled:
            widget.configure(state="disabled")

    def refresh(self):
        self.busy = True
        self.slides.delete(0, "end")
        for i, _ in enumerate(self.project["deck"]["slides"], 1):
            self.slides.insert("end", f"{i:02d}")
        self.slides.selection_set(self.slide)
        values = [f"{i + 1}: {e.get('name', 'テキスト')}" for i, e in enumerate(self.elements())]
        self.items.configure(values=values)
        self.items.current(self.element) if values else self.items.set("")
        obj = self.selected()
        self.set_box(self.text, (obj or {}).get("text", ""), bool(obj and obj["type"] == "text"))
        docs = self.project["documents"]
        self.docs.configure(values=[d["title"] for d in docs])
        self.docs.current(self.doc_index) if docs else self.docs.set("")
        self.set_box(self.notes, docs[self.doc_index]["text"] if docs else "", bool(docs))
        w, h = self.project["deck"]["sizePt"]
        self.preset.set("4:3" if w*3 == h*4 else "16:9" if w*9 == h*16 else f"{w}×{h}")
        self.busy = False
        self.draw()

    def edit(self, event):
        field = event.widget
        if not field.edit_modified():
            return
        field.edit_modified(False)
        if self.busy:
            return
        value = field.get("1.0", "end-1c")
        if field == self.text and self.selected() and self.selected()["type"] == "text":
            self.selected()["text"] = value
            self.draw()
        elif field == self.notes and self.project["documents"]:
            self.project["documents"][self.doc_index]["text"] = value
        self.change()

    def slide_chosen(self, _):
        if not self.busy and self.slides.curselection() and self.slide != self.slides.curselection()[0]:
            self.slide, self.element = self.slides.curselection()[0], 0
            self.refresh()

    def item_chosen(self, _):
        if self.items.current() >= 0:
            self.element = self.items.current()
            self.refresh()

    def doc_chosen(self, _):
        if self.docs.current() >= 0:
            self.doc_index = self.docs.current()
            self.refresh()

    def draw(self):
        if self.animation is not None:
            self.after_cancel(self.animation)
            self.animation = None
        self.canvas.delete("all")
        w, h = self.project["deck"]["sizePt"]
        scale = max(.01, min((self.canvas.winfo_width()-12)/w, (self.canvas.winfo_height()-12)/h))
        x0 = (self.canvas.winfo_width()-w*scale)/2
        y0 = (self.canvas.winfo_height()-h*scale)/2
        self.canvas.create_rectangle(x0, y0, x0+w*scale, y0+h*scale, fill="white", outline="#ccd8d4")
        self.drawing = []
        images = []
        for item in self.elements():
            x, y, bw, bh = item["rectPt"]
            xx, yy = x0+x*scale, y0+y*scale
            if item["type"] == "text":
                font = item["font"]
                self.canvas.create_text(xx, yy, text=item["text"], anchor="nw", width=bw*scale,
                                        font=(font["family"], max(7, int(font["sizePt"]*scale))))
            else:
                try:
                    from PIL import Image
                    gif = Image.open(io.BytesIO(base64.b64decode(item["data"])))
                    wid, hei = max(1,int(bw*scale)), max(1,int(bh*scale))
                    location = self.canvas.create_image(xx+wid/2, yy+hei/2)
                    images.append((gif,wid,hei,location))
                except (ImportError, OSError, ValueError):
                    self.canvas.create_text(xx, yy, text="画像", anchor="nw")
        if images:
            def frame():
                from PIL import ImageTk
                self.drawing = []
                delays = []
                for gif, wid, hei, location in images:
                    bitmap = gif.convert("RGBA")
                    bitmap.thumbnail((wid,hei))
                    picture = ImageTk.PhotoImage(bitmap)
                    self.canvas.itemconfigure(location, image=picture)
                    self.drawing.append(picture)
                    delays.append(max(40,gif.info.get("duration",100)))
                    try:
                        gif.seek(gif.tell()+1)
                    except EOFError:
                        gif.seek(0)
                if any(getattr(g, "is_animated", False) for g, *_ in images):
                    self.animation = self.after(min(delays), frame)
            frame()

    def resize(self, _):
        w, h = self.project["deck"]["sizePt"]
        nw, nh = (960,540) if self.preset.get() == "16:9" else (720,540)
        k = min(nw/w, nh/h)
        for slide in self.project["deck"]["slides"]:
            for e in slide["elements"]:
                x,y,ew,eh=e["rectPt"]
                e["rectPt"]=[(nw-w*k)/2+x*k,(nh-h*k)/2+y*k,ew*k,eh*k]
                if e["type"]=="text":
                    e["font"]["sizePt"] = max(6, min(200, e["font"]["sizePt"]*k))
        self.project["deck"]["sizePt"] = [nw, nh]
        self.refresh()
        self.change()

    def add_slide(self):
        if len(self.project["deck"]["slides"]) >= 200:
            self.status.set("スライドの上限は200枚です。")
            return
        self.project["deck"]["slides"].append({"id":uuid4().hex,
          "elements":[new_text(self.project["deck"]["sizePt"])]})
        self.slide, self.element = len(self.project["deck"]["slides"])-1, 0
        self.refresh()
        self.change()

    def add_text(self):
        if len(self.elements()) >= 250:
            self.status.set("要素数の上限です。")
            return
        self.elements().append(new_text(self.project["deck"]["sizePt"]))
        self.element = len(self.elements())-1
        self.refresh()
        self.change()

    def add_gif(self):
        path = filedialog.askopenfilename(parent=self, filetypes=[("画像","*.gif *.png *.jpg *.jpeg")])
        if not path:
            return
        try:
            from office import validate
            source = Path(path)
            kind = "gif" if source.suffix.lower() == ".gif" else "image"
            if source.stat().st_size > (1024 if kind == "gif" else 2048)*1024:
                raise ValueError("GIFは1 MiB、PNG/JPEGは2 MiB以内です。")
            w,h=self.project["deck"]["sizePt"]
            item={"id":uuid4().hex,"type":kind,"name":source.name,
                  "data":base64.b64encode(source.read_bytes()).decode("ascii"),
                  "rectPt":[w*.1,h*.35,w*.8,h*.55]}
            self.elements().append(item)
            try:
                validate(self.project)
            except (ValueError, OSError):
                self.elements().pop()
                raise
            self.element=len(self.elements())-1
            self.refresh()
            self.change()
        except (ValueError, OSError, ImportError) as error:
            self.status.set(str(error))

    def word(self):
        path=filedialog.askopenfilename(parent=self,filetypes=[("Word","*.docx")])
        if path:
            try:
                text = read_docx(path)
                self.project["documents"].append({"id":uuid4().hex,"title":Path(path).name,"text":text,"format":"markdown"})
                self.doc_index=len(self.project["documents"])-1
                self.refresh()
                self.change()
            except (ValueError, OSError, ImportError) as error:
                self.status.set(str(error))

    def open(self):
        path=filedialog.askopenfilename(parent=self,filetypes=[("Studio project","*.json *.json.gz")])
        if path:
            try:
                p=read_project(path)
                if not self.flush():
                    return
                self.project=p
                self.slide=self.element=self.doc_index=0
                self.refresh()
                self.change()
            except (ValueError, OSError) as error:
                self.status.set(str(error))

    def backup(self):
        path=filedialog.asksaveasfilename(parent=self,initialfile="studio.json.gz",
                                          defaultextension=".json.gz",filetypes=[("Gzip","*.json.gz"),("JSON","*.json")])
        if path:
            try:
                save_project(self.project,path)
                self.status.set("バックアップを保存しました。")
            except (ValueError, OSError) as error:
                self.status.set(str(error))

    def output(self):
        path=filedialog.asksaveasfilename(parent=self,defaultextension=".pptx",filetypes=[("PowerPoint","*.pptx")])
        if path:
            try:
                export_pptx(self.project,path)
                self.status.set("PowerPointを書き出しました。")
            except (ValueError, OSError, ImportError) as error:
                messagebox.showerror("PPTXを保存できません",str(error),parent=self)
