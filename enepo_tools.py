"""Built-in ENEPO actions: explicit, local-only and schema-driven."""
from dataclasses import dataclass
import json
import re
import unicodedata


@dataclass(frozen=True)
class Tool:
    id: str
    label: str
    method: str
    icon: str = ''


TOOLS = (
    Tool('open','開く','open','open'),
    Tool('save','NPTX保存','save','save'),
    Tool('export','PPTX出力','export','export'),
    Tool('undo','元に戻す','undo','undo'),
    Tool('redo','やり直す','redo','redo'),
    Tool('edit','編集','start_edit','edit'),
    Tool('search','検索','search','search'),
    Tool('context','範囲をコピー','copy_context','copy'),
    Tool('goto','ページ移動','goto','goto'),
)
TOOL_MAP = {tool.id: tool for tool in TOOLS}


def normalized(s):
    return unicodedata.normalize('NFKC',s).casefold()


def search_items(view, query, limit=60):
    q=normalized(query).strip()
    if not q:
        return []
    results=[]
    for page in range(len(view.project.slides)):
        for item in view.elements(page):
            i=normalized(item.text).find(q)
            if i>=0:
                display=' '.join(item.text.split())
                results.append((page,item.key,display[:100]))
                if len(results)>=limit:
                    return results
    return results


def compact_context(view, page, key=None, limit=16_384):
    """Plain JSON only; no notes, media, file paths or external relationships."""
    data={'slide':page+1}
    targets=[]
    for item in view.elements(page):
        if key is not None and item.key!=key:
            continue
        if item.key[0] not in ('text','cell') or not item.text:
            continue
        record={'id':item.key[1], 'text':item.text}
        if item.key[0]=='cell':
            record.update(row=item.key[2]+1,col=item.key[3]+1)
        targets.append(record)
    data['text']=targets
    result=json.dumps(data,ensure_ascii=False,separators=(',',':'))
    if len(result.encode('utf-8'))>limit:
        raise ValueError('選択範囲が上限を超えました。セルか文字枠を1つ選んでください。')
    if not targets:
        raise ValueError('選択範囲にコピーできる本文や表セルがありません。')
    return result


def valid_page(s,count):
    if not re.fullmatch('[0-9]{1,6}',s.strip()):
        raise ValueError('半角数字でページを指定してください。')
    n=int(s)
    if not 1<=n<=count:
        raise ValueError(f'1～{count}ページを指定してください。')
    return n-1
