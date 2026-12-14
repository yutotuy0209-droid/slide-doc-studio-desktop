"""Loss-preserving local PPTX editing; never renders, resolves external links, or executes Office."""
import argparse
import io
import json
import posixpath
import re
import zipfile
from hashlib import sha256
from pathlib import Path
from xml.parsers import expat
from xml.sax.saxutils import escape

P = "http://schemas.openxmlformats.org/presentationml/2006/main "
A = "http://schemas.openxmlformats.org/drawingml/2006/main "
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PR = "http://schemas.openxmlformats.org/package/2006/relationships "
SLIDE = re.compile(r"ppt/slides/slide[1-9][0-9]*\.xml\Z")
MAX = 512 * 1024 * 1024


class Node:
    def __init__(self, tag, attrs, start):
        self.tag, self.attrs, self.start = tag, attrs, start
        self.children, self.text = [], []

    def all(self, tag):
        return [item for item in self.children if item.tag == tag]

    def one(self, tag):
        items = self.all(tag)
        if len(items) != 1:
            raise ValueError(f"Unsupported or ambiguous XML: {tag.split()[-1]}")
        return items[0]

    def descendants(self, tag):
        for child in self.children:
            if child.tag == tag:
                yield child
            yield from child.descendants(tag)


def _unsupported(*_):
    raise ValueError("DTDs and non-UTF-8 XML are not supported")


def _parse(raw):
    if len(raw) > 32 * 1024 * 1024 or b"\x00" in raw:
        raise ValueError("Unsupported XML size/encoding")
    raw.decode("utf-8")
    parser = expat.ParserCreate(namespace_separator=" ")
    parser.StartDoctypeDeclHandler = _unsupported
    parser.XmlDeclHandler = lambda _, enc, __: (
        _unsupported() if enc and enc.lower() not in ("utf-8", "utf8", "us-ascii") else None
    )
    stack = [Node("", {}, 0)]

    def start(tag, attrs):
        n = Node(tag, attrs, parser.CurrentByteIndex)
        stack[-1].children.append(n)
        stack.append(n)

    def end(_):
        stack.pop().end = parser.CurrentByteIndex

    parser.StartElementHandler, parser.EndElementHandler = start, end
    parser.CharacterDataHandler = lambda data: stack[-1].text.append(data)
    parser.Parse(raw, True)
    return stack[0].children[0]


def _checked_zip(raw):
    z = zipfile.ZipFile(io.BytesIO(raw))
    infos = z.infolist()
    if (len(infos) > 15000 or len({i.filename for i in infos}) != len(infos)
            or sum(i.file_size for i in infos) > MAX
            or any(i.flag_bits & 1 for i in infos)):
        z.close()
        raise ValueError("Unsupported ZIP structure")
    return z


def _write_new(path, data):
    # Exclusive creation also protects the original if the destination is its alias.
    with Path(path).open("xb") as f:
        f.write(data)


def _index(items, idx):
    if type(idx) is not int or not 0 <= idx < len(items):
        raise ValueError("Index out of range")
    return items[idx]


def _replace_run(raw, n, value):
    if not isinstance(value, str) or any(c in value for c in "\r\n\t"):
        raise ValueError("Use a single line of text in one existing run")
    if value == "".join(n.text):
        return raw
    tag = re.match(rb'<[^>]*>', raw[n.start:n.end])
    if not tag or n.children:
        raise ValueError("Cannot edit split or empty text elements")
    start = n.start + tag.end()
    if b"<" in raw[start:n.end]:
        raise ValueError("Cannot edit text containing markup")
    return raw[:start] + escape(value).encode("utf-8") + raw[n.end:]


class Project:
    def __init__(self, original):
        self.original = original
        self.changed = {}
        self._source_zip = None
        with _checked_zip(original) as z:
            self.signed = any(n.lower().startswith("_xmlsignatures/") for n in z.namelist())
            doc = _parse(z.read("ppt/presentation.xml"))
            rels = _parse(z.read("ppt/_rels/presentation.xml.rels"))
            links = {}
            for relation in rels.all(PR + "Relationship"):
                d = relation.attrs
                if d["Type"] != R + "/slide" or d.get("TargetMode", "Internal") != "Internal":
                    continue
                v = d["Target"]
                norm = posixpath.normpath(v.lstrip("/") if v.startswith("/") else "ppt/" + v)
                if not SLIDE.fullmatch(norm) or d["Id"] in links:
                    raise ValueError("Unsupported slide target")
                links[d["Id"]] = norm
            ids = doc.one(P + "sldIdLst").all(P + "sldId")
            self.slides = [links[i.attrs[R + " id"]] for i in ids]
            if len(set(self.slides)) != len(self.slides) or not all(s in z.namelist() for s in self.slides):
                raise ValueError("Missing or ambiguous slides")

    @classmethod
    def open(cls, path):
        path = Path(path)
        if path.stat().st_size > MAX:
            raise ValueError("Input too large")
        data = path.read_bytes()
        if path.suffix.lower() != ".nptx":
            return cls(data)
        with _checked_zip(data) as z:
            manifest = json.loads(z.read("enepo-manifest.json"))
            if manifest["version"] != 1:
                raise ValueError("Unsupported ENEPO package version")
            project = cls(z.read("original.pptx"))
            if sha256(project.original).hexdigest() != manifest["sha256"]:
                raise ValueError("Original PPTX hash mismatch")
            changes = manifest["changed"]
            if not isinstance(changes, list) or len(set(changes)) != len(changes):
                raise ValueError("Invalid patch manifest")
            for part in changes:
                if part not in project.slides:
                    raise ValueError("Unexpected changed part")
                project._record(part, z.read("changed/" + part))
            return project

    def _read(self, part):
        if self._source_zip is None:
            self._source_zip = _checked_zip(self.original)
        return self._source_zip.read(part)

    def _record(self, part, updated):
        if _parse(updated).tag != P + "sld":
            raise ValueError("Not a supported slide XML")
        if updated == self._read(part):
            self.changed.pop(part, None)
        elif self.signed:
            raise ValueError("Edits would invalidate the Office signature")
        else:
            self.changed[part] = updated

    def _tree(self, index):
        part = _index(self.slides, index)
        raw = self.changed.get(part)
        if raw is None:
            raw = self._read(part)
        return part, raw, _parse(raw).one(P + "cSld").one(P + "spTree")

    @staticmethod
    def _shapes(tree):
        mapping = {P + "sp": "nvSpPr", P + "pic": "nvPicPr", P + "graphicFrame": "nvGraphicFramePr"}
        for shape in tree.children:
            if shape.tag in mapping:
                props = shape.one(P + mapping[shape.tag]).one(P + "cNvPr")
                yield props.attrs["id"], shape

    @staticmethod
    def _text_runs(shape):
        bodies = shape.all(P + "txBody")
        if len(bodies) != 1:
            return []
        return [n for p in bodies[0].all(A + "p") for r in p.all(A + "r") for n in r.all(A + "t")]

    def list_targets(self, slide_index):
        _, _, tree = self._tree(slide_index)
        result = []
        for id_, shape in self._shapes(tree):
            if shape.tag == P + "sp":
                result.append({"id": id_, "kind": "text", "runs": ["".join(n.text) for n in self._runs(shape)]})
            elif shape.tag == P + "pic":
                try:
                    attrs = shape.one(P + "spPr").one(A + "xfrm").one(A + "off").attrs
                    x, y = int(attrs["x"]), int(attrs["y"])
                except (ValueError, KeyError):
                    x = y = None
                result.append({"id": id_, "kind": "image", "x": x, "y": y})
            else:
                tables = list(shape.descendants(A + "tbl"))
                if len(tables) == 1:
                    rows = [["".join("".join(n.text) for n in c.descendants(A + "t"))
                             for c in row.all(A + "tc")] for row in tables[0].all(A + "tr")]
                    result.append({"id": id_, "kind": "table", "rows": rows})
        return result

    def _target(self, index, shape_id, tag):
        part, raw, tree = self._tree(index)
        targets = [shape for id_, shape in self._shapes(tree) if id_ == str(shape_id)]
        if len(targets) != 1 or targets[0].tag != tag:
            raise ValueError("Target is missing, ambiguous, or not supported")
        return part, raw, targets[0]

    @staticmethod
    def _runs(shape):
        bodies = shape.all(P + "txBody")
        if len(bodies) != 1:
            return []
        return [n for p in bodies[0].all(A + "p") for r in p.all(A + "r") for n in r.all(A + "t")]

    def set_text(self, slide_index, shape_id, run, value):
        part, raw, shape = self._target(slide_index, shape_id, P + "sp")
        runs = self._runs(shape)
        self._record(part, _replace_run(raw, _index(runs, run), value))

    def set_cell(self, slide_index, shape_id, row, col, value):
        part, raw, shape = self._target(slide_index, shape_id, P + "graphicFrame")
        table = shape.one(A + "graphic").one(A + "graphicData").one(A + "tbl")
        cell = _index(_index(table.all(A + "tr"), row).all(A + "tc"), col)
        if any(k in cell.attrs for k in ("hMerge", "vMerge", "gridSpan", "rowSpan")):
            raise ValueError("Merged cell editing is not supported")
        para = cell.one(A + "txBody").one(A + "p")
        if any(n.tag not in (A + "pPr", A + "r", A + "endParaRPr") for n in para.children):
            raise ValueError("Cell contains fields, breaks or unsupported content")
        self._record(part, _replace_run(raw, para.one(A + "r").one(A + "t"), value))

    def move_picture(self, slide_index, shape_id, x, y):
        part, raw, shape = self._target(slide_index, shape_id, P + "pic")
        n = shape.one(P + "spPr").one(A + "xfrm").one(A + "off")
        tag = re.match(rb'<[\w.:-]+(?:\s+(?:[^>"\']|"[^"]*"|\'[^\']*\')*)?/?>', raw[n.start:])
        if not tag:
            raise ValueError("Invalid XML start tag")
        patched = tag[0]
        for axis, val in ((b"x", x), (b"y", y)):
            if type(val) is not int or not (-27273042329600 <= val <= 27273042316900):
                raise ValueError("Position must be an integer EMU within the Office coordinate range")
            if int(n.attrs[axis.decode()]) == val:
                continue
            attr = re.compile(rb"""(\s""" + axis + rb"""\s*=\s*)(['"])(-?\d+)\2""")
            patched, count = attr.subn(lambda m: m[1] + m[2] + str(val).encode() + m[2], patched)
            if count != 1:
                raise ValueError("Ambiguous position attribute")
        self._record(part, raw[:n.start] + patched + raw[n.start + len(tag[0]):])

    def save(self, path):
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w") as z:
            z.writestr("original.pptx", self.original)
            z.writestr("enepo-manifest.json", json.dumps(
                {"version": 1, "sha256": sha256(self.original).hexdigest(), "changed": sorted(self.changed)}))
            for part, data in self.changed.items():
                z.writestr("changed/" + part, data, zipfile.ZIP_DEFLATED)
        _write_new(path, out.getvalue())

    def export(self, path):
        if not self.changed:
            _write_new(path, self.original)
            return
        out = io.BytesIO()
        with _checked_zip(self.original) as src, zipfile.ZipFile(out, "w") as dst:
            from copy import copy
            dst.comment = src.comment
            for info in src.infolist():
                data = self.changed[info.filename] if info.filename in self.changed else src.read(info)
                dst.writestr(copy(info), data)
        _write_new(path, out.getvalue())


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("source")
    sp = ap.add_subparsers(dest="cmd", required=True)
    for name in ("save", "export"):
        sp.add_parser(name).add_argument("destination")
    sp.add_parser("slides")
    sp.add_parser("targets").add_argument("slide", type=int)
    for name, argnames in (("cell", ("row", "col", "value")), ("text", ("run", "value")), ("move", ("x", "y"))):
        sub = sp.add_parser(name)
        sub.add_argument("slide", type=int)
        sub.add_argument("shape")
        for arg in argnames:
            sub.add_argument(arg, type=str if arg == "value" else int)
        sub.add_argument("destination")
    args = ap.parse_args()
    project = Project.open(args.source)
    if args.cmd == "slides":
        print(json.dumps(project.slides))
    elif args.cmd == "targets":
        print(json.dumps(project.list_targets(args.slide), ensure_ascii=False))
    elif args.cmd in ("save", "export"):
        getattr(project, args.cmd)(args.destination)
    else:
        if args.cmd == "cell":
            project.set_cell(args.slide, args.shape, args.row, args.col, args.value)
        elif args.cmd == "text":
            project.set_text(args.slide, args.shape, args.run, args.value)
        else:
            project.move_picture(args.slide, args.shape, args.x, args.y)
        project.save(args.destination)


if __name__ == "__main__":
    main()
