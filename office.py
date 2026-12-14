"""Local-only slide and notes editor. All physical positions are points."""
import base64
import gzip
import io
import json
import math
import os
from pathlib import Path
import re
import tempfile
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from tkinter.scrolledtext import ScrolledText
import uuid
import zipfile

MiB = 1024 * 1024
PRESETS = {'4:3': [720, 540], '16:9': [960, 540]}
MAX_PROJECT = 5 * MiB


def _uid():
    return uuid.uuid4().hex


def _check(ok, msg='プロジェクトの形式が正しくありません。'):
    if not ok:
        raise ValueError(msg)


def _text(value, limit):
    return (isinstance(value, str) and len(value.encode('utf-16-le')) <= 2 * limit
            and not re.search(r'[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]', value))


def _list(rows, limit):
    _check(isinstance(rows, list) and len(rows) <= limit)
    seen = set()
    for row in rows:
        _check(isinstance(row, dict) and isinstance(row.get('id'), str)
               and re.fullmatch('[a-zA-Z0-9_-]{1,100}', row['id']) and row['id'] not in seen)
        seen.add(row['id'])
    return rows


def _number(n):
    return type(n) in (float, int) and abs(n) <= 100000 and math.isfinite(n)


def _gif(data):
    raw = base64.b64decode(data, validate=True)
    _check(10 <= len(raw) <= MiB and raw[:6] in (b'GIF87a', b'GIF89a'),
           'GIFは1 MiB以下のファイルを使用してください。')
    w, h = (int.from_bytes(raw[i:i+2], 'little') for i in (6, 8))
    _check(1 <= w <= 2048 and 1 <= h <= 2048, 'GIFは縦横2048 px以下にしてください。')
    return raw, w, h


def _media(item):
    if item['type'] == 'gif':
        return _gif(item['data'])
    from PIL import Image
    raw = base64.b64decode(item['data'], validate=True)
    _check(len(raw) <= 2*MiB, '画像は2 MiB以下にしてください。')
    try:
        with Image.open(io.BytesIO(raw)) as im:
            _check(im.format in {'PNG','JPEG'} and 1 <= im.width <= 4096 and 1 <= im.height <= 4096,
                   'PNG/JPEGは縦横4096 px以下にしてください。')
            w,h=im.size
            im.verify()
        return raw,w,h
    except (OSError, Image.DecompressionBombError) as error:
        raise ValueError('画像ファイルを読み取れませんでした。') from error


def validate(project):
    _check(isinstance(project, dict) and project.get('schemaVersion') == 1
           and project.get('assets') == {} and isinstance(project.get('deck'), dict))
    deck = project['deck']
    size = deck.get('sizePt')
    _check(isinstance(size, list) and len(size) == 2
           and all(_number(x) and 72 <= x <= 2880 for x in size))
    _check(deck.get('slides'))
    media = 0
    for slide in _list(deck['slides'], 200):
        for item in _list(slide.get('elements'), 250):
            r = item.get('rectPt')
            _check(isinstance(r, list) and len(r) == 4 and all(map(_number, r)))
            x, y, w, h = r
            _check(x >= 0 and y >= 0 and w > 0 and h > 0
                   and x+w <= size[0]+1e-8 and y+h <= size[1]+1e-8,
                   '位置・サイズをスライドの範囲内にしてください。')
            if item.get('type') in {'gif','image'}:
                _check(isinstance(item.get('data'), str) and _text(item.get('name'), 240))
                media += len(item['data'])
                _check(media <= 3*MiB, 'メディアの総容量が上限を超えました。')
                _media(item)
            else:
                font = item.get('font')
                _check(item.get('type') == 'text' and _text(item.get('text'), 25000)
                       and isinstance(font, dict) and _text(font.get('family'), 120)
                       and font['family'].strip() and _number(font.get('sizePt'))
                       and 6 <= font['sizePt'] <= 200, 'テキストは25000文字まで、文字サイズは6～200 ptです。')
    for doc in _list(project.get('documents'), 120):
        _check(doc.get('format') == 'markdown' and _text(doc.get('title'), 240)
               and _text(doc.get('text'), 1000000), '文書の形式または文字数が不正です。')
    return project


def new_text(size=(720, 540), text='タイトルを入力'):
    return dict(id=_uid(), type='text', text=text, rectPt=[46, 48, size[0]-92, 90],
                font={'family': 'Yu Gothic', 'sizePt': 30})


def new_project():
    return dict(schemaVersion=1, assets={}, deck=dict(sizePt=[720, 540],
                slides=[dict(id='slide-1', elements=[dict(new_text(), id='text-1')])]),
                documents=[dict(id='doc-1', title='発表メモ', format='markdown', text='')])


def _atomic(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
            temp = Path(f.name)
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(temp, path)
    finally:
        if temp:
            temp.unlink(missing_ok=True)


def _encode(project):
    raw = json.dumps(validate(project), ensure_ascii=False, separators=(',', ':'),
                     allow_nan=False).encode('utf-8')
    _check(len(raw) <= MAX_PROJECT, '展開後の内容は5 MiB以内にしてください。')
    return raw


def save_project(project, path):
    raw = _encode(project)
    _atomic(path, gzip.compress(raw, compresslevel=3) if str(path).lower().endswith('.gz') else raw)


def read_project(path):
    path = Path(path)
    _check(path.stat().st_size <= MAX_PROJECT + MiB, 'ファイルが大きすぎます。')
    with (gzip.open if path.suffix.lower() == '.gz' else open)(path, 'rb') as f:
        raw = f.read(MAX_PROJECT + 1)
    _check(len(raw) <= MAX_PROJECT, '展開後の内容は5 MiB以内にしてください。')
    return validate(json.loads(raw.decode('utf-8-sig')))


def read_docx(path):
    from docx import Document
    _check(Path(path).stat().st_size <= 8*MiB, 'Wordファイルは8 MiBまでです。')
    with zipfile.ZipFile(path) as z:
        _check(len(z.infolist()) <= 3000 and sum(i.file_size for i in z.infolist()) <= 32*MiB,
               '展開後のWordファイルが大きすぎます。')
    value = '\n'.join(p.text for p in Document(str(path)).paragraphs)
    _check(_text(value, 1000000), '本文が長すぎます。')
    return value


def _fit(rect, iw, ih):
    x, y, w, h = rect
    scale = min(w/iw, h/ih)
    return (x + (w-iw*scale)/2, y + (h-ih*scale)/2, iw*scale, ih*scale)


def export_pptx(project, path):
    from pptx import Presentation
    from pptx.enum.text import MSO_AUTO_SIZE, MSO_ANCHOR, PP_ALIGN
    from pptx.oxml.xmlchemy import OxmlElement
    from pptx.util import Pt
    validate(project)
    pres = Presentation()
    deck = project['deck']
    pres.slide_width, pres.slide_height = map(Pt, deck['sizePt'])
    for source in deck['slides']:
        page = pres.slides.add_slide(pres.slide_layouts[6])
        for el in source['elements']:
            rect = el['rectPt']
            if el['type'] in {'gif','image'}:
                raw, iw, ih = _media(el)
                page.shapes.add_picture(io.BytesIO(raw), *map(Pt, _fit(rect, iw, ih)))
                continue
            frame = page.shapes.add_textbox(*map(Pt, rect)).text_frame
            frame.margin_left = frame.margin_right = frame.margin_top = frame.margin_bottom = Pt(0)
            frame.word_wrap = True
            frame.auto_size = MSO_AUTO_SIZE.NONE
            frame.vertical_anchor = MSO_ANCHOR.TOP
            for index, line in enumerate(el['text'].replace('\r\n', '\n').replace('\r', '\n').split('\n')):
                p = frame.add_paragraph() if index else frame.paragraphs[0]
                p.alignment = PP_ALIGN.LEFT
                p.space_before = p.space_after = Pt(0)
                run = p.add_run()
                run.text = line
                run.font.name = el['font']['family']
                run.font.size = Pt(el['font']['sizePt'])
                prop = run._r.get_or_add_rPr()
                prop.set('lang', 'ja-JP')
                ea = OxmlElement('a:ea')
                ea.set('typeface', el['font']['family'])
                prop.append(ea)
    stream = io.BytesIO()
    pres.save(stream)
    _atomic(path, stream.getvalue())
