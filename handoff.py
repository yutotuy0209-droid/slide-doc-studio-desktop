"""Local, editable agent handoff notes. No files are read or written automatically."""

from pathlib import Path
import tkinter as tk
from tkinter import filedialog, ttk
from tkinter.scrolledtext import ScrolledText


FIELDS = {
    "goal": "目的",
    "decisions": "決定事項",
    "files": "関連ファイル",
    "checks": "検証結果",
    "next": "次の作業",
}
EXAMPLE = {
    "goal": "長いファイル名でも一覧が画面内に収まるようにする。",
    "decisions": "末尾を省略せず、複数行に折り返して表示する。",
    "files": "- src/list_view.py（一覧画面）\n- tests/test_list.py（表示テスト）",
    "checks": "幅 900 px で折り返しを確認。幅 720 px は未確認。",
    "next": "幅 720 px でも横スクロールが出ないか確認する。",
}


def build_markdown(values, excluded=()):
    """Keep all nonblank, included fields in UI order, preserving Markdown indentation."""
    sections = []
    for key, heading in FIELDS.items():
        text = values.get(key, "").replace("\r\n", "\n").replace("\r", "\n")
        if key not in excluded and text.strip():
            sections.append(f"## {heading}\n{text}")
    return "# 作業の引き継ぎ\n\n" + "\n\n".join(sections) + "\n" if sections else ""


class HandoffPanel(ttk.Frame):
    """Notebook-ready panel for composing, previewing and exporting HANDOFF.md."""

    def __init__(self, parent, **kwargs):
        kwargs.setdefault("padding", 12)
        super().__init__(parent, **kwargs)
        self.columnconfigure((0, 1), weight=1, uniform="pane")
        self.rowconfigure(0, weight=1)
        left, right = ttk.Frame(self), ttk.Frame(self)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        right.grid(row=0, column=1, sticky="nsew", padx=(8, 0))
        left.columnconfigure(0, weight=1)
        right.columnconfigure(0, weight=1)
        right.rowconfigure(1, weight=1)

        ttk.Label(left, text="作業の引き継ぎ", font="TkHeadingFont").grid(row=0, column=0, sticky="w")
        self.demo = ttk.Button(left, command=self.toggle_demo)
        self.demo.grid(row=0, column=1, sticky="e")
        self.inputs, self.included = {}, {}
        for index, (key, title) in enumerate(FIELDS.items()):
            row = index * 2 + 1
            left.rowconfigure(row + 1, weight=1, uniform="entry")
            ttk.Label(left, text=title).grid(row=row, column=0, sticky="w", pady=(5, 1))
            self.included[key] = tk.BooleanVar(self, True)
            ttk.Checkbutton(left, text="出力に含める", variable=self.included[key],
                            command=self.refresh).grid(row=row, column=1, sticky="e")
            field = ScrolledText(left, height=2, width=1, wrap="word", font="TkTextFont",
                                 padx=6, pady=3, undo=True, relief="solid", borderwidth=1)
            field.grid(row=row + 1, column=0, columnspan=2, sticky="nsew")
            field.bind("<<Modified>>", self._changed)
            self.inputs[key] = field
        ttk.Label(left, text="空欄は出力しません。チェックを外しても入力は残ります。").grid(
            row=11, column=0, columnspan=2, sticky="w", pady=(6, 0))

        ttk.Label(right, text="HANDOFF.md", font="TkHeadingFont").grid(row=0, column=0, sticky="w")
        self.size = ttk.Label(right)
        self.size.grid(row=0, column=1, sticky="e", pady=5)
        self.preview = ScrolledText(right, height=5, width=1, wrap="word", state="disabled",
                                    font="TkFixedFont", padx=10, pady=8, relief="solid", borderwidth=1)
        self.preview.grid(row=1, column=0, columnspan=2, sticky="nsew", pady=(5, 0))
        self.omitted = ttk.Label(right)
        self.omitted.grid(row=2, column=0, columnspan=2, sticky="w", pady=5)
        actions = ttk.Frame(right)
        actions.grid(row=3, column=0, columnspan=2, sticky="ew")
        self.copy_button = ttk.Button(actions, text="コピー", command=self.copy)
        self.copy_button.pack(side="left", padx=(0, 8))
        self.save_button = ttk.Button(actions, text="Markdown を保存…", command=self.save)
        self.save_button.pack(side="left")
        self.status = ttk.Label(right)
        self.status.grid(row=4, column=0, columnspan=2, sticky="w", pady=5)
        note = ttk.Label(right, text="入力は送信も自動保存もしません。共有前に機密情報を確認してください。"
                                     "表示はファイルのバイト数で、トークン数ではありません。")
        note.grid(row=5, column=0, columnspan=2, sticky="ew")
        right.bind("<Configure>", lambda e: note.configure(wraplength=max(100, e.width - 8)))
        self.refresh()

    def _changed(self, event):
        if event.widget.edit_modified():
            event.widget.edit_modified(False)
            self.refresh()

    def _values(self):
        return {key: field.get("1.0", "end-1c") for key, field in self.inputs.items()}

    def refresh(self):
        values = self._values()
        excluded = [key for key, flag in self.included.items() if not flag.get()]
        skipped = [FIELDS[key] for key in excluded if values[key].strip()]
        self.omitted.configure(text="出力から除外：" + "、".join(skipped) if skipped else "")
        example = values == EXAMPLE and not excluded
        empty = not any(values.values()) and not excluded
        self.demo.configure(text="記入例を消す" if example else "記入例を試す",
                            state="normal" if empty or example else "disabled")
        self.markdown = build_markdown(values, excluded)
        self.size.configure(text=f"UTF-8  {len(self.markdown.encode('utf-8')):,} B")
        position = self.preview.yview()[0]
        self.preview.configure(state="normal")
        self.preview.delete("1.0", "end")
        self.preview.insert("1.0", self.markdown)
        self.preview.configure(state="disabled")
        self.preview.yview_moveto(position)
        for button in (self.copy_button, self.save_button):
            button.configure(state="normal" if self.markdown else "disabled")
        self.status.configure(text="")

    def toggle_demo(self):
        current = self._values()
        if not all(v.get() for v in self.included.values()) or (any(current.values()) and current != EXAMPLE):
            return
        for key, field in self.inputs.items():
            field.delete("1.0", "end")
            if current != EXAMPLE:
                field.insert("1.0", EXAMPLE[key])
            field.edit_modified(False)
        self.refresh()
        if current != EXAMPLE:
            self.status.configure(text="架空の記入例です。必要な内容に書き換えてください。")

    def copy(self):
        if not self.markdown:
            return
        try:
            self.clipboard_clear()
            self.clipboard_append(self.markdown)
            self.status.configure(text="Markdown をコピーしました。")
        except tk.TclError:
            self.preview.focus_set()
            self.preview.tag_add("sel", "1.0", "end-1c")
            self.status.configure(text="選択した文字を手動でコピーしてください。")

    def save(self):
        if not self.markdown:
            return
        path = filedialog.asksaveasfilename(
            parent=self, title="引き継ぎメモを保存", initialfile="HANDOFF.md",
            defaultextension=".md", filetypes=[("Markdown", "*.md"), ("すべてのファイル", "*")])
        if path:
            try:
                Path(path).write_bytes(self.markdown.encode("utf-8"))
                self.status.configure(text="Markdown を保存しました。")
            except OSError as error:
                self.status.configure(text=f"保存できませんでした：{error.strerror or '書き込みエラー'}")
