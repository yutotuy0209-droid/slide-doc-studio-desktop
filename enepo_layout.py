"""Offline workspace preferences: registered IDs only; never slide content or commands."""
import json
import os
from pathlib import Path
import tempfile
import tkinter as tk
from tkinter import ttk

DENSITIES = {'compact': 'コンパクト', 'normal': '標準', 'roomy': 'ゆったり'}
SIDES = {'left': '左', 'right': '右'}
LIMITS = {'rail_pct': (10, 30), 'inspector_pct': (14, 30)}
MAX_SIZE = 32 * 1024


def prefs_path():
    base = os.environ.get('LOCALAPPDATA')
    home = Path(base) if base and Path(base).is_absolute() else Path.home() / '.config'
    return home / 'Enepo' / 'workspace-v1.json'


def default_prefs(tool_ids, themes):
    return dict(version=1, rail_side='left', rail_pct=15, inspector_pct=20,
                inspector=False, notes=False, density='normal', theme=next(iter(themes)),
                tools=list(dict.fromkeys(tool_ids)))


def ordered_tools(prefs, tools):
    """Only return keys in the application's own registry, never arbitrary actions."""
    visible = prefs.get('tools')
    if not isinstance(visible, (tuple, list)):
        return list(tools)
    ids = dict.fromkeys(t for t in visible if isinstance(t, str) and t in tools)
    return list(ids or tools)


def sanitize_prefs(raw, tool_ids, themes):
    clean = default_prefs(tool_ids, themes)
    if not isinstance(raw, dict) or type(raw.get('version', 1)) is not int or raw.get('version', 1) != 1:
        return clean
    for key, choices in (('rail_side', SIDES), ('density', DENSITIES), ('theme', themes)):
        value = raw.get(key)
        if isinstance(value, str) and value in choices:
            clean[key] = value
    for key in ('inspector', 'notes'):
        if type(raw.get(key)) is bool:
            clean[key] = raw[key]
    for key, (lo, hi) in LIMITS.items():
        if type(raw.get(key)) is int:
            clean[key] = min(hi, max(lo, raw[key]))
    clean['tools'] = ordered_tools(raw, clean['tools'])
    return clean


def load_prefs(tool_ids, themes, *, path=None):
    """Bad preferences start a clean session; loading never rewrites the original."""
    try:
        with Path(path or prefs_path()).open('rb') as stream:
            data = stream.read(MAX_SIZE + 1)
        raw = json.loads(data.decode('utf-8')) if len(data) <= MAX_SIZE else {}
    except (OSError, ValueError, RecursionError):
        raw = {}
    return sanitize_prefs(raw, tool_ids, themes)


def save_prefs(prefs, tool_ids, themes, *, path=None):
    """Atomic same-directory replacement. Leave the previous config intact on failure."""
    clean = sanitize_prefs(prefs, tool_ids, themes)
    target = Path(path or prefs_path())
    payload = json.dumps(clean, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
    if len(payload) > MAX_SIZE:
        raise ValueError('表示設定のサイズが上限を超えています')
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(dir=target.parent, prefix='.layout-', delete=False) as f:
            tmp = Path(f.name)
            f.write(payload)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, target)
    finally:
        if tmp:
            tmp.unlink(missing_ok=True)
    return clean


def dock_order(prefs):
    order = ('rail', 'center') + (('inspector',) if prefs['inspector'] else ())
    return order if prefs['rail_side'] == 'left' else order[::-1]


def sash_positions(prefs, width):
    """Absolute sash coordinates; at least 40 percent remains for the edit surface."""
    side_width = {k: round(width * prefs[k+'_pct'] / 100) for k in ('rail', 'inspector')}
    order = dock_order(prefs)
    left = side_width.get(order[0], 0)
    right = width - side_width.get(order[-1], 0)
    return (left, right) if len(order) == 3 else (left or right,)


def remember_sashes(prefs, width, positions):
    """Call on sash release, not on every resize or during initial geometry negotiation."""
    order = dock_order(prefs)
    result = dict(prefs)
    if width < 100 or len(positions) != len(order)-1:
        return result
    boundaries = (0, *positions, width)
    if any(b <= a for a, b in zip(boundaries, boundaries[1:])):
        return result
    for index, name in enumerate(order):
        if name != 'center':
            lo, hi = LIMITS[name + '_pct']
            pct = round((boundaries[index+1]-boundaries[index]) * 100 / width)
            result[name + '_pct'] = min(hi, max(lo, pct))
    return result


def configure_layout(root, prefs, tools, themes):
    """Return validated values or None. The caller owns application and persistence."""
    dialog = tk.Toplevel(root)
    dialog.title('表示とツールの設定')
    dialog.transient(root)
    dialog.resizable(True, True)
    frame = ttk.Frame(dialog, padding=16)
    frame.pack(fill='both', expand=True)
    frame.columnconfigure(1, weight=1)
    frame.rowconfigure(7, weight=1)
    fields, registry, visible, answer = {}, [], set(), []
    menus = (('theme', 'テーマ', themes), ('density', '表示の密度', DENSITIES),
             ('rail_side', 'スライド一覧の位置', SIDES))
    for row, (key, label, choices) in enumerate(menus):
        ttk.Label(frame, text=label).grid(row=row, column=0, sticky='w', pady=4, padx=(0, 20))
        fields[key] = ttk.Combobox(frame, values=list(choices.values()), state='readonly', width=22)
        fields[key].grid(row=row, column=1, sticky='ew', columnspan=2)
    for row, (key, label) in enumerate((('rail_pct', '一覧の幅（%）'), ('inspector_pct', '選択位置パネルの幅（%）')), 3):
        lo, hi = LIMITS[key]
        ttk.Label(frame, text=label).grid(row=row, column=0, sticky='w', pady=4)
        fields[key] = tk.StringVar(dialog)
        ttk.Spinbox(frame, textvariable=fields[key], from_=lo, to=hi, width=6).grid(row=row, column=1, sticky='w')
        ttk.Label(frame, text=f'{lo} ～ {hi}').grid(row=row, column=2, sticky='e')
    for col, (key, label) in enumerate((('inspector', '選択位置を表示'), ('notes', 'ノートを表示'))):
        fields[key] = tk.BooleanVar(dialog)
        ttk.Checkbutton(frame, variable=fields[key], text=label).grid(row=5, column=col, sticky='w', pady=8)
    ttk.Label(frame, text='ホームのツール　（Spaceで表示切替）').grid(row=6, column=0, columnspan=3, sticky='w')
    style = ttk.Style(dialog)
    items = tk.Listbox(frame, height=7, exportselection=False, activestyle='none', relief='flat',
                       highlightthickness=1, selectborderwidth=0,
                       selectbackground=style.lookup('EnEpo.Brand.TLabel', 'foreground') or '#a13a24',
                       selectforeground='#ffffff')
    items.grid(row=7, column=0, columnspan=2, sticky='nsew', pady=6)
    scroll = ttk.Scrollbar(frame, command=items.yview)
    scroll.grid(row=7, column=2, sticky='nsw', pady=6)
    items.configure(yscrollcommand=scroll.set)
    warning = ttk.Label(frame, foreground='#aa301c')
    warning.grid(row=9, column=0, columnspan=3, sticky='w')

    def populate(index=0):
        items.delete(0, 'end')
        for key in registry:
            items.insert('end', ('表示　　' if key in visible else '非表示　') + tools[key])
        if registry:
            items.selection_set(index)
            items.activate(index)
            items.see(index)

    def reset(data):
        for key, _, choices in menus:
            fields[key].current(list(choices).index(data[key]))
        for key in (*LIMITS, 'inspector', 'notes'):
            fields[key].set(data[key])
        visible.clear()
        visible.update(data['tools'])
        registry[:] = data['tools'] + [k for k in tools if k not in visible]
        populate()
        warning.configure(text='')

    def change(direction):
        if items.curselection():
            index = items.curselection()[0]
            target = index + direction
            if not direction:
                visible.symmetric_difference_update([registry[index]])
            if 0 <= target < len(registry):
                registry[index], registry[target] = registry[target], registry[index]
                populate(target)
        return 'break'

    def accept():
        values = {key: list(choices)[fields[key].current()] for key, _, choices in menus}
        values.update({k: fields[k].get() for k in ('inspector', 'notes')})
        for key, (lo, hi) in LIMITS.items():
            try:
                values[key] = int(fields[key].get())
                if not lo <= values[key] <= hi:
                    raise ValueError
            except ValueError:
                warning.configure(text=f'幅は {lo} ～ {hi} の整数で入力してください。')
                return
        if not visible and tools:
            warning.configure(text='少なくとも1つのツールを表示してください。')
            return
        values['tools'] = [k for k in registry if k in visible]
        answer.append(sanitize_prefs(values, tools, themes))
        dialog.destroy()

    for col, (label, delta) in enumerate((('表示切替', 0), ('上へ', -1), ('下へ', 1))):
        ttk.Button(frame, text=label, command=lambda d=delta: change(d)).grid(row=8, column=col, sticky='w')
    items.bind('<space>', lambda _: change(0))
    items.bind('<Double-1>', lambda _: change(0))
    items.bind('<Alt-Up>', lambda _: change(-1))
    items.bind('<Alt-Down>', lambda _: change(1))
    ttk.Button(frame, text='初期値に戻す', command=lambda: reset(default_prefs(tools, themes))).grid(row=10, column=0, sticky='w')
    ttk.Button(frame, text='キャンセル', command=dialog.destroy).grid(row=10, column=1, sticky='e', padx=6)
    ttk.Button(frame, text='適用', command=accept).grid(row=10, column=2, sticky='e')
    dialog.bind('<Escape>', lambda _: dialog.destroy())
    reset(sanitize_prefs(prefs, tools, themes))
    dialog.update_idletasks()
    x = root.winfo_rootx() + max(0, (root.winfo_width() - dialog.winfo_reqwidth()) // 2)
    y = root.winfo_rooty() + max(0, (root.winfo_height() - dialog.winfo_reqheight()) // 2)
    if x >= 0 and y >= 0:
        dialog.geometry(f'+{x}+{y}')
    dialog.wait_visibility()
    dialog.grab_set()
    root.wait_window(dialog)
    return answer[0] if answer else None
