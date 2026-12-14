"""Offline before/after measurements. Tokens are user-supplied, never estimated."""
import json
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from tkinter.scrolledtext import ScrolledText

MAX_FILE = 5 * 1024 * 1024
EXAMPLE = {"slides": [
    {"title": "季節の観測", "days": [1, 2, 3], "unit": "°C", "values": [18, 21, 23]},
    {"title": "まとめ", "note": "3日目は初日より5 °C高い。"},
]}


def sample_texts():
    return (json.dumps(EXAMPLE, ensure_ascii=False, indent=2),
            json.dumps(EXAMPLE, ensure_ascii=False, separators=(",", ":")))


def read_utf8(path):
    with Path(path).open("rb") as source:
        data = source.read(MAX_FILE + 1)
    if len(data) > MAX_FILE:
        raise ValueError("ファイルは5 MiBまでです。")
    if b"\x00" in data:
        raise ValueError("テキストファイルを選んでください。")
    try:
        return data.decode("utf-8")  # Count BOM and CRLF exactly as stored.
    except UnicodeDecodeError as exc:
        raise ValueError("UTF-8で保存したテキストを選んでください。") from exc


def token_number(value):
    raw = str(value).strip()
    if not raw:
        return None
    if not raw.isdecimal() or len(raw) > 15:
        raise ValueError("トークン数は15桁以内の非負整数で入力してください。")
    return int(raw)


def delta(before, after):
    if before is None or after is None:
        return None
    saved = before - after
    return {"before": before, "after": after, "saved": saved,
            "percentSaved": round(100 * saved / before, 1) if before else None}


def compare(before, after, before_tokens="", after_tokens=""):
    return {
        "bytes": delta(len(before.encode("utf-8")), len(after.encode("utf-8"))),
        "chars": delta(len(before), len(after)),
        "tokens": delta(token_number(before_tokens), token_number(after_tokens)),
    }


def describe(row):
    if row is None:
        return "両方の実測値を入力"
    saved, percent = row["saved"], row["percentSaved"]
    counts = f"{row['before']:,} → {row['after']:,}"
    if saved == 0:
        return counts + "　変化なし"
    rate = "率なし" if percent is None else f"{abs(percent):.1f}%"
    direction = "削減" if saved > 0 else "増加"
    return f"{counts}　{abs(saved):,} {direction}（{rate}）"


class ContextPanel(ttk.Frame):
    """Drop-in notebook tab. No network, persistent storage or background tasks."""

    def __init__(self, master, **kwargs):
        kwargs.setdefault("padding", 12)
        super().__init__(master, **kwargs)
        self.raw = ["", ""]
        self.ready = [False, False]
        self.editors, self.tokens, self.sources, self.results = [], [], [], {}
        self.columnconfigure((0, 1), weight=1, uniform="side")
        self.rowconfigure(1, weight=1)
        actions = ttk.Frame(self)
        actions.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 8))
        for caption, command in [("サンプル", self.sample), ("クリア", self.clear),
                                 ("結果を保存", self.save)]:
            ttk.Button(actions, text=caption, command=command).pack(side="left", padx=2)
        for i, title in enumerate(("元の文章", "比較後")):
            self._side(i, title)
        results = ttk.Frame(self)
        results.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(10, 4))
        results.columnconfigure(1, weight=1)
        for i, (key, name) in enumerate([("bytes", "UTF-8 バイト"), ("chars", "文字数"),
                                         ("tokens", "入力トークン")]):
            ttk.Label(results, text=name).grid(row=i, column=0, sticky="w", padx=(0, 14))
            label = ttk.Label(results, width=1)
            label.grid(row=i, column=1, sticky="ew", pady=2)
            self.results[key] = label
        note = ttk.Label(self, text="文字はUnicodeコードポイント単位。ファイルはBOM・改行込み、編集後はLF。"
                         "トークン数は推定せず、同じモデル・同じ範囲で測った値を比較します。"
                         "保存するのは数値のみです。", wraplength=480, justify="left")
        note.grid(row=3, column=0, columnspan=2, sticky="ew")
        note.bind("<Configure>", lambda e: note.configure(wraplength=max(150, e.width - 2)))
        self.refresh()

    def _side(self, i, title):
        pane = ttk.LabelFrame(self, text=title, padding=7)
        pane.grid(row=1, column=i, sticky="nsew", padx=(0, 4) if not i else (4, 0))
        pane.columnconfigure(0, weight=1)
        pane.rowconfigure(1, weight=1)
        source = ttk.Label(pane, text="UTF-8 ・ 5 MiBまで", width=1)
        source.grid(row=0, column=0, sticky="ew")
        self.sources.append(source)
        ttk.Button(pane, text="開く…", width=7, command=lambda: self.open_file(i)).grid(row=0, column=1)
        editor = ScrolledText(pane, width=12, height=7, wrap="char", padx=6, pady=5, undo=True, maxundo=50)
        editor.grid(row=1, column=0, columnspan=2, sticky="nsew", pady=6)
        editor.bind("<<Modified>>", lambda _event: self._modified(i))
        self.editors.append(editor)
        ttk.Label(pane, text="実測トークン（任意）").grid(row=2, column=0, sticky="w")
        value = tk.StringVar(master=self)
        ttk.Entry(pane, textvariable=value, width=10).grid(row=2, column=1, sticky="ew")
        self.tokens.append(value)
        value.trace_add("write", lambda *_: self.refresh())

    def _modified(self, i):
        editor = self.editors[i]
        if editor.edit_modified():
            editor.edit_modified(False)
            self.raw[i] = editor.get("1.0", "end-1c").replace("\r\n", "\n").replace("\r", "\n")
            self.ready[i] = True
            self.sources[i].configure(text="手入力 ・ LF")
            self.tokens[i].set("")

    def set_text(self, i, text, source="手入力", ready=True):
        editor = self.editors[i]
        editor.configure(state="normal")
        editor.delete("1.0", "end")
        preview = len(text) > 65536
        editor.insert("1.0", text[:4096] if preview else text)
        editor.edit_reset()
        editor.edit_modified(False)
        if preview:
            editor.configure(state="disabled")
            source = "先頭のみ表示・全文計測"
        self.raw[i], self.ready[i] = text, ready
        self.sources[i].configure(text=source)
        self.tokens[i].set("")

    def refresh(self):
        try:
            report = compare(*self.raw, *(v.get() for v in self.tokens))
            error = ""
        except ValueError as exc:
            report, error = compare(*self.raw), str(exc)
        for key, label in self.results.items():
            if key != "tokens" and not all(self.ready):
                report[key] = None
                text = "両方の本文を入力"
            else:
                text = (error if key == "tokens" else "") or describe(report[key])
            label.configure(text=text)
        return None if error else report

    def open_file(self, i):
        path = filedialog.askopenfilename(parent=self, title="UTF-8テキストを開く")
        if path:
            try:
                self.set_text(i, read_utf8(path), Path(path).name)
            except (OSError, ValueError) as exc:
                messagebox.showerror("読み込み失敗", str(exc), parent=self)

    def _confirm(self):
        return not (any(self.raw) or any(v.get() for v in self.tokens)) or messagebox.askyesno(
            "入力の変更", "両方の入力を置き換えますか？", parent=self)

    def sample(self):
        if self._confirm():
            for i, text in enumerate(sample_texts()):
                self.set_text(i, text, ("サンプル ・ 整形済み", "サンプル ・ 空白除去")[i])

    def clear(self):
        if self._confirm():
            for i in range(2):
                self.set_text(i, "", "UTF-8 ・ 5 MiBまで", False)

    def save(self):
        report = self.refresh()
        if not report or not any(report.values()):
            messagebox.showinfo("比較結果", "本文または実測値を両方正しく入力してください。", parent=self)
            return
        path = filedialog.asksaveasfilename(parent=self, defaultextension=".json",
                                            initialfile="context-comparison.json")
        if path:
            try:
                Path(path).write_text(json.dumps(report, indent=2), encoding="utf-8")
            except OSError as exc:
                messagebox.showerror("保存失敗", str(exc), parent=self)
