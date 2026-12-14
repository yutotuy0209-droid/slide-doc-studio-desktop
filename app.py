"""Native desktop entry point: no browser, HTTP server, or AI client."""
import tkinter as tk
from tkinter import ttk

from aiwork import AIWorkPanel
from contextmeter import ContextPanel
from editor_panel import EditorPanel
from excel_native import ExcelPanel
from handoff import HandoffPanel


def create_app():
    root = tk.Tk()
    root.title("Slide & Doc Studio Desktop")
    root.minsize(760, 515)
    root.geometry("1120x740")
    root.configure(background="#f5f8f7")

    style = ttk.Style(root)
    style.theme_use("clam")
    style.configure("TNotebook.Tab", padding=(15, 8))
    style.configure("Banner.TLabel", font=("TkDefaultFont", 12, "bold"), foreground="#174c43", padding=(14, 9))
    ttk.Label(root, text="Slide & Doc Studio   /   デスクトップ版", style="Banner.TLabel").pack(anchor="w")
    tabs = ttk.Notebook(root)
    tabs.pack(fill="both", expand=True, padx=12, pady=(0, 8))

    editor = EditorPanel(tabs)
    for panel, title in (
        (editor, "スライド・文書"),
        (ExcelPanel(tabs), "Excelの表"),
        (AIWorkPanel(tabs), "AIワークスペース"),
        (ContextPanel(tabs), "コンテキスト比較"),
        (HandoffPanel(tabs), "引き継ぎメモ"),
    ):
        tabs.add(panel, text=title)
    ttk.Label(root, text="ローカル動作 · ブラウザ／AI不要", padding=(14, 0, 14, 9)).pack(anchor="w")

    def close():
        if editor.flush() is not False:
            root.destroy()

    root.protocol("WM_DELETE_WINDOW", close)
    return root, tabs


if __name__ == "__main__":
    root, _ = create_app()
    root.mainloop()
