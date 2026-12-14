"""OOXML canvas data. No Office execution, image reads or screen captures."""
from dataclasses import dataclass, field
from pathlib import PurePosixPath
import posixpath

from enepo_pptx import A, P, PR, _parse

EPS = 1


@dataclass(frozen=True)
class Item:
    key: tuple
    box: tuple
    text: str
    pt: float = 18
    # Keep the editable run separate from display text (which may include fields).
    edit_run: str | None = field(default=None, repr=False, compare=False)


class SlideView:
    def __init__(self, project):
        self.project = project
        self.cache = {}
        self._notes = {}
        size = _parse(project._read('ppt/presentation.xml')).one(P + 'sldSz').attrs
        self.width, self.height = (max(EPS, int(size[a])) for a in ('cx', 'cy'))

    def elements(self, index):
        part = self.project.slides[index]
        changed = self.project.changed.get(part)
        old = self.cache.get(part)
        if old is not None and old[0] is changed:
            return old[1]
        result = self.read_elements(index)
        self.cache[part] = changed, result
        return result

    @staticmethod
    def usable_rect(node):
        if node is None:
            return None
        try:
            o, e = node.one(A+'off').attrs, node.one(A+'ext').attrs
            x, y, w, h = (int(v) for v in (o['x'], o['y'], e['cx'], e['cy']))
            return (x, y, w, h) if min(w,h)>0 else None
        except (KeyError, ValueError):
            return None

    @staticmethod
    def first(node, tag):
        return next(iter(node.all(tag)), None) if node is not None else None

    def read_elements(self, index):
        _, _, tree = self.project._tree(index)
        result = []
        first = self.first
        for shape_id, shape in self.project._shapes(tree):
            props = first(shape, P+'spPr')
            transform = first(shape, P+'xfrm') if shape.tag == P+'graphicFrame' else first(props, A+'xfrm')
            rect = self.usable_rect(transform)
            if rect is None:
                continue
            if shape.tag == P + 'sp':
                body = first(shape, P+'txBody')
                if body is None:
                    result.append(Item(('shape',shape_id), rect, ''))
                    continue
                runs = self.project._text_runs(shape)
                text = '\n'.join(''.join(''.join(n.text) for n in para.descendants(A+'t'))
                                 for para in body.all(A+'p'))
                sized = [r.attrs['sz'] for r in body.descendants(A+'rPr')
                         if r.attrs.get('sz','').isdigit()]
                pt = min(120, max(8, int(sized[0])/100)) if sized else 18
                edit_run = ''.join(runs[0].text) if len(runs) == 1 else None
                result.append(Item(('text',shape_id,len(runs)), rect, text, pt, edit_run))
            elif shape.tag == P+'pic':
                result.append(Item(('image',shape_id), rect, '写真', 14))
            elif shape.tag == P+'graphicFrame':
                table = next(shape.descendants(A+'tbl'), None)
                grid = first(table,A+'tblGrid')
                if grid is None:
                    result.append(Item(('object', shape_id), rect, '埋め込みオブジェクト'))
                    continue
                try:
                    sizes = [int(n.attrs['w']) for n in grid.all(A+'gridCol')]
                    rows = table.all(A+'tr')
                    heights = [int(r.attrs['h']) for r in rows]
                    if not sizes or not heights or min(sizes+heights) <= 0:
                        continue
                    x,y,w,h = rect
                    total_w, total_h = sum(sizes), sum(heights)
                    widths = [w*cw/total_w for cw in sizes]
                    yy = y
                    for i, (r, rh) in enumerate(zip(rows, heights)):
                        xx = x
                        dh = h*rh/total_h
                        for j,(c,dw) in enumerate(zip(r.all(A+'tc'), widths)):
                            text = ''.join(''.join(t.text) for t in c.descendants(A+'t'))
                            result.append(Item(('cell',shape_id,i,j), (xx,yy,dw,dh), text, 13))
                            xx += dw
                        yy += dh
                except (KeyError, ValueError):
                    result.append(Item(('object', shape_id), rect, '未対応の表'))
        return result

    def notes(self, index):
        # The current project editor never mutates note or relationship parts.
        part = self.project.slides[index]
        if part not in self._notes:
            self._notes[part] = self._read_notes(index)
        return self._notes[part]

    def _read_notes(self, index):
        part = PurePosixPath(self.project.slides[index])
        related = str(part.parent / '_rels' / (part.name + '.rels'))
        try:
            root = _parse(self.project._read(related))
            for rel in root.all(PR+'Relationship'):
                a = rel.attrs
                if a.get('TargetMode','Internal') == 'Internal' and a.get('Type','').endswith('/notesSlide'):
                    target = a['Target']
                    name = posixpath.normpath(target.lstrip('/') if target.startswith('/') else str(part.parent / target))
                    if not name.startswith('ppt/notesSlides/'):
                        return ''
                    note = _parse(self.project._read(name))
                    for shape in note.descendants(P+'sp'):
                        if any(n.attrs.get('type') == 'body' for n in shape.descendants(P+'ph')):
                            return '\n'.join(''.join(''.join(t.text) for t in n.descendants(A+'t'))
                                              for n in shape.descendants(A+'p'))
        except (KeyError, ValueError):
            return ''
        return ''

    def selected_text(self, i, key):
        item = next(t for t in self.elements(i) if t.key == key)
        if key[0] == 'cell':
            return item.text
        if key[0] == 'text' and item.edit_run is not None:
            return item.edit_run
        raise ValueError('単一の文字列か表セルを選んでください。複数書式の本文は保持のみです。')

    def change(self, i, key, value):
        if key[0] == 'cell':
            self.project.set_cell(i, key[1], key[2], key[3], value)
        elif key[0] == 'text' and key[2] == 1:
            self.project.set_text(i, key[1], 0, value)
        else:
            raise ValueError('この図形は編集未対応です。原本の内容は保持します。')


def page_target(index, count, distance):
    return min(count-1, max(0, index+distance)) if count else None
