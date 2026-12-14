"""Enepo chrome: a shared style, a few scalable glyphs, no external assets."""
from functools import lru_cache
from math import hypot
from struct import pack
import tkinter as tk
from tkinter import font as tkfont, ttk
import zlib

THEMES = {'standard': 'スタンダード', 'neutral': 'ニュートラル', 'ink': '高コントラスト'}
_COLORS = {
    # background, desk, type, muted type, accent, divider, selection, paper shadow
    'standard': ('#F7F8FA','#EAEDF1','#20232A','#555E6B','#AD381E','#D9DDE3','#FCECE6','#D2D7DE'),
    'neutral':  ('#F7F7F7','#EBECEE','#222327','#55585F','#37475D','#D8DBE0','#E5ECF4','#D3D5D8'),
    'ink':      ('#FFFFFF','#EEF0F3','#101114','#303744','#88210E','#737884','#FFE8D8','#BCC1C8'),
}
_DENSITY = {'compact': (6, 2, 12), 'normal': (9, 4, 18), 'roomy': (12, 7, 24)}


def palette(name='standard', compact=False):
    name = name if name in THEMES else 'standard'
    density = compact if compact in _DENSITY else ('compact' if compact is True else 'normal')
    p = dict(zip(('bg','desk','text','muted','accent','line','selected','shadow'), _COLORS[name]))
    p.update(surface='#FFFFFF', font='Yu Gothic UI', density=density, name=name, scale=1.)
    return p


def current(widget):
    return getattr(widget._root(), '_enepo_palette', None) or palette()


# Coordinates in a 20-unit square. Rounded line ends and DPI scaling are
# applied by a common antialiaser rather than relying on a symbol font.
_ICONS = {
    'open': ((2,15,2,4,8,4,10,6,16,6,16,8),(2,16,5,9,18,9,15,16,2,16)),
    'save': ((3,3,14,3,17,6,17,17,3,17,3,3),(6,3,6,8,13,8,13,3),(6,17,6,12,14,12,14,17)),
    'export': ((10,12,17,5),(11,5,17,5,17,11),(8,4,3,4,3,17,16,17,16,14)),
    'undo': ((7,3,2,8,7,13),(3,8,12,8,15,9,17,12,17,16)),
    'edit': ((3,13,13,3,17,7,7,17,3,17,3,13),(11,5,15,9)),
    'fit': ((3,8,3,3,8,3),(12,3,17,3,17,8),(3,12,3,17,8,17),(12,17,17,17,17,12)),
    'notes': ((3,3,17,3,17,12,12,17,3,17,3,3),(12,17,12,12,17,12),(6,7,14,7),(6,10,10,10)),
    'search': ((13,13,18,18),(8,2,10.5,2.5,13,5,14,8,13,11,11,13,8,14,5,13,3,11,2,8,3,5,5,3,8,2)),
    'copy': ((7,7,17,7,17,17,7,17,7,7),(4,13,3,13,3,3,13,3,13,4)),
    'goto': ((3,3,16,3,16,6),(3,3,3,17,16,17,16,14),(7,10,18,10),(14,6,18,10,14,14)),
    'settings': ((3,5,9,5),(13,5,17,5),(3,10,6,10),(10,10,17,10),(3,15,11,15),(15,15,17,15),
                 (10,3,10,7),(8,8,8,12),(13,13,13,17)),
}
_ICONS['redo'] = tuple(tuple(20-n if i % 2 == 0 else n for i,n in enumerate(line))
                       for line in _ICONS['undo'])


def _rgb(hex_color):
    return bytes.fromhex(hex_color[1:])


def _chunk(key, value):
    return pack('>I',len(value))+key+value+pack('>I',zlib.crc32(key+value))


def _png(size, rgba):
    head = pack('>IIBBBBB',size,size,8,6,0,0,0)
    data = b''.join(b'\0'+bytes(rgba[y*size*4:(y+1)*size*4]) for y in range(size))
    return b'\x89PNG\r\n\x1a\n'+_chunk(b'IHDR',head)+_chunk(b'IDAT',zlib.compress(data))+_chunk(b'IEND',b'')


@lru_cache(maxsize=48)
def _glyph(name, size, color):
    """Create a transparent local toolbar glyph. Only stroke bounding boxes are visited."""
    alpha = [0]*(size*size)
    k, r = size/20, size/24
    for line in _ICONS[name]:
        coords = [n*k for n in line]
        for i in range(0,len(line)-2,2):
            x0,y0,x1,y1 = coords[i:i+4]
            dx,dy = x1-x0,y1-y0
            d2 = dx*dx+dy*dy
            for y in range(max(0,int(min(y0,y1)-r-1)),min(size,int(max(y0,y1)+r+1))):
                for x in range(max(0,int(min(x0,x1)-r-1)),min(size,int(max(x0,x1)+r+1))):
                    a,b = x+.5-x0,y+.5-y0
                    t = min(1,max(0,(a*dx+b*dy)/d2))
                    w = min(1,max(0,r+.5-hypot(a-dx*t,b-dy*t)))
                    alpha[y*size+x] = max(alpha[y*size+x],round(255*w))
    ink = _rgb(color)
    return _png(size,b''.join(ink+bytes((n,)) for n in alpha))


def _tile(radius, color, edge):
    # A nine-slice tile keeps corners fixed while controls expand for their labels.
    fill, stroke = _rgb(color), _rgb(edge)
    data = bytearray()
    for y in range(-radius,radius+1):
        for x in range(-radius,radius+1):
            d = radius+.45-hypot(x,y)
            data.extend(stroke if d<1.25 else fill)
            data.append(round(255*min(1,max(0,d))))
    return _png(radius*2+1,data)


def _photo(root, key, data):
    cache = root._enepo_photos
    if key not in cache:
        cache[key] = tk.PhotoImage(master=root, data=data, format='png')
    else:
        cache[key].configure(data=data, format='png')
    return cache[key]


def _button_style(root, style, p, primary):
    name = 'Primary' if primary else 'Tool'
    key = name+'.TButton'
    radius = max(3, round(4*p['scale']))
    element = 'Enepo'+name+str(radius)+'.tile'
    bg, ink, ac = p['surface'], p['text'], p['accent']
    normal = (ac,ac) if primary else (bg,bg)
    focus = (ac,ink) if primary else (bg,ac)
    hover = (ink,ink) if primary else (p['selected'],p['selected'])
    pressed = (ink,ink) if primary else (p['selected'],ac)
    colors = (normal,(p['bg'],p['line']),pressed,focus,hover)
    pics = [_photo(root,(element,i),_tile(radius,*pair)) for i,pair in enumerate(colors)]
    if element not in style.element_names():
        style.element_create(element,'image',pics[0],('disabled',pics[1]),('pressed',pics[2]),
                             ('focus',pics[3]),('active',pics[4]),border=radius,sticky='nsew')
    style.layout(key, [(element, {'sticky':'nsew','children':[
        ('Button.padding',{'sticky':'nsew','children':[('Button.label',{'sticky':'nsew'})]})]})])
    x,y,_ = _DENSITY[p['density']]
    style.configure(key, width=0, padding=(x,y), anchor='center', relief='flat',
                    foreground=bg if primary else ink, font=(p['font'],10))
    style.map(key, foreground=[('disabled',p['muted']),('!disabled',bg if primary else ink)])


def apply_theme(root, name='standard', compact=False, *, density=None):
    """Apply or switch a preset. The third argument accepts a density name or a compact flag."""
    root = root._root()
    p = palette(name, compact if density is None else density)
    families = set(tkfont.families(root))
    p['font'] = next((f for f in ('Yu Gothic UI','Meiryo UI','Noto Sans CJK JP','Hiragino Sans',
                                  'Segoe UI','DejaVu Sans') if f in families), 'Helvetica')
    p['scale'] = max(1., min(3., root.winfo_fpixels('1i')/96))
    root._enepo_palette = p
    if not hasattr(root, '_enepo_photos'):
        root._enepo_photos = {}
    style = ttk.Style(root)
    if 'clam' in style.theme_names() and style.theme_use() != 'clam':
        style.theme_use('clam')
    bg, fg, line, ac, muted = (p[k] for k in ('surface','text','line','accent','muted'))
    x,y,_ = _DENSITY[p['density']]
    root.configure(background=bg)
    root.option_add('*Font',(p['font'],10))
    style.configure('.',background=bg,foreground=fg,bordercolor=line,lightcolor=bg,darkcolor=bg,
                    selectbackground=ac,selectforeground=bg,font=(p['font'],10))
    style.map('.',background=[('active',p['bg']),('disabled',p['bg'])],
              foreground=[('disabled',muted)],selectbackground=[('!focus',ac)])
    style.configure('TNotebook',background=p['bg'],borderwidth=0,tabmargins=(x,0,0,0))
    style.configure('TNotebook.Tab',background=p['bg'],padding=(x+5,y+2),borderwidth=0)
    style.map('TNotebook.Tab',foreground=[('selected',ac),('!selected',fg)],
              background=[('selected',bg),('active',p['selected']),('!selected',p['bg'])],
              padding=[('selected',(x+5,y+2))],lightcolor=[('selected',bg),('!selected',p['bg'])])
    style.configure('TButton',width=0,relief='flat',padding=(x,y))
    style.configure('TCombobox',padding=(5,3),arrowsize=13,arrowcolor=fg,fieldbackground=bg)
    style.map('TCombobox',fieldbackground=[('readonly','focus',p['selected']),('readonly',bg)],
              foreground=[('readonly',fg)],bordercolor=[('focus',ac)])
    style.configure('Sash',sashthickness=5,gripcount=0,background=line)
    style.configure('TScrollbar',background=p['shadow'],troughcolor=p['bg'],bordercolor=p['bg'],
                    lightcolor=p['shadow'],darkcolor=p['shadow'],arrowcolor=muted,arrowsize=11)
    style.configure('TScale',background=ac,troughcolor=line,bordercolor=line,sliderlength=12)
    style.configure('Muted.TLabel',foreground=muted)
    style.configure('Brand.TLabel',foreground=ac,font=(p['font'],12,'bold'))
    style.configure('Heading.TLabel',foreground=fg,font=(p['font'],11,'bold'))
    for primary in (False,True):
        _button_style(root,style,p,primary)
    for key in list(root._enepo_photos):
        if key[0] == 'glyph':
            _icon(root,key[1],key[2])
    root.event_generate('<<EnepoThemeChanged>>',when='tail')
    return p


def _icon(root,name,primary):
    p = current(root)
    data = _glyph(name,round(18*p['scale']),p['surface'] if primary else p['text'])
    return _photo(root,('glyph',name,primary),data)


def toolbar_button(master, text, command, icon=None, primary=False):
    """Accessible native ttk button with a compact glyph and a visible text label."""
    root = master._root()
    if not hasattr(root,'_enepo_palette'):
        apply_theme(root)
    options = {}
    if icon in _ICONS:
        options.update(image=_icon(root,icon,primary),compound='left')
    return ttk.Button(master,text=text,command=command,takefocus=True,
                      style='Primary.TButton' if primary else 'Tool.TButton',**options)
