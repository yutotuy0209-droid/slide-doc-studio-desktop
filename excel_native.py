"""Pick an explicit sheet range; never edit or evaluate the workbook."""
import csv
from pathlib import Path
import re
import zipfile
import tkinter as tk
from tkinter import filedialog, ttk
from tkinter.scrolledtext import ScrolledText

MIB = 1024 * 1024
CELL = re.compile(r"[A-Za-z]{1,3}[1-9][0-9]{0,5}(?::[A-Za-z]{1,3}[1-9][0-9]{0,5})?\Z")


def _checked(path):
    source = Path(path)
    if source.suffix.lower() != ".xlsx" or not source.is_file() or source.stat().st_size > 12*MIB:
        raise ValueError(".xlsx（12 MiB以内）を選んでください。")
    with zipfile.ZipFile(source) as archive:
        entries = archive.infolist()
        if len(entries) > 2500 or sum(z.file_size for z in entries) > 48*MIB:
            raise ValueError("展開後の表が大きすぎます。")
        for entry in entries:
            if entry.filename.lower().endswith((".xml", ".rels")):
                with archive.open(entry) as stream:
                    part = stream.read(entry.file_size + 1).upper().replace(b'\x00', b'')
                    if b'<!DOCTYPE' in part or b'<!ENTITY' in part:
                        raise ValueError("このExcel XML形式には対応していません。")
    return source


def open_book(path):
    from openpyxl import load_workbook
    return load_workbook(_checked(path), read_only=True, data_only=True, keep_links=False)


def get_range(book, sheet, selection):
    from openpyxl.utils.cell import range_boundaries
    if not CELL.fullmatch(selection.strip()):
        raise ValueError("範囲は A1:F20 のように指定してください。")
    c,r,c2,r2 = range_boundaries(selection.strip().upper())
    if c2 < c or r2 < r or c2 > 16384 or r2 > 100000 or c2-c+1 > 40 or r2-r+1 > 200:
        raise ValueError("範囲は最大200行×40列、行番号は100000までです。")
    source=book[sheet]
    rows=[]
    for row in source.iter_rows(min_row=r,max_row=r2,min_col=c,max_col=c2,values_only=True):
        rows.append(list(row))
    return rows + [[None]*(c2-c+1) for _ in range(r2-r+1-len(rows))]


def to_tsv(rows):
    from io import StringIO
    buff=StringIO(newline="")
    csv.writer(buff,delimiter="\t",lineterminator="\n").writerows(rows)
    return buff.getvalue()


def to_markdown(rows):
    def val(value):
        if value is None: return ""
        text = re.sub(r"[\r\n]+"," ",str(value))
        for before,after in [("&","&amp;"),("<","&lt;"),(">","&gt;"),("|","&#124;")]:
            text=text.replace(before,after)
        return text
    if not rows:
        return ""
    lines=["| "+" | ".join(val(x) for x in row)+" |" for row in rows]
    lines.insert(1,"| "+" | ".join("---" for _ in rows[0])+" |")
    return "\n".join(lines)+"\n"


class ExcelPanel(ttk.Frame):
    def __init__(self, master):
        super().__init__(master,padding=10)
        self.book=None
        self.rows=None
        bar=ttk.Frame(self)
        bar.pack(fill="x")
        self.sheet=tk.StringVar()
        self.pick=tk.StringVar(value="A1:F20")
        self.status=tk.StringVar(value="Excelは読み取りのみ。数式は保存済みの値だけを読み、再計算しません。")
        for text,command in [("Excelを開く…",self.load),("範囲を抽出",self.extract)]:
            ttk.Button(bar,text=text,command=command).pack(side="left",padx=4)
        self.sheets=ttk.Combobox(bar,textvariable=self.sheet,state="readonly",width=20)
        self.sheets.pack(side="left",padx=4)
        ttk.Entry(bar,textvariable=self.pick,width=14).pack(side="left",padx=4)
        self.view=ScrolledText(self,wrap="none",height=12)
        self.view.pack(fill="both",expand=True,pady=6)
        self.view.configure(state="disabled")
        buttons=ttk.Frame(self)
        buttons.pack(fill="x")
        ttk.Button(buttons,text="Markdownをコピー",command=lambda:self.copy(True)).pack(side="left",padx=4)
        ttk.Button(buttons,text="TSVをコピー",command=lambda:self.copy(False)).pack(side="left",padx=4)
        ttk.Label(self,textvariable=self.status,wraplength=650).pack(anchor="w",pady=6)

    def load(self):
        path=filedialog.askopenfilename(parent=self,filetypes=[("Excel workbook","*.xlsx")])
        if not path:
            return
        try:
            book=open_book(path)
            if self.book: self.book.close()
            self.book=book
            self.sheets.configure(values=book.sheetnames)
            self.sheets.current(0)
            self.status.set("シートを選んで範囲を抽出してください。")
            self.extract()
        except Exception as error:
            self.status.set(f"Excelを開けませんでした: {error}")

    def extract(self):
        self.rows=None
        self.view.configure(state="normal")
        self.view.delete("1.0","end")
        try:
            if not self.book:
                raise ValueError("先にExcelを開いてください。")
            self.rows=get_range(self.book,self.sheet.get(),self.pick.get())
            draft=to_tsv(self.rows)
            if len(draft.encode("utf-8")) > MIB:
                self.rows=None
                raise ValueError("抽出範囲が1 MiBを超えています。範囲を小さくしてください。")
            self.view.insert("1.0",draft)
            self.status.set(f"{len(self.rows)}行 × {len(self.rows[0])}列。未計算の数式は空欄です。")
        except Exception as error:
            self.status.set(str(error))
        finally:
            self.view.configure(state="disabled")

    def copy(self, markdown):
        if self.rows is None:
            self.status.set("先に範囲を抽出してください。")
            return
        self.clipboard_clear()
        self.clipboard_append(to_markdown(self.rows) if markdown else to_tsv(self.rows))
        self.status.set("抽出した範囲をコピーしました。元のExcelは変更していません。")
