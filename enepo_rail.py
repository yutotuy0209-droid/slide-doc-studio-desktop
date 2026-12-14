"""Virtualized, theme-aware slide rail. Thumbnails only use model geometry."""
import tkinter as tk
from enepo_theme import current


class Rail(tk.Canvas):
    stride = 103

    def __init__(self, master, preview):
        super().__init__(master, width=150, highlightthickness=0, borderwidth=0,
                         takefocus=True, yscrollincrement=1)
        self.preview = preview
        self.count, self.current, self.active, self.anchor = 0, None, None, None
        self.scroll_callback = self.job = None
        self._rows = {}
        self._wheel_remainder = 0.
        self.bind('<Configure>', self.resize)
        self.bind('<Button-1>', self.click)
        self.bind('<MouseWheel>', self.wheel)
        self.bind('<Button-4>', lambda _: self.yview_scroll(-46,'units'))
        self.bind('<Button-5>', lambda _: self.yview_scroll(46,'units'))
        self.bind('<FocusIn>', self.queue)
        self.bind('<FocusOut>', self.queue)
        self._theme_token = self._root().bind('<<EnepoThemeChanged>>',self.restyle,add='+')
        self.configure(yscrollcommand=self.on_scroll)
        self.restyle()

    def destroy(self):
        if self.job is not None:
            self.after_cancel(self.job)
        self._root().unbind('<<EnepoThemeChanged>>',self._theme_token)
        super().destroy()

    def restyle(self,event=None):
        self.p = current(self)
        self.configure(background=self.p['bg'])
        self.resize()

    def resize(self,event=None):
        width = self.winfo_width()
        scale = self.p['scale']
        margin = round({'compact':12,'normal':18,'roomy':24}[self.p['density']]*scale)
        self.gutter = round((24+max(1,len(str(self.count)))*4)*scale)
        self.padding = margin//2
        self.stride = round(min(145*scale,max(44*scale,(width-self.gutter-8)*.75)))+margin
        self.delete('all')
        self._rows.clear()
        self.configure(scrollregion=(0,0,max(1,width),max(1,self.count*self.stride)))
        if self.current is not None:
            self.see(self.current)
        self.queue()

    def register_scroll(self, callback):
        self.scroll_callback = callback

    def on_scroll(self,*args):
        if self.scroll_callback:
            self.scroll_callback(*args)
        self.queue()

    def queue(self,event=None):
        if self.job is None:
            self.job=self.after_idle(self.paint)

    def set_count(self,count):
        self.count=count
        self.current=self.active=self.anchor=None
        self.resize()
        self.yview_moveto(0)

    def selection_clear(self,*_):
        self.current=None
        self.queue()

    def selection_set(self,i):
        if 0<=i<self.count:
            self.current=self.active=self.anchor=i
            self.queue()

    def selection_anchor(self,i): self.anchor=i
    def activate(self,i): self.active=i

    def curselection(self):
        return () if self.current is None else (self.current,)

    def see(self,index):
        y=self.canvasy(0)
        start,end=index*self.stride,(index+1)*self.stride
        height=self.winfo_height()
        if start<y or height<self.stride:
            self.yview_moveto(start/max(1,self.count*self.stride))
        elif end>y+height:
            self.yview_moveto((end-height)/max(1,self.count*self.stride))
        self.queue()

    def wheel(self,e):
        self._wheel_remainder -= e.delta*self.stride/240
        pixels=int(self._wheel_remainder)
        self._wheel_remainder-=pixels
        self.yview_scroll(pixels,'units')
        return 'break'

    def click(self,e):
        i=int(self.canvasy(e.y))//self.stride
        if 0<=i<self.count:
            self.focus_set()
            self.selection_set(i)
            self.event_generate('<<ListboxSelect>>')

    def paint(self):
        self.job=None
        top=max(0,int(self.canvasy(0))//self.stride)
        end=min(self.count,top+2+self.winfo_height()//self.stride)
        for i in tuple(self._rows):
            if not top<=i<end:
                self.delete(f'row{i}')
                del self._rows[i]
        focused=self.focus_get() is self
        for i in range(top,end):
            try:
                sw,sh,pieces=self.preview(i)
            except Exception:
                sw,sh,pieces=4,3,()
            old=self._rows.get(i)
            # SlideView retains each list until that individual slide is edited.
            state=(i==self.current, focused and i==self.current,sw,sh)
            if old and old[0] is pieces and old[1]==state:
                continue
            self._rows[i]=(pieces,state)
            self._paint_row(i,pieces,*state)

    def _paint_row(self,i,pieces,chosen,focused,sw,sh):
        tag=f'row{i}'
        self.delete(tag)
        p=self.p
        y=i*self.stride
        width=self.winfo_width()
        if chosen:
            self.create_rectangle(0,y+1,width,y+self.stride-1,fill=p['selected'],outline='',tags=tag)
            self.create_rectangle(0,y+1,3,y+self.stride-1,fill=p['accent'],outline='',tags=tag)
        self.create_text(self.gutter/2+1,y+self.padding+8,text=str(i+1),
                         fill=p['accent'] if chosen else p['muted'],
                         font=(p['font'],9,'bold' if chosen else 'normal'),tags=tag)
        if width<self.gutter+18:
            return
        aw=width-self.gutter-8
        ah=self.stride-self.padding*2
        f=min(aw/sw,ah/sh)
        x=self.gutter+(aw-sw*f)/2
        y+=(self.stride-sh*f)/2
        r,b=x+sw*f,y+sh*f
        self.create_rectangle(x+1,y+2,r+1,b+2,fill=p['shadow'],outline='',tags=tag)
        self.create_rectangle(x,y,r,b,fill=p['surface'],outline='',tags=tag)
        for item in pieces[:90]:
            a,d,w,h=item.box
            x1,y1=max(x,x+a*f),max(y,y+d*f)
            x2,y2=min(r,x+(a+w)*f),min(b,y+(d+h)*f)
            if x2<=x1 or y2<=y1:
                continue
            if item.key[0]=='text':
                for k in range(min(3,max(1,len(item.text)//25+1))):
                    pos=y1+2+k*3
                    if pos<=y2:
                        self.create_line(x1,pos,x1+(x2-x1)*(1-.15*k),pos,fill=p['muted'],tags=tag)
            else:
                bg=p['shadow'] if item.key[0]=='image' else p['desk']
                self.create_rectangle(x1,y1,x2,y2,fill=bg,outline=p['line'],tags=tag)
        self.create_rectangle(x,y,r,b,outline=p['accent'] if chosen else p['line'],
                              width=2 if chosen else 1,tags=tag)
        if focused:
            self.create_rectangle(x-3,y-3,r+3,b+3,outline=p['text'],dash=(2,2),tags=tag)
