"""Measure model access only. Never opens a real file, GUI or Office.

python benchmark_editor.py [--repeats 7]
Requires python-pptx only to construct the synthetic PPTX, in memory.
"""
from argparse import ArgumentParser
from io import BytesIO
from statistics import median
from time import perf_counter

from enepo_pptx import Project
from enepo_view import SlideView


def fixture():
    from pptx import Presentation
    from pptx.util import Inches
    doc = Presentation()
    for index in range(43):
        slide = doc.slides.add_slide(doc.slide_layouts[6])
        heading = slide.shapes.add_textbox(Inches(1), Inches(.25), Inches(8), Inches(.5))
        heading.text = f'例題 {index+1}'
        slide.notes_slide.notes_text_frame.text = f'説明 {index+1}'
        if index == 2:
            key = ('text', str(heading.shape_id), 1)
            table = slide.shapes.add_table(24, 12, Inches(1), Inches(1), Inches(8), Inches(6))
            for row, cells in enumerate(table.table.rows):
                for col, cell in enumerate(cells.cells):
                    cell.text = str(row*12+col)
    buf = BytesIO()
    doc.save(buf)
    return buf.getvalue(), key


class CountingProject(Project):
    reads = 0

    def _read(self, part):
        self.reads += 1
        return super()._read(part)


class Before(SlideView):
    """The two narrow hot paths in v0.2, in isolation."""
    def notes(self, index):
        return self._read_notes(index) if hasattr(self, '_read_notes') else super().notes(index)

    def selected_text(self, index, key):
        next(t for t in self.elements(index) if t.key == key)
        target = next(t for t in self.project.list_targets(index) if t['id'] == key[1])
        return target['runs'][0]


class NotesOnly(Before):
    notes = SlideView.notes


def sample(cls, raw, key):
    project = CountingProject(raw)
    view = cls(project)
    view.elements(2)  # The heading is already visible on the editing surface.
    project.reads = 0
    t0 = perf_counter()
    notes = [view.notes(i) for i in (*range(43), *reversed(range(43)))]
    t1 = perf_counter()
    notes_reads = project.reads
    selected = [view.selected_text(2, key) for _ in range(8)]
    t2 = perf_counter()
    if selected != ['例題 3']*8 or notes != [f'説明 {i+1}' for i in (*range(43), *reversed(range(43)))]:
        raise ValueError('benchmark attempted work differs')
    return (t1-t0)*1000, (t2-t1)*1000, notes_reads, project.reads-notes_reads


def main():
    args = ArgumentParser(description=__doc__)
    args.add_argument('--repeats', type=int, default=7, choices=range(1, 51))
    n = args.parse_args().repeats
    raw, key = fixture()
    variants = [Before, NotesOnly, SlideView]
    data = {cls: [] for cls in variants}
    for i in range(n+1):
        for cls in variants[i%3:] + variants[:i%3]:
            measurement = sample(cls, raw, key)
            if i:  # skip a warmup pass for each variant
                data[cls].append(measurement)
    print(f'Synthetic model only; median of {n} runs, no GUI or user data')
    print('43 notes forward + reverse; 8 heading selections on slide 3 (24x12 table)')
    for cls in variants:
        a, b, c, d = map(median, zip(*data[cls]))
        print(f'{cls.__name__:10} notes {a:.3f} ms ({c:g} XML reads), '
              f'select {b:.4f} ms ({d:g} XML reads)')


if __name__ == '__main__':
    main()
