"""The office-style native workspace. Run via Start-Enepo.cmd."""
from pathlib import Path
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, simpledialog

from enepo_pptx import Project
from enepo_view import SlideView, page_target
from enepo_rail import Rail
from enepo_layout import (load_prefs, save_prefs, configure_layout, ordered_tools,
                          dock_order, sash_positions, remember_sashes)
from enepo_theme import THEMES, apply_theme, toolbar_button
from enepo_tools import TOOL_MAP, compact_context, search_items, valid_page

RED = '#b7462c'
DARK = '#242424'
LINE = '#dddde1'
DESK = '#edeef0'
WHITE = '#ffffff'
FONT = 'Yu Gothic UI'


class Studio:
    def __init__(self, root):
        self.root = root
        self.project = self.view = self.path = None
        self.page = 0
        self.selected = self.editor = self.job = self.drag = None
        self.items = {}
        self.undo_stack, self.redo_stack = [], []
        self.saved = {}
        self.zoom = 100
        self.tool_labels={key: spec.label for key,spec in TOOL_MAP.items()}
        self.prefs=load_prefs(TOOL_MAP, THEMES)
        self.theme=apply_theme(root,self.prefs['theme'],self.prefs['density'])
        root.geometry('1180x760')
        root.minsize(720, 450)
        root.configure(bg=self.theme['bg'])
        root.protocol('WM_DELETE_WINDOW', self.close)
        title = ttk.Frame(root, padding=(14, 7))
        title.pack(fill='x')
        self.brand=ttk.Label(title, text='エネポ', style='Brand.TLabel')
        self.brand.pack(side='left')
        self.filename = tk.StringVar(value='プレゼンテーション')
        ttk.Label(title, textvariable=self.filename).pack(side='left', padx=20)
        ribbon = ttk.Notebook(root)
        ribbon.pack(fill='x')
        home = ttk.Frame(ribbon, padding=(10, 7))
        view = ttk.Frame(ribbon, padding=(10, 7))
        ribbon.add(home, text='ホーム')
        ribbon.add(view, text='表示')
        self.ribbon_actions=ttk.Frame(home)
        self.ribbon_actions.pack(side='left',fill='x',expand=True)
        self.settings_button=toolbar_button(home,'画面設定',self.settings,icon='settings')
        self.settings_button.pack(side='right',padx=4)
        self.refresh_tools()
        toolbar_button(view,'ウィンドウに合わせる',self.fit,icon='fit').pack(side='left', padx=4)
        toolbar_button(view,'ノートの表示／非表示',self.toggle_notes,icon='notes').pack(side='left', padx=4)
        toolbar_button(view,'選択位置の表示／非表示',self.toggle_inspector).pack(side='left', padx=4)
        status = ttk.Frame(root, padding=(10, 4))
        status.pack(side='bottom', fill='x')
        self.status = tk.StringVar(value='PPTX または NPTX を開く')
        ttk.Label(status, textvariable=self.status).pack(side='left')
        self.zoom_label = tk.StringVar(value='100%')
        ttk.Label(status,textvariable=self.zoom_label,width=7).pack(side='right')
        self.scale = ttk.Scale(status, from_=40, to=180, command=self.set_zoom, length=120)
        self.scale.set(100)
        self.scale.pack(side='right', padx=8)
        ttk.Button(status, text='ノート', command=self.toggle_notes).pack(side='right', padx=5)
        self.panes = ttk.Panedwindow(root, orient='horizontal')
        self.panes.pack(fill='both', expand=True)
        self.left = ttk.Frame(self.panes, width=170, padding=(4,5))
        self.center = ttk.Frame(self.panes)
        self.panes.add(self.left, weight=1)
        self.panes.add(self.center, weight=5)
        self.inspector = ttk.Frame(self.panes, width=185, padding=10)
        ttk.Label(self.inspector, text='選択位置', font=(FONT, 11, 'bold')).pack(anchor='w')
        self.inspected = tk.StringVar(value='図形やセルを選択')
        ttk.Label(self.inspector,textvariable=self.inspected,justify='left',wraplength=165).pack(anchor='w',pady=8)
        self.lanes = Rail(self.left, self.thumbnail)
        scroll = ttk.Scrollbar(self.left, command=self.lanes.yview)
        self.lanes.register_scroll(scroll.set)
        scroll.pack(side='right', fill='y')
        self.lanes.pack(fill='both', expand=True)
        self.lanes.bind('<<ListboxSelect>>', self.choose)
        for key in ('Up','Down','Prior','Next','Home','End'):
            self.lanes.bind(f'<{key}>', self.move)
        self.notes_panel = ttk.Frame(self.center, padding=(8,5))
        ttk.Label(self.notes_panel, text='発表者ノート（閲覧）').pack(anchor='w')
        self.notes = tk.Text(self.notes_panel, height=3, relief='flat', wrap='word')
        self.notes.pack(fill='x')
        self.canvas = tk.Canvas(self.center, bg=self.theme['desk'], highlightthickness=0)
        self.canvas.pack(fill='both', expand=True)
        self.canvas.bind('<Configure>',self.queue)
        self.canvas.bind('<Button-1>',self.pick)
        self.canvas.bind('<Double-1>',self.double_edit)
        self.canvas.bind('<B1-Motion>',self.drag_move)
        self.canvas.bind('<ButtonRelease-1>',self.drag_end)
        self.canvas.bind('<F2>',lambda _: self.start_edit())
        for combo, func in (('<Control-o>',self.open),('<Control-s>',self.save),
                            ('<Control-z>',self.undo),('<Control-y>',self.redo),('<Control-f>',self.search),('<Control-g>',self.goto)):
            root.bind(combo, lambda e,f=func: f() if not isinstance(e.widget,tk.Entry) else None)
        root.after_idle(self.initial_layout)

    def thumbnail(self, i):
        return self.view.width, self.view.height, self.view.elements(i)

    def refresh_tools(self):
        for widget in self.ribbon_actions.winfo_children():
            widget.destroy()
        ids=list(ordered_tools(self.prefs,self.tool_labels))
        width=max(420,self.root.winfo_width())
        visible=max(3,(width-190)//96)
        for key in ids[:visible]:
            spec=TOOL_MAP[key]
            toolbar_button(self.ribbon_actions,spec.label,getattr(self,spec.method),
                           icon=spec.icon or None,primary=key=='open').pack(side='left',padx=2)
        if len(ids)>visible:
            more=ttk.Menubutton(self.ribbon_actions,text='その他 ▾')
            menu=tk.Menu(more,tearoff=False)
            for key in ids[visible:]:
                spec=TOOL_MAP[key]
                menu.add_command(label=spec.label,command=getattr(self,spec.method))
            more.configure(menu=menu)
            more.pack(side='left',padx=2)
        self.tool_count=visible

    def initial_layout(self):
        self.apply_layout()
        self.root.bind('<Configure>',self.on_window_resize,add=True)
        self.panes.bind('<ButtonRelease-1>',self.persist_sash,add=True)

    def on_window_resize(self,event):
        if event.widget is self.root and max(3,(event.width-190)//96)!=self.tool_count:
            self.refresh_tools()

    def apply_layout(self):
        for pane in list(self.panes.panes()):
            self.panes.forget(pane)
        widgets={'rail':self.left,'center':self.center,'inspector':self.inspector}
        for name in dock_order(self.prefs):
            self.panes.add(widgets[name],weight=5 if name=='center' else 1)
        self.root.after_idle(self.position_sashes)
        self.set_notes(self.prefs['notes'])
        self.queue()

    def position_sashes(self):
        width=max(1,self.panes.winfo_width())
        if width>=100:
            for i,x in enumerate(sash_positions(self.prefs,width)):
                self.panes.sashpos(i,x)

    def persist(self):
        try:
            self.prefs=save_prefs(self.prefs,TOOL_MAP,THEMES)
        except (ValueError,OSError) as exc:
            self.status.set(f'画面設定を保存できません: {exc}')

    def persist_sash(self,event):
        if self.panes.identify(event.x,event.y) in ('',None):
            return
        width=max(1,self.panes.winfo_width())
        positions=tuple(self.panes.sashpos(i) for i in range(len(self.panes.panes())-1))
        self.prefs=remember_sashes(self.prefs,width,positions)
        self.persist()

    def settings(self):
        result=configure_layout(self.root,self.prefs,self.tool_labels,THEMES)
        if result is None:
            return
        self.prefs=result
        self.theme=apply_theme(self.root,result['theme'],result['density'])
        self.canvas.configure(bg=self.theme['desk'])
        self.refresh_tools()
        self.apply_layout()
        self.persist()

    def set_zoom(self,value):
        self.zoom = int(float(value))
        self.zoom_label.set(str(self.zoom)+'%')
        self.queue()

    def fit(self):
        self.scale.set(100)
        self.set_zoom(100)

    def set_notes(self, shown):
        if shown and not self.notes_panel.winfo_manager():
            self.notes_panel.pack(side='bottom',fill='x', before=self.canvas)
            self.update_notes()
        elif not shown and self.notes_panel.winfo_manager():
            self.notes_panel.pack_forget()

    def toggle_notes(self):
        self.prefs['notes']=not self.prefs['notes']
        self.set_notes(self.prefs['notes'])
        self.persist()

    def toggle_inspector(self):
        self.prefs['inspector']=not self.prefs['inspector']
        self.apply_layout()
        self.persist()

    def update_notes(self):
        self.notes.config(state='normal')
        self.notes.delete('1.0','end')
        if self.project and self.project.slides:
            self.notes.insert('1.0',self.view.notes(self.page) or 'ノートなし')
        self.notes.config(state='disabled')

    def change_page(self,i):
        if not self.project or i is None or (self.editor and not self.finish_edit()):
            return
        self.page = i
        self.selected = None
        self.lanes.selection_clear(0,'end')
        self.lanes.selection_set(i)
        self.lanes.activate(i)
        self.lanes.selection_anchor(i)
        self.lanes.see(i)
        if self.notes_panel.winfo_manager():
            self.update_notes()
        self.queue()

    def choose(self,_):
        sel = self.lanes.curselection()
        if sel and sel[0] != self.page:
            self.change_page(sel[0])
            if sel[0] != self.page:
                self.lanes.selection_clear(0,'end')
                self.lanes.selection_set(self.page)
                self.lanes.activate(self.page)
                self.lanes.see(self.page)

    def move(self,e):
        if self.project:
            count = len(self.project.slides)
            jump = max(1,self.lanes.winfo_height()//self.lanes.stride)
            delta = {'Up':-1,'Down':1,'Prior':-jump,'Next':jump,'Home':-count,'End':count}[e.keysym]
            self.change_page(page_target(self.page,count,delta))
        return 'break'

    def queue(self,_=None):
        if self.job is None:
            self.job = self.root.after_idle(self.draw)

    def draw(self):
        self.job = None
        if self.editor:
            return
        c = self.canvas
        c.delete('all')
        self.items.clear()
        if not self.project or not self.project.slides:
            c.create_text(max(1,c.winfo_width())/2,max(1,c.winfo_height())/2,
                          text='プレゼンテーションを開く',fill=self.theme['muted'],font=(self.theme['font'],17))
            return
        cw,ch = c.winfo_width(),c.winfo_height()
        w,h = self.view.width,self.view.height
        self.factor = max(1e-8,min((cw-64)/w,(ch-52)/h)*self.zoom/100)
        sw,sh = w*self.factor,h*self.factor
        self.origin = (cw-sw)/2,(ch-sh)/2
        x,y = self.origin
        c.create_rectangle(x+3,y+4,x+sw+3,y+sh+4,fill=self.theme['shadow'],outline='')
        c.create_rectangle(x,y,x+sw,y+sh,fill=WHITE,outline=self.theme['line'])
        try:
            content = self.view.elements(self.page)
        except Exception as exc:
            c.create_text(cw/2,ch/2,text='このページのプレビューは未対応です',fill=RED)
            self.status.set(str(exc))
            return
        for item in content:
            self.draw_item(item)
        self.update_status()

    def draw_item(self,item):
        c = self.canvas
        x,y = self.origin
        xx,yy,w,h = item.box
        f = self.factor
        left,top = x+xx*f,y+yy*f
        right,bottom = left+w*f,top+h*f
        kind = item.key[0]
        bg = {'cell':WHITE,'image':'#f0f2f5','shape':'#f5f5f8','object':'#f2f2f2'}.get(kind,'')
        active = item.key == self.selected
        rect = c.create_rectangle(left,top,right,bottom,fill=bg, width=2 if active else 1,
                                  outline=self.theme['accent'] if active else ('#ccd0d5' if kind != 'text' else ''))
        self.items[rect] = (item,(left,top,right,bottom))
        if item.text:
            pt = max(7, min(68, round(item.pt*12_700*f)))
            max_lines = max(1, int((bottom-top-4)/(pt*1.4)))
            label = '\n'.join(item.text.split('\n')[:max_lines])
            txt = c.create_text(left+min(5,w*f/5),top+3,text=label,anchor='nw',fill=DARK,
                                width=max(1,int(right-left-10)),font=(self.theme['font'],-pt))
            self.items[txt] = self.items[rect]
        if active:
            c.create_rectangle(left,top,right,bottom,outline=self.theme['accent'],width=2,tags='selection')

    def hit(self,e):
        for obj in reversed(self.canvas.find_overlapping(e.x-1,e.y-1,e.x+1,e.y+1)):
            if obj in self.items:
                return self.items[obj][0]
        return None

    def pick(self,e):
        if self.editor and not self.finish_edit():
            return 'break'
        self.canvas.focus_set()
        item = self.hit(e)
        self.selected = item.key if item else None
        self.drag = (item,e.x,e.y) if item and item.key[0]=='image' else None
        self.queue()

    def double_edit(self,e):
        item = self.hit(e)
        if item:
            self.selected = item.key
            self.start_edit()
        return 'break'

    def drag_move(self,e):
        if not self.drag:
            return
        item,sx,sy=self.drag
        bb=next((bb for it,bb in self.items.values() if it.key==item.key),None)
        if bb:
            dx,dy=e.x-sx,e.y-sy
            self.canvas.delete('drag')
            x,y,r,b=bb
            self.canvas.create_rectangle(x+dx,y+dy,r+dx,b+dy,outline=self.theme['accent'],width=2,dash=(4,2),tags='drag')

    def drag_end(self,e):
        if not self.drag:
            return
        item,sx,sy=self.drag
        self.drag=None
        dx,dy=e.x-sx,e.y-sy
        self.canvas.delete('drag')
        if max(abs(dx),abs(dy)) < 3:
            return
        x,y,*_=item.box
        self.apply(lambda: self.project.move_picture(self.page,item.key[1],
                                  round(x+dx/self.factor),round(y+dy/self.factor)))

    def update_status(self):
        if self.project:
            dirty = self.saved != self.project.changed
            self.filename.set(self.path.name + ('  •  未保存' if dirty else ''))
            self.status.set(f'スライド {self.page+1} / {len(self.project.slides)}')
            item = next((item for item,_ in self.items.values() if item.key == self.selected),None)
            if item:
                x,y,w,h=item.box
                self.inspected.set(f'X　{x/360000:.2f} cm\nY　{y/360000:.2f} cm\n幅　{w/360000:.2f} cm\n高　{h/360000:.2f} cm')
            else:
                self.inspected.set('図形やセルを選択')

    def goto(self):
        if not self.project:
            return
        value=simpledialog.askstring('ページ移動','ページ番号',parent=self.root)
        if value is not None:
            try: self.change_page(valid_page(value,len(self.project.slides)))
            except ValueError as exc: self.status.set(str(exc))

    def search(self):
        if not self.project or (self.editor and not self.finish_edit()):
            return
        q=simpledialog.askstring('スライド内検索','文字列',parent=self.root)
        if not q or not q.strip():
            return
        try:
            found=search_items(self.view,q)
        except Exception as exc:
            self.status.set(f'検索できないページがあります: {exc}')
            return
        if not found:
            self.status.set('一致する本文・表セルはありません')
            return
        win=tk.Toplevel(self.root)
        win.transient(self.root)
        win.title('検索結果')
        tree=ttk.Treeview(win,show='headings',columns=('page','text'),selectmode='browse',height=12)
        tree.heading('page',text='ページ')
        tree.heading('text',text='本文・表セル（最大60件）')
        tree.column('page',width=60,stretch=False)
        tree.column('text',width=400)
        scroll=ttk.Scrollbar(win,command=tree.yview)
        tree.configure(yscrollcommand=scroll.set)
        scroll.pack(side='right',fill='y')
        tree.pack(fill='both',expand=True)
        for i,(page,_,preview) in enumerate(found):
            tree.insert('','end',iid=str(i),values=(page+1,preview))
        def select(_=None):
            picked=tree.selection()
            if picked:
                i,key,_=found[int(picked[0])]
                win.destroy()
                self.change_page(i)
                self.selected=key
                self.queue()
        tree.selection_set('0')
        tree.bind('<Double-1>',select)
        tree.bind('<Return>',select)
        tree.focus_set()

    def copy_context(self):
        if not self.project:
            return
        if self.editor and not self.finish_edit():
            return
        try:
            packet=compact_context(self.view,self.page,self.selected)
        except ValueError as exc:
            self.status.set(str(exc))
            return
        self.root.clipboard_clear()
        self.root.clipboard_append(packet)
        scope='選択中の項目' if self.selected else 'このページのみ'
        self.status.set(f'{scope}をコピー: {len(packet.encode("utf-8")):,} bytes（外部送信なし）')

    def start_edit(self):
        if self.editor or not self.project or not self.selected:
            return
        try:
            value = self.view.selected_text(self.page,self.selected)
            _,bb = next((it,bb) for it,bb in self.items.values() if it.key == self.selected)
        except (ValueError,StopIteration) as exc:
            self.status.set(str(exc) or '本文または表セルを選択してください')
            return
        e = tk.Entry(self.canvas, relief='solid', bd=1, font=(self.theme['font'],11))
        e.insert(0,value)
        e.selection_range(0,'end')
        x,y,r,b=bb
        win=self.canvas.create_window(max(0,x),max(0,y),anchor='nw',width=max(100,int(r-x)),window=e)
        self.editor=(e,win,self.selected)
        e.bind('<Return>',lambda _: (self.finish_edit(),'break')[1])
        e.bind('<Escape>',lambda _: (self.end_editor(),'break')[1])
        e.focus_set()

    def end_editor(self):
        if self.editor:
            e,win,_=self.editor
            self.canvas.delete(win)
            e.destroy()
            self.editor=None
            self.canvas.focus_set()
            self.queue()

    def finish_edit(self):
        if not self.editor:
            return True
        e,_,key=self.editor
        if self.apply(lambda:self.view.change(self.page,key,e.get())):
            self.end_editor()
            return True
        return False

    def apply(self,action):
        part=self.project.slides[self.page]
        before=self.project.changed.get(part)
        try:
            action()
        except Exception as exc:
            self.status.set(f'保存内容は変更していません: {exc}')
            return False
        after=self.project.changed.get(part)
        if before != after:
            self.undo_stack.append((self.page,part,before,after))
            del self.undo_stack[:-30]
            self.redo_stack.clear()
        self.queue()
        self.lanes.queue()
        return True

    def history(self,undo):
        src,dst=(self.undo_stack,self.redo_stack) if undo else (self.redo_stack,self.undo_stack)
        if not src or self.editor:
            return
        record=src.pop()
        page,part,before,after=record
        raw=before if undo else after
        if raw is None:
            self.project.changed.pop(part,None)
        else:
            self.project.changed[part]=raw
        dst.append(record)
        self.change_page(page)

    def undo(self): self.history(True)
    def redo(self): self.history(False)

    def permit(self):
        return not self.project or (self.finish_edit() and
               (self.saved == self.project.changed or messagebox.askyesno('未保存の変更','NPTXに保存していない変更を破棄しますか？')))

    def close(self):
        if self.permit():
            self.root.destroy()

    def open(self):
        if not self.permit():
            return
        path=filedialog.askopenfilename(filetypes=[('PPTX / NPTX','*.pptx *.nptx')])
        if not path:
            return
        try:
            p=Project.open(path)
            v=SlideView(p)
        except Exception as exc:
            messagebox.showerror('ファイルを開けません',str(exc))
            return
        self.project,self.view,self.path=p,v,Path(path)
        self.saved = dict(p.changed)
        self.undo_stack.clear()
        self.redo_stack.clear()
        self.lanes.set_count(len(p.slides))
        self.change_page(0 if p.slides else None)

    def output(self,ext):
        if not self.project or not self.finish_edit():
            return
        path=filedialog.asksaveasfilename(defaultextension=ext,filetypes=[(ext[1:].upper(),f'*{ext}')])
        if not path:
            return
        try:
            (self.project.save if ext=='.nptx' else self.project.export)(path)
        except Exception as exc:
            messagebox.showerror('新規保存できません',str(exc))
            return
        if ext=='.nptx':
            self.path=Path(path)
            self.saved=dict(self.project.changed)
        self.update_status()
        self.status.set(f'保存しました: {Path(path).name}')

    def save(self): self.output('.nptx')
    def export(self): self.output('.pptx')


if __name__ == '__main__':
    root=tk.Tk()
    root.title('エネポ')
    Studio(root)
    root.mainloop()
