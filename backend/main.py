from __future__ import annotations
import io, json, os, re, secrets, zipfile
from functools import lru_cache
from copy import deepcopy
from pathlib import Path
from docx.shared import Cm, Pt, Twips, RGBColor
from docx.text.run import Run
from typing import Optional
from fastapi import FastAPI, UploadFile, File, Form, HTTPException, Body, Header, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_TAB_ALIGNMENT, WD_TAB_LEADER
from docx.enum.style import WD_STYLE_TYPE
from docx.text.paragraph import Paragraph
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from lxml import etree

ROOT = Path(__file__).resolve().parents[1]
DICT_PATH = ROOT / 'data/talib_custom_dict.json'
TEMPLATES_PATH = ROOT / 'data/talib_templates.json'
DICT = json.loads(DICT_PATH.read_text(encoding='utf-8'))
TEMPLATES = json.loads(TEMPLATES_PATH.read_text(encoding='utf-8'))
_THAI_TRIE = None
app = FastAPI(title='Talib Club Book Formatter', version='1.0.0')
ALLOWED_ORIGINS=[x.strip() for x in os.getenv('CORS_ORIGINS','http://localhost:5173,http://127.0.0.1:5173').split(',') if x.strip()]
ADMIN_TOKEN=os.getenv('TALIB_ADMIN_TOKEN','').strip()
MAX_UPLOAD_MB=max(1,int(os.getenv('MAX_UPLOAD_MB','25')))
MAX_UPLOAD_BYTES=MAX_UPLOAD_MB*1024*1024
app.add_middleware(CORSMiddleware, allow_origins=ALLOWED_ORIGINS, allow_methods=['GET','POST','PUT','OPTIONS'], allow_headers=['Authorization','Content-Type'])

def require_admin(authorization: Optional[str]=Header(default=None)):
    if not ADMIN_TOKEN:
        if os.getenv('RENDER_EXTERNAL_URL'):
            raise HTTPException(503,'Admin token is not configured')
        return
    provided=authorization[7:].strip() if authorization and authorization.lower().startswith('bearer ') else ''
    if not secrets.compare_digest(provided,ADMIN_TOKEN): raise HTTPException(401,'Admin token is missing or invalid')

async def read_docx_upload(file: UploadFile) -> bytes:
    if not file.filename.lower().endswith('.docx'): raise HTTPException(400,'Upload a .docx file')
    raw=await file.read(MAX_UPLOAD_BYTES+1)
    if len(raw)>MAX_UPLOAD_BYTES: raise HTTPException(413,f'ไฟล์มีขนาดเกิน {MAX_UPLOAD_MB} MB')
    return raw

THEME_FONTS=('asciiTheme','hAnsiTheme','eastAsiaTheme','cstheme')

def set_rpr(rpr, size, bold=None, italic=None, arabic=False, font_name=None):
    name=font_name or ('KFGQPC Uthmanic Script HAFS' if arabic else 'TH SarabunPSK')
    fonts=rpr.find(qn('w:rFonts'))
    if fonts is None: fonts=OxmlElement('w:rFonts'); rpr.insert(0,fonts)
    for attr in THEME_FONTS: fonts.attrib.pop(qn('w:'+attr),None)
    for key in ('ascii','hAnsi','cs','eastAsia'): fonts.set(qn('w:'+key),name)
    for tag in ('sz','szCs'):
        el=rpr.find(qn('w:'+tag))
        if el is None: el=OxmlElement('w:'+tag); rpr.append(el)
        el.set(qn('w:val'),str(round(float(size)*2)))
    if bold is not None:
        for tag in ('b','bCs'):
            el=rpr.find(qn('w:'+tag))
            if el is None: el=OxmlElement('w:'+tag); rpr.append(el)
            if bold: el.attrib.pop(qn('w:val'),None)
            else: el.set(qn('w:val'),'0')
    if italic is not None:
        for tag in ('i','iCs'):
            el=rpr.find(qn('w:'+tag))
            if el is None: el=OxmlElement('w:'+tag); rpr.append(el)
            if italic: el.attrib.pop(qn('w:val'),None)
            else: el.set(qn('w:val'),'0')
    lang=rpr.find(qn('w:lang'))
    if lang is None: lang=OxmlElement('w:lang'); rpr.append(lang)
    language='ar-SA' if arabic else 'th-TH'
    for key in ('val','eastAsia','bidi'): lang.set(qn('w:'+key),language)

def set_font(run, size=15, bold=None, arabic=False, italic=None):
    run.font.name='KFGQPC Uthmanic Script HAFS' if arabic else 'TH SarabunPSK'
    run.font.size=Pt(size)
    if bold is not None: run.bold=bold
    if italic is not None: run.italic=italic
    set_rpr(run._element.get_or_add_rPr(),size,run.bold,run.italic,arabic)

def set_style_font(style,size,bold=None):
    style.font.name='TH SarabunPSK'; style.font.size=Pt(size)
    if bold is not None: style.font.bold=bold
    set_rpr(style._element.get_or_add_rPr(),size,style.font.bold,style.font.italic,False)

def add_bidi(run):
    rpr=run._element.get_or_add_rPr()
    if rpr.find(qn('w:rtl')) is None: rpr.append(OxmlElement('w:rtl'))
    if rpr.find(qn('w:cs')) is None: rpr.append(OxmlElement('w:cs'))

def clean_arabic(s):
    s=s.replace('{','﴿').replace('}','﴾')
    return re.sub(r'[،؛؟:.—()]','',s)

@lru_cache(maxsize=32768)
def segmented(s):
    """Insert Thai break hints while keeping configured phrases together."""
    thai_re=r'[\u0E01-\u0E3A\u0E40-\u0E4E]+'
    s=re.sub(r'\u200b+(?=[^\u0E01-\u0E3A\u0E40-\u0E4E])','',s)
    s=re.sub(r'(?<=[^\u0E01-\u0E3A\u0E40-\u0E4E])\u200b+','',s)
    protected=[]
    keep_together=list(DICT.get('proper_names',[]))+list(DICT.get('keep_together_phrases',[]))
    for i,phrase in enumerate(sorted(set(keep_together),key=len,reverse=True)):
        if phrase and phrase in s:
            marker=f'\ue000{i}\ue001'
            s=s.replace(phrase,marker)
            protected.append((marker,phrase))
    for abbr in sorted(DICT.get('abbreviations',[]),key=len,reverse=True):
        s=re.sub(re.escape(abbr)+r'\s+',abbr+'\u00a0',s)
    try:
        from pythainlp.tokenize import word_tokenize
        from pythainlp.util import Trie
        from pythainlp.corpus.common import thai_words
        global _THAI_TRIE
        if _THAI_TRIE is None:
            words=set(thai_words())
            words.update(DICT.get('islamic_terms',[])+DICT.get('compound_words',[])+DICT.get('proper_names',[]))
            _THAI_TRIE=Trie(words)
        def tokenize(pure):
            tokens=word_tokenize(pure,engine='newmm',custom_dict=_THAI_TRIE)
            prefixes=DICT.get('bound_prefixes',[])
            for _ in range(2):
                out=[]; i=0
                while i<len(tokens):
                    token=tokens[i]
                    if token in prefixes and i+1<len(tokens) and re.fullmatch(thai_re,tokens[i+1]):
                        token+=tokens[i+1]; i+=1
                    out.append(token); i+=1
                tokens=out
            return '\u200b'.join(tokens)
        joined=re.sub(thai_re,lambda m:tokenize(m.group()),s)
    except Exception: joined=s
    for marker,phrase in protected:
        # FEFF is a zero-width no-break character honored by Word's Thai
        # line breaker. ZWSP at each edge lets the intact phrase move as a unit.
        protected_text='\ufeff'.join(phrase.replace(' ','\u00a0'))
        joined=joined.replace(marker,'\u200b'+protected_text+'\u200b')
    for a,b in DICT.get('explicit_fixes',{}).items(): joined=joined.replace(a,b)
    return joined

def set_jc(p, value):
    ppr=p._p.get_or_add_pPr(); old=ppr.find(qn('w:jc'))
    if old is not None: ppr.remove(old)
    jc=OxmlElement('w:jc'); jc.set(qn('w:val'),value); ppr.append(jc)

def strip_wordwrap(p):
    ppr=p._p.get_or_add_pPr()
    for el in ppr.findall(qn('w:wordWrap')): ppr.remove(el)

BLOCK_TYPES=('cover_title','cover_metadata','heading_1','heading_2','toc_entry','quote_wahy','quote_general','quote_source','qa_question','arabic_block','callout_body','list_item','table_header','table_description','bibliography','book_title','footnote','body')

def effective_alignment(p):
    alignments={
        0:'left',1:'center',2:'right',3:'both',4:'distribute',
        5:'mediumKashida',7:'highKashida',8:'lowKashida',9:'thaiDistribute',
    }
    direct=p._p.pPr
    if direct is not None:
        jc=direct.find(qn('w:jc'))
        if jc is not None: return jc.get(qn('w:val')) or 'left'
    try:
        style=p.style
        while style is not None:
            if style.paragraph_format.alignment is not None:
                return alignments.get(int(style.paragraph_format.alignment),'left')
            style=style.base_style
    except Exception: pass
    return 'left'

def _paragraph_id(p, top_index=None, table_path=None):
    if table_path is None: return f'p:{top_index}'
    return 't:'+':'.join(map(str,table_path))

def walk_paragraphs(doc):
    for i,p in enumerate(doc.paragraphs): yield f'p:{i}',p,False
    def cell_paragraphs(cell,path):
        for pi,p in enumerate(cell.paragraphs): yield f't:{path}:p:{pi}',p,True
        for ti,table in enumerate(cell.tables):
            for ri,row in enumerate(table.rows):
                for ci,subcell in enumerate(row.cells):
                    yield from cell_paragraphs(subcell,f'{path}:t:{ti}:r:{ri}:c:{ci}')
    for ti,table in enumerate(doc.tables):
        for ri,row in enumerate(table.rows):
            for ci,cell in enumerate(row.cells):
                yield from cell_paragraphs(cell,f'{ti}:r:{ri}:c:{ci}')

def classify_paragraph(p, idx, in_table=False, is_header=False, first_cover=False, bibliography=False, cover_region=False, first_body_heading=None):
    text=p.text.strip(); style=(p.style.name if p.style else '').lower(); align=effective_alignment(p)
    ppr=p._p.pPr; xml=p._p.xml
    if not text: return 'body',0.35
    outline=ppr.find(qn('w:outlineLvl')) if ppr is not None else None
    if 'heading 1' in style or 'heading1' in style or (outline is not None and outline.get(qn('w:val'))=='0'): return 'heading_1',.99
    if 'heading 2' in style or 'heading2' in style or (outline is not None and outline.get(qn('w:val'))=='1'): return 'heading_2',.99
    if 'bibliography' in style or 'บรรณานุกรม' in text[:45] or 'แหล่งอ้างอิง' in text[:45]: return 'bibliography',.97
    if re.match(r'^\[\d+\]\s+\S',text): return 'footnote',.9
    if 'toc' in style or 'สารบัญ'==text or ('\t' in p.text and re.search(r'\t\s*\d+\s*$',p.text)): return 'toc_entry',.95
    if re.match(r'^(?:Q\s*[:：]|คำถาม(?:ที่)?\s*\d*|ถาม\s*[:：])',text,re.I): return 'qa_question',.9
    if text.startswith(('—','–')) or re.match(r'^(?:ที่มา|อ้างอิง|รายงานโดย)\s*[:：]',text): return 'quote_source',.94
    shd=ppr.find(qn('w:shd')) if ppr is not None else None
    fill=(shd.get(qn('w:fill')) or '').upper() if shd is not None else ''
    if fill in ('FAF6EE','FFF2CC','FCE4D6'): return 'callout_body',.95
    if re.fullmatch(r'[\u0600-\u06ff\u0750-\u077f\u08a0-\u08ff\s۞﴿﴾ﷺ]+',text): return 'arabic_block',.97
    if in_table and is_header: return 'table_header',.9
    if in_table and len(text)>25: return 'table_description',.85
    if 'list' in style or (ppr is not None and ppr.find(qn('w:numPr')) is not None): return 'list_item',.91
    if 'quote' in style or (ppr is not None and ppr.find(qn('w:pBdr')) is not None): return 'quote_wahy' if re.search(r'[\u0E00-\u0E7F]',text) else 'quote_general',.72
    if re.search(r'[\u0E00-\u0E7F]',text) and re.match(r'^(?:คำตอบ|ตอบ)\s*[:：]',text): return 'quote_general',.72
    if first_cover and (align=='center' or 'title' in style or (len(text)>=12 and not re.search(r'[.!?。！？]$',text) and text not in ('บทนำ','เกริ่นนำ','คำนำ'))): return 'cover_title',.78
    if cover_region and len(text)<180 and (align=='center' or re.match(r'^(?:เขียนโดย|เรียบเรียงโดย|แปลไทยโดย|ผู้เขียน|ผู้แปล|จัดพิมพ์โดย)',text)):
        if any(r.bold is True for r in p.runs) or any(r.font.size and r.font.size.pt>=18 for r in p.runs): return 'cover_metadata',.88
    visible_runs=[r for r in p.runs if r.text.strip()]
    sizes=[r.font.size.pt for r in visible_runs if r.font.size]
    bold_ratio=(sum(r.bold is True for r in visible_runs)/len(visible_runs)) if visible_runs else 0
    explicit_size=max(sizes,default=0)
    if not in_table and not cover_region and len(text)<=140 and 0<len(visible_runs) and bold_ratio>=.7 and explicit_size>=18 and align in ('left','center','right'):
        return 'heading_1',.91
    if not in_table and not cover_region and len(text)<=120 and 0<len(visible_runs) and bold_ratio>=.75 and 16<=explicit_size<18 and align in ('left','center','right'):
        keep=ppr.find(qn('w:keepNext')) if ppr is not None else None
        before=ppr.find(qn('w:spacing')) if ppr is not None else None
        before_val=int(before.get(qn('w:before'),'0')) if before is not None else 0
        if keep is not None or before_val>=80 or align in ('center','right'): return 'heading_2',.82
    if cover_region and len(text)<180 and (align=='center' or re.match(r'^(?:เขียนโดย|เรียบเรียงโดย|แปลไทยโดย|ผู้เขียน|ผู้แปล|จัดพิมพ์โดย)',text)): return 'cover_metadata',.72
    return ('bibliography' if bibliography else 'body'),(.58 if bibliography else .82)

def classify_document(doc, overrides=None):
    overrides=overrides or {}; blocks=[]; heading_seen=False; first_nonempty=True; bibliography=False
    first_body_heading=next((i for i,p in enumerate(doc.paragraphs) if p.text.strip() and ((p.style and ('heading 1' in p.style.name.lower() or 'heading1' in p.style.name.lower() or 'heading 2' in p.style.name.lower() or 'heading2' in p.style.name.lower())) or (p._p.pPr is not None and p._p.pPr.find(qn('w:outlineLvl')) is not None))),None)
    cover_end=first_body_heading if first_body_heading is not None else min(12,len(doc.paragraphs))
    for i,p in enumerate(doc.paragraphs):
        text=p.text.strip(); style=(p.style.name if p.style else '').lower()
        if 'บรรณานุกรม' in text or 'แหล่งอ้างอิง' in text: bibliography=True
        cls,confidence=classify_paragraph(p,i,first_cover=(first_nonempty and not heading_seen),bibliography=bibliography,cover_region=i<cover_end,first_body_heading=first_body_heading)
        if text: first_nonempty=False
        if text and (('heading 1' in style or 'heading1' in style) and 'heading 2' not in style and 'heading2' not in style): heading_seen=True
        bid=f'p:{i}'; selected=overrides.get(bid,cls)
        blocks.append({'id':bid,'type':selected,'suggested':cls,'confidence':confidence,'alignment':effective_alignment(p),'text':text[:180]})
    for i,block in enumerate(blocks):
        if block['suggested']=='body' and i>0 and blocks[i-1]['suggested']=='arabic_block' and re.search(r'[\u0E00-\u0E7F]',block['text']):
            block['suggested']=block['type']=overrides.get(block['id'],'quote_wahy')
            block['confidence']=.76
    for ti,table in enumerate(doc.tables):
        for ri,row in enumerate(table.rows):
            for ci,cell in enumerate(row.cells):
                for pi,p in enumerate(cell.paragraphs):
                    cls,confidence=classify_paragraph(p,pi,True,ri==0,bibliography=False)
                    bid=f't:{ti}:r:{ri}:c:{ci}:p:{pi}'
                    blocks.append({'id':bid,'type':overrides.get(bid,cls),'suggested':cls,'confidence':confidence,'alignment':effective_alignment(p),'text':p.text.strip()[:180]})
    return blocks

def detect_metadata(doc):
    """Suggest only high-confidence front-page metadata; leave uncertain fields empty."""
    paras=[p for p in doc.paragraphs[:30] if p.text.strip()]
    candidates=[]
    for i,p in enumerate(paras):
        text=' '.join(p.text.split())
        style=(p.style.name if p.style else '').lower()
        if not 5<=len(text)<=120 or re.match(r'^(?:เขียนโดย|เรียบเรียงโดย|บรรยายโดย|แปล(?:ไทย)?โดย|ผู้เขียน|ผู้แปล|จัดพิมพ์โดย)\b',text): continue
        sizes=[r.font.size.pt for r in p.runs if r.font.size]
        bold=any(r.bold is True for r in p.runs)
        centered=effective_alignment(p)=='center'
        if centered and (bold or (sizes and max(sizes)>=18) or 'title' in style):
            candidates.append((max(sizes,default=0),len(text),-i,text))
    title=max(candidates,default=None)
    metadata={'title':title[3] if title else '', 'author':'', 'translator':'', 'imprint':''}
    labels={
        'author':re.compile(r'^(?:เขียนโดย|ผู้เขียน|บรรยายโดย)\s*[:：]?\s*(.*)$'),
        'translator':re.compile(r'^(?:แปล(?:ไทย)?โดย|ผู้แปล|เรียบเรียงโดย)\s*[:：]?\s*(.*)$'),
        'imprint':re.compile(r'^(?:จัดพิมพ์โดย|สำนักพิมพ์)\s*[:：]?\s*(.*)$')
    }
    for i,p in enumerate(paras):
        text=' '.join(p.text.split())
        for key,pattern in labels.items():
            match=pattern.match(text)
            if not match: continue
            value=match.group(1).strip()
            if not value and i+1<len(paras): value=' '.join(paras[i+1].text.split())
            if value and len(value)<=100 and not re.match(r'^(?:เขียนโดย|เรียบเรียงโดย|บรรยายโดย|แปล(?:ไทย)?โดย)',value): metadata[key]=value
            break
    return metadata

def _run_is_plain_text(run):
    allowed={qn('w:rPr'),qn('w:t')}
    return bool(run.findall(qn('w:t'))) and all(child.tag in allowed for child in run)

def merge_compatible_runs(p):
    runs=list(p._p.r_lst)
    special={qn('w:drawing'),qn('w:pict'),qn('w:tab'),qn('w:br'),qn('w:fldChar'),qn('w:instrText'),qn('w:footnoteReference'),qn('w:endnoteReference'),qn('w:object')}
    i=0
    while i<len(runs)-1:
        left,right=runs[i],runs[i+1]
        if left.getparent() is None or right.getparent() is None: i+=1; continue
        if any(node.tag in special for node in left.iter()) or any(node.tag in special for node in right.iter()): i+=1; continue
        if not _run_is_plain_text(left) or not _run_is_plain_text(right): i+=1; continue
        lr=left.find(qn('w:rPr')); rr=right.find(qn('w:rPr'))
        if (lr is None)!=(rr is None): i+=1; continue
        if lr is not None and etree.tostring(lr)!=etree.tostring(rr): i+=1; continue
        lt=left.findall(qn('w:t')); rt=right.findall(qn('w:t'))
        if len(lt)!=1 or len(rt)!=1: i+=1; continue
        lt[0].text=(lt[0].text or '')+(rt[0].text or '')
        if (lt[0].text or '').startswith(' ') or (lt[0].text or '').endswith(' '): lt[0].set('{http://www.w3.org/XML/1998/namespace}space','preserve')
        right.getparent().remove(right); runs.pop(i+1)

def set_bidi_paragraph(p):
    ppr=p._p.get_or_add_pPr()
    if ppr.find(qn('w:bidi')) is None: ppr.append(OxmlElement('w:bidi'))

def _set_paragraph_shading(p,fill):
    ppr=p._p.get_or_add_pPr(); shd=ppr.find(qn('w:shd'))
    if shd is None: shd=OxmlElement('w:shd'); ppr.append(shd)
    shd.set(qn('w:val'),'clear'); shd.set(qn('w:color'),'auto'); shd.set(qn('w:fill'),fill.lstrip('#').upper())

def _set_left_border(p,color='CCCCCC'):
    ppr=p._p.get_or_add_pPr(); borders=ppr.find(qn('w:pBdr'))
    if borders is None: borders=OxmlElement('w:pBdr'); ppr.append(borders)
    left=OxmlElement('w:left'); left.set(qn('w:val'),'single'); left.set(qn('w:sz'),'6'); left.set(qn('w:space'),'6'); left.set(qn('w:color'),color.lstrip('#').upper()); borders.append(left)

def ensure_front_matter_section(doc, classes):
    if len(doc.sections)>1: return
    paras=doc.paragraphs
    first=next((i for i,p in enumerate(paras) if p.text.strip()),None)
    heading=next((i for i,p in enumerate(paras) if classes.get(f'p:{i}')=='heading_1'),None)
    if first is None or heading is None or heading<=1 or classes.get(f'p:{first}')!='cover_title': return
    marker=deepcopy(doc.sections[0]._sectPr)
    for ref in list(marker.findall(qn('w:headerReference'))+marker.findall(qn('w:footerReference'))+marker.findall(qn('w:pgNumType'))): marker.remove(ref)
    typ=marker.find(qn('w:type'))
    if typ is None: typ=OxmlElement('w:type'); marker.insert(0,typ)
    typ.set(qn('w:val'),'nextPage')
    ppr=paras[heading-1]._p.get_or_add_pPr()
    if ppr.find(qn('w:sectPr')) is None: ppr.append(marker)

def set_toc_tabs(p,right_pos=4800):
    ppr=p._p.get_or_add_pPr(); tabs=ppr.find(qn('w:tabs'))
    if tabs is None: tabs=OxmlElement('w:tabs'); ppr.append(tabs)
    for child in list(tabs): tabs.remove(child)
    right=OxmlElement('w:tab'); right.set(qn('w:val'),'right'); right.set(qn('w:leader'),'dot'); right.set(qn('w:pos'),str(right_pos)); tabs.append(right)
    ind=ppr.find(qn('w:ind'))
    if ind is None: ind=OxmlElement('w:ind'); ppr.append(ind)
    ind.attrib.pop(qn('w:left'),None); ind.attrib.pop(qn('w:right'),None)
    ind.attrib.pop(qn('w:firstLine'),None); ind.attrib.pop(qn('w:hanging'),None)
    if not ind.attrib: ppr.remove(ind)

def configure_toc_styles(doc,right_pos):
    for style_id,name,size in (('TOC1','TOC 1',13),('TOC2','TOC 2',12.5)):
        style=next((s for s in doc.styles if s.style_id.upper()==style_id),None)
        if style is None:
            try: style=doc.styles[name]
            except KeyError: style=doc.styles.add_style(name,WD_STYLE_TYPE.PARAGRAPH)
        set_style_font(style,size)
        fmt=style.paragraph_format
        fmt.alignment=WD_ALIGN_PARAGRAPH.LEFT
        fmt.left_indent=Twips(0); fmt.right_indent=Twips(0); fmt.first_line_indent=Twips(0)
        fmt.space_before=Pt(0); fmt.space_after=Pt(2); fmt.line_spacing=1.0
        fmt.keep_together=True
        tabs=fmt.tab_stops
        tabs.clear_all()
        tabs.add_tab_stop(Twips(right_pos),WD_TAB_ALIGNMENT.RIGHT,WD_TAB_LEADER.DOTS)

def collapse_boundary_spaces(p):
    """Collapse accidental repeated spaces even when Word split them across runs."""
    previous_space=False
    for run in p.runs:
        if _is_protected_run(run):
            previous_space=False
            continue
        value=re.sub(r' {2,}',' ',run.text)
        if previous_space:
            value=value.lstrip(' ')
        run.text=value
        previous_space=bool(value.endswith(' ')) if value else previous_space

def protect_phrases_across_runs(p):
    """Keep configured phrases together even when the source splits them into styled runs."""
    runs=[r for r in p.runs if not _is_protected_run(r)]
    chars=[list(r.text) for r in runs]
    visible=[]; positions=[]; breaks=[]
    for ri,run_chars in enumerate(chars):
        for ci,ch in enumerate(run_chars):
            if ch in ('\u200b','\u2060','\ufeff'):
                breaks.append((len(visible),ri,ci))
            else:
                visible.append(' ' if ch=='\u00a0' else ch)
                positions.append((ri,ci))
    text=''.join(visible)
    insert_before=set(); replace_spaces=set(); remove_breaks=set()
    break_before=set(); break_after=set()
    matched_spans=[]
    phrases=sorted(set(DICT.get('proper_names',[])+DICT.get('keep_together_phrases',[])),key=len,reverse=True)
    for phrase in phrases:
        needle=phrase.replace('\u00a0',' ')
        start=0
        while needle and (found:=text.find(needle,start))>=0:
            end=found+len(needle)
            if any(found>=left and end<=right for left,right in matched_spans):
                start=end; continue
            for pos in range(found+1,end):
                ri,ci=positions[pos]
                if visible[pos]==' ': replace_spaces.add((ri,ci))
                else: insert_before.add((ri,ci))
            lo=positions[found]; hi=positions[end-1]
            break_before.add(lo); break_after.add(hi)
            for break_index,ri,ci in breaks:
                if found<break_index<end: remove_breaks.add((ri,ci))
            matched_spans.append((found,end))
            start=found+len(needle)
    if not insert_before and not replace_spaces and not remove_breaks and not break_before and not break_after: return
    for ri,run_chars in enumerate(chars):
        rebuilt=[]
        for ci,ch in enumerate(run_chars):
            if (ri,ci) in remove_breaks: continue
            if (ri,ci) in replace_spaces: ch='\u00a0'
            if (ri,ci) in break_before and (ci==0 or run_chars[ci-1]!='\u200b'): rebuilt.append('\u200b')
            if (ri,ci) in insert_before: rebuilt.append('\ufeff')
            rebuilt.append(ch)
            if (ri,ci) in break_after and (ci+1==len(run_chars) or run_chars[ci+1]!='\u200b'): rebuilt.append('\u200b')
        runs[ri].text=''.join(rebuilt)

def format_nested_toc_paragraphs(doc,right_pos):
    """TOC field results often live inside w:sdt and are skipped by doc.paragraphs."""
    for pxml in doc._element.xpath('.//w:sdt//w:p'):
        p=Paragraph(pxml,doc._body)
        style_id=p.style.style_id.upper() if p.style is not None else ''
        if not style_id.startswith('TOC') or style_id=='TOCHEADING': continue
        set_jc(p,'left'); set_toc_tabs(p,right_pos)
        p.paragraph_format.left_indent=Twips(0); p.paragraph_format.right_indent=Twips(0)
        p.paragraph_format.first_line_indent=Twips(0)
        p.paragraph_format.keep_together=True; p.paragraph_format.space_after=Pt(2)
        previous_space=False
        for node in pxml.xpath('.//w:t'):
            value=re.sub(r' {2,}',' ',node.text or '')
            if previous_space: value=value.lstrip(' ')
            node.text=value
            previous_space=bool(value.endswith(' ')) if value else previous_space
        size=13 if style_id=='TOC1' else 12.5
        for rx in pxml.xpath('.//w:r'):
            run=Run(rx,p)
            if not _is_protected_run(run) and run.text.strip():
                set_font(run,size,bold=run.bold,italic=run.italic)

def _is_protected_run(run):
    tags={qn('w:drawing'),qn('w:pict'),qn('w:tab'),qn('w:br'),qn('w:fldChar'),qn('w:instrText'),qn('w:footnoteReference'),qn('w:endnoteReference'),qn('w:object')}
    return any(el.tag in tags for el in run._r.iter())

def segment_paragraph_runs(p, block_type, template, template_data=None):
    template_data=template_data or TEMPLATES.get(template,TEMPLATES['classic_scholarly'])
    merge_compatible_runs(p)
    if block_type in ('heading_1','heading_2','cover_title','cover_metadata','body','list_item','callout_body','table_description','toc_entry'):
        collapse_boundary_spaces(p)
    default_size=15
    if block_type=='cover_title': default_size=26
    elif block_type=='cover_metadata': default_size=19
    elif block_type=='heading_1': default_size=20
    elif block_type=='heading_2': default_size=float(TEMPLATES[template]['heading_2']['size_pt'])
    elif block_type=='toc_entry': default_size=13
    elif block_type=='qa_question': default_size=15.5
    elif block_type=='quote_source': default_size=14
    elif block_type=='arabic_block': default_size=16
    elif block_type=='footnote': default_size=12
    for run in list(p.runs):
        if _is_protected_run(run):
            set_font(run,default_size); continue
        raw=run.text
        if not raw: set_font(run,default_size); continue
        # Arabic chunks become their own runs; all remaining text receives only Thai-internal break hints.
        parts=[x for x in re.split(r'([\u0600-\u06ff\u0750-\u077f\u08a0-\u08ff\ufdfa]+)',raw) if x]
        formatted=[]
        for part in parts:
            is_ar=bool(re.fullmatch(r'[\u0600-\u06ff\u0750-\u077f\u08a0-\u08ff\ufdfa]+',part))
            txt=clean_arabic(part) if is_ar else segmented(part)
            if not txt: continue
            formatted.append((txt,is_ar))
        if not formatted: run.text=''; continue
        original=run._r; original.text=formatted[0][0]
        honorific=formatted[0][0]=='ﷺ'
        if block_type in ('cover_title','cover_metadata','heading_1','heading_2','qa_question'): run_bold=True
        elif block_type=='quote_wahy': run_bold=True if template_data['quote_wahy'].get('style')=='bold_nobox' else template_data['quote_wahy'].get('bold',run.bold)
        elif block_type=='quote_general': run_bold=template_data['quote_general'].get('bold',run.bold)
        else: run_bold=run.bold
        set_font(run,16 if formatted[0][1] and block_type=='arabic_block' else (float(template_data.get('honorific_size_pt',15)) if honorific else (15 if formatted[0][1] else default_size)),bold=run_bold,arabic=formatted[0][1],italic=run.italic)
        if formatted[0][1]: add_bidi(run)
        anchor=original
        for txt,is_ar in formatted[1:]:
            clone=deepcopy(original); anchor.addnext(clone); anchor=clone
            newrun=Run(clone,p); newrun.text=txt
            honorific=txt=='ﷺ'
            if block_type in ('cover_title','cover_metadata','heading_1','heading_2','qa_question'): run_bold=True
            elif block_type=='quote_wahy': run_bold=True if template_data['quote_wahy'].get('style')=='bold_nobox' else template_data['quote_wahy'].get('bold',run.bold)
            elif block_type=='quote_general': run_bold=template_data['quote_general'].get('bold',run.bold)
            else: run_bold=run.bold
            set_font(newrun,16 if is_ar and block_type=='arabic_block' else (float(template_data.get('honorific_size_pt',15)) if honorific else (15 if is_ar else default_size)),bold=run_bold,arabic=is_ar,italic=run.italic)
            if is_ar: add_bidi(newrun)
    protect_phrases_across_runs(p)

def _normalize_ooxml_parts(parts,template):
    W='http://schemas.openxmlformats.org/wordprocessingml/2006/main'; ns={'w':W}
    for name,data in list(parts.items()):
        if not (name=='word/document.xml' or name=='word/styles.xml' or re.fullmatch(r'word/(?:header|footer|footnotes|endnotes)\d*\.xml',name)): continue
        try: root=etree.fromstring(data)
        except Exception: continue
        for ppr in root.xpath('.//w:pPr',namespaces=ns):
            for wrap in ppr.findall('{%s}wordWrap'%W): ppr.remove(wrap)
        for rpr in root.xpath('.//w:rPr',namespaces=ns):
            run=rpr.getparent() if rpr.getparent() is not None and rpr.getparent().tag=='{%s}r'%W else None
            text=''.join(run.xpath('.//w:t/text()',namespaces=ns)) if run is not None else ''
            lang=rpr.find('{%s}lang'%W); langval=lang.get('{%s}val'%W,'') if lang is not None else ''
            arabic=langval=='ar-SA' or bool(re.search(r'[\u0600-\u06ff\u0750-\u077f\u08a0-\u08ff\ufdfa]',text))
            font='KFGQPC Uthmanic Script HAFS' if arabic else 'TH SarabunPSK'
            fonts=rpr.find('{%s}rFonts'%W)
            if fonts is None: fonts=etree.SubElement(rpr,'{%s}rFonts'%W)
            for attr in THEME_FONTS: fonts.attrib.pop('{%s}%s'%(W,attr),None)
            for slot in ('ascii','hAnsi','cs','eastAsia'): fonts.set('{%s}%s'%(W,slot),font)
            size=rpr.find('{%s}sz'%W); sizecs=rpr.find('{%s}szCs'%W)
            if size is None and sizecs is None and run is not None and text:
                size=etree.SubElement(rpr,'{%s}sz'%W); size.set('{%s}val'%W,'30')
                sizecs=etree.SubElement(rpr,'{%s}szCs'%W); sizecs.set('{%s}val'%W,'30')
            elif size is None and sizecs is not None:
                size=etree.SubElement(rpr,'{%s}sz'%W); size.set('{%s}val'%W,sizecs.get('{%s}val'%W,'30'))
            elif size is not None and sizecs is None:
                sizecs=etree.SubElement(rpr,'{%s}szCs'%W); sizecs.set('{%s}val'%W,size.get('{%s}val'%W,'30'))
            b=rpr.find('{%s}b'%W); bcs=rpr.find('{%s}bCs'%W)
            if b is not None and bcs is None:
                bcs=etree.SubElement(rpr,'{%s}bCs'%W); bcs.set('{%s}val'%W,b.get('{%s}val'%W,'1'))
            elif b is None and bcs is not None:
                b=etree.SubElement(rpr,'{%s}b'%W); b.set('{%s}val'%W,bcs.get('{%s}val'%W,'1'))
            it=rpr.find('{%s}i'%W); ics=rpr.find('{%s}iCs'%W)
            if it is not None and ics is None:
                ics=etree.SubElement(rpr,'{%s}iCs'%W); ics.set('{%s}val'%W,it.get('{%s}val'%W,'1'))
            elif it is None and ics is not None:
                it=etree.SubElement(rpr,'{%s}i'%W); it.set('{%s}val'%W,ics.get('{%s}val'%W,'1'))
            if lang is None: lang=etree.SubElement(rpr,'{%s}lang'%W)
            language='ar-SA' if arabic else 'th-TH'
            for key in ('val','eastAsia','bidi'): lang.set('{%s}%s'%(W,key),language)
        if name=='word/styles.xml':
            for style in root.xpath('.//w:style',namespaces=ns):
                sid=style.get('{%s}styleId'%W,''); target=None
                rpr=style.find('{%s}rPr'%W)
                if rpr is None: rpr=etree.SubElement(style,'{%s}rPr'%W)
                fonts=rpr.find('{%s}rFonts'%W)
                if fonts is None: fonts=etree.SubElement(rpr,'{%s}rFonts'%W)
                for attr in THEME_FONTS: fonts.attrib.pop('{%s}%s'%(W,attr),None)
                for slot in ('ascii','hAnsi','cs','eastAsia'): fonts.set('{%s}%s'%(W,slot),'TH SarabunPSK')
                lang=rpr.find('{%s}lang'%W)
                if lang is None: lang=etree.SubElement(rpr,'{%s}lang'%W)
                for key in ('val','eastAsia','bidi'): lang.set('{%s}%s'%(W,key),'th-TH')
                for tag in ('sz','szCs'):
                    el=rpr.find('{%s}%s'%(W,tag))
                    if el is None: el=etree.SubElement(rpr,'{%s}%s'%(W,tag)); el.set('{%s}val'%W,'30')
                if sid=='Normal': target=30
                elif sid=='Heading1': target=40
                elif sid=='Heading2': target=round(float(template['heading_2'].get('size_pt',17))*2)
                elif sid=='FootnoteText': target=24
                if target is not None:
                    for tag in ('sz','szCs'):
                        el=rpr.find('{%s}%s'%(W,tag))
                        if el is None: el=etree.SubElement(rpr,'{%s}%s'%(W,tag))
                        el.set('{%s}val'%W,str(target))
                    if sid in ('Heading1','Heading2'):
                        for tag in ('b','bCs'):
                            el=rpr.find('{%s}%s'%(W,tag))
                            if el is None: el=etree.SubElement(rpr,'{%s}%s'%(W,tag))
        parts[name]=etree.tostring(root,xml_declaration=True,encoding='UTF-8',standalone=True)

def _zip_docx_parts(parts, template=None):
    if template is not None:
        _normalize_ooxml_parts(parts, template)
    result=io.BytesIO()
    with zipfile.ZipFile(result,'w',zipfile.ZIP_DEFLATED) as zout:
        for name,data in parts.items(): zout.writestr(name,data)
    return result.getvalue()

def process_native_footnotes(docx_bytes,template):
    W='http://schemas.openxmlformats.org/wordprocessingml/2006/main'
    R='http://schemas.openxmlformats.org/package/2006/relationships'
    CT='http://schemas.openxmlformats.org/package/2006/content-types'
    ns={'w':W}
    parts={}
    with zipfile.ZipFile(io.BytesIO(docx_bytes)) as zin:
        for item in zin.infolist(): parts[item.filename]=zin.read(item.filename)
    if 'word/document.xml' not in parts: return docx_bytes
    docroot=etree.fromstring(parts['word/document.xml'])
    paragraphs=docroot.xpath('.//w:body//w:p',namespaces=ns)
    texts=[''.join(p.xpath('.//w:t/text()',namespaces=ns)) for p in paragraphs]
    bib_indices=[i for i,t in enumerate(texts) if re.search(r'^(?:บรรณานุกรม|แหล่งอ้างอิง)',t.strip())]
    bib_at=bib_indices[0] if bib_indices else len(texts)+1
    cutoff=max(1,int(len(texts)*.62))
    definitions={}; definition_nodes=[]
    for i,(p,text) in enumerate(zip(paragraphs,texts)):
        if i<cutoff or i>=bib_at: continue
        m=re.match(r'^\s*\[(\d+)\]\s*(.+)$',text.strip())
        if m: definitions[int(m.group(1))]=m.group(2).strip(); definition_nodes.append(p)
    if not definitions:
        _normalize_ooxml_parts(parts,template)
        return _zip_docx_parts(parts,template)
    fn_name='word/footnotes.xml'
    if fn_name in parts:
        fnroot=etree.fromstring(parts[fn_name])
        existing=[int(x.get('{%s}id'%W,'0')) for x in fnroot.findall('{%s}footnote'%W) if (x.get('{%s}id'%W,'0').lstrip('-').isdigit())]
    else:
        fnroot=etree.Element('{%s}footnotes'%W,nsmap={'w':W}); existing=[]
        for fid,typ in [('-1','separator'),('0','continuationSeparator')]:
            node=etree.SubElement(fnroot,'{%s}footnote'%W); node.set('{%s}type'%W,typ); node.set('{%s}id'%W,fid)
            p=etree.SubElement(node,'{%s}p'%W); r=etree.SubElement(p,'{%s}r'%W); etree.SubElement(r,'{%s}%s'%(W,'separator' if fid=='-1' else 'continuationSeparator'))
    next_id=max([x for x in existing if x>0]+[0])+1
    id_map={}
    for label,body in definitions.items(): id_map[label]=next_id; next_id+=1
    for p in definition_nodes: p.getparent().remove(p)
    for p in docroot.xpath('.//w:body//w:p',namespaces=ns):
        for run in list(p.findall('{%s}r'%W)):
            ts=run.findall('{%s}t'%W)
            if len(ts)!=1 or not re.search(r'\[\d+\]',ts[0].text or ''): continue
            text=ts[0].text or ''; chunks=re.split(r'(\[\d+\])',text)
            if not any(re.fullmatch(r'\[(\d+)\]',c) and int(c[1:-1]) in id_map for c in chunks): continue
            parent=run.getparent(); at=parent.index(run); rpr=run.find('{%s}rPr'%W)
            parent.remove(run); insert_at=at
            for chunk in chunks:
                m=re.fullmatch(r'\[(\d+)\]',chunk)
                if m and int(m.group(1)) in id_map:
                    newrun=etree.Element('{%s}r'%W)
                    props=deepcopy(rpr) if rpr is not None else etree.Element('{%s}rPr'%W)
                    fonts=props.find('{%s}rFonts'%W)
                    if fonts is None: fonts=etree.SubElement(props,'{%s}rFonts'%W)
                    for attr in ('asciiTheme','hAnsiTheme','eastAsiaTheme','cstheme'): fonts.attrib.pop('{%s}%s'%(W,attr),None)
                    for slot in ('ascii','hAnsi','cs','eastAsia'): fonts.set('{%s}%s'%(W,slot),'TH SarabunPSK')
                    for tag in ('sz','szCs'):
                        el=props.find('{%s}%s'%(W,tag))
                        if el is None: el=etree.SubElement(props,'{%s}%s'%(W,tag))
                        el.set('{%s}val'%W,'20')
                    va=props.find('{%s}vertAlign'%W)
                    if va is None: va=etree.SubElement(props,'{%s}vertAlign'%W)
                    va.set('{%s}val'%W,'superscript')
                    newrun.append(props)
                    ref=etree.SubElement(newrun,'{%s}footnoteReference'%W); ref.set('{%s}id'%W,str(id_map[int(m.group(1))]))
                    parent.insert(insert_at,newrun); insert_at+=1
                elif chunk:
                    newrun=etree.Element('{%s}r'%W)
                    if rpr is not None: newrun.append(deepcopy(rpr))
                    t=etree.SubElement(newrun,'{%s}t'%W); t.text=chunk
                    if chunk.startswith(' ') or chunk.endswith(' '): t.set('{http://www.w3.org/XML/1998/namespace}space','preserve')
                    parent.insert(insert_at,newrun); insert_at+=1
    for label,body in definitions.items():
        fn=etree.SubElement(fnroot,'{%s}footnote'%W); fn.set('{%s}id'%W,str(id_map[label]))
        p=etree.SubElement(fn,'{%s}p'%W); ppr=etree.SubElement(p,'{%s}pPr'%W); ps=etree.SubElement(ppr,'{%s}pStyle'%W); ps.set('{%s}val'%W,'FootnoteText')
        r=etree.SubElement(p,'{%s}r'%W); rpr=etree.SubElement(r,'{%s}rPr'%W); fonts=etree.SubElement(rpr,'{%s}rFonts'%W)
        for slot in ('ascii','hAnsi','cs','eastAsia'): fonts.set('{%s}%s'%(W,slot),'TH SarabunPSK')
        for tag in ('sz','szCs'): z=etree.SubElement(rpr,'{%s}%s'%(W,tag)); z.set('{%s}val'%W,'24')
        va=etree.SubElement(rpr,'{%s}vertAlign'%W); va.set('{%s}val'%W,'superscript'); etree.SubElement(r,'{%s}footnoteRef'%W)
        r=etree.SubElement(p,'{%s}r'%W); t=etree.SubElement(r,'{%s}t'%W); t.text=' '+body; t.set('{http://www.w3.org/XML/1998/namespace}space','preserve')
        rpr=etree.SubElement(r,'{%s}rPr'%W); fonts=etree.SubElement(rpr,'{%s}rFonts'%W)
        for slot in ('ascii','hAnsi','cs','eastAsia'): fonts.set('{%s}%s'%(W,slot),'TH SarabunPSK')
        for tag in ('sz','szCs'): z=etree.SubElement(rpr,'{%s}%s'%(W,tag)); z.set('{%s}val'%W,'24')
        lang=etree.SubElement(rpr,'{%s}lang'%W); lang.set('{%s}val'%W,'th-TH'); lang.set('{%s}eastAsia'%W,'th-TH'); lang.set('{%s}bidi'%W,'th-TH')
    parts['word/document.xml']=etree.tostring(docroot,xml_declaration=True,encoding='UTF-8',standalone=True)
    parts[fn_name]=etree.tostring(fnroot,xml_declaration=True,encoding='UTF-8',standalone=True)
    relname='word/_rels/document.xml.rels'
    relroot=etree.fromstring(parts[relname]) if relname in parts else etree.Element('{%s}Relationships'%R,nsmap={None:R})
    if not any(x.get('Type','').endswith('/footnotes') for x in relroot):
        ids=[int(re.sub(r'\D','',x.get('Id','0')) or 0) for x in relroot]
        rel=etree.SubElement(relroot,'{%s}Relationship'%R); rel.set('Id','rId'+str(max(ids+[0])+1)); rel.set('Type','http://schemas.openxmlformats.org/officeDocument/2006/relationships/footnotes'); rel.set('Target','footnotes.xml')
    parts[relname]=etree.tostring(relroot,xml_declaration=True,encoding='UTF-8',standalone=True)
    ctname='[Content_Types].xml'; ctroot=etree.fromstring(parts[ctname])
    if not any(x.get('PartName')=='/word/footnotes.xml' for x in ctroot):
        override=etree.SubElement(ctroot,'{%s}Override'%CT); override.set('PartName','/word/footnotes.xml'); override.set('ContentType','application/vnd.openxmlformats-officedocument.wordprocessingml.footnotes+xml')
    parts[ctname]=etree.tostring(ctroot,xml_declaration=True,encoding='UTF-8',standalone=True)
    stname='word/styles.xml'; stroot=etree.fromstring(parts[stname]);
    if not stroot.xpath('.//w:style[@w:styleId="FootnoteText"]',namespaces=ns):
        st=etree.SubElement(stroot,'{%s}style'%W); st.set('{%s}type'%W,'paragraph'); st.set('{%s}styleId'%W,'FootnoteText')
        name=etree.SubElement(st,'{%s}name'%W); name.set('{%s}val'%W,'footnote text')
        rpr=etree.SubElement(st,'{%s}rPr'%W); fonts=etree.SubElement(rpr,'{%s}rFonts'%W)
        for slot in ('ascii','hAnsi','cs','eastAsia'): fonts.set('{%s}%s'%(W,slot),'TH SarabunPSK')
        for tag in ('sz','szCs'): z=etree.SubElement(rpr,'{%s}%s'% (W,tag)); z.set('{%s}val'%W,'24')
        lang=etree.SubElement(rpr,'{%s}lang'%W); lang.set('{%s}val'%W,'th-TH'); lang.set('{%s}eastAsia'%W,'th-TH'); lang.set('{%s}bidi'%W,'th-TH')
    parts[stname]=etree.tostring(stroot,xml_declaration=True,encoding='UTF-8',standalone=True)
    settings=etree.fromstring(parts['word/settings.xml'])
    if settings.find('{%s}footnotePr'%W) is None:
        fp=etree.SubElement(settings,'{%s}footnotePr'%W); nf=etree.SubElement(fp,'{%s}numFmt'%W); nf.set('{%s}val'%W,'decimal')
    parts['word/settings.xml']=etree.tostring(settings,xml_declaration=True,encoding='UTF-8',standalone=True)
    return _zip_docx_parts(parts,template)

def set_page(section, edition, cfg):
    section.page_width=Twips(8391); section.page_height=Twips(11906)
    pg_sz=section._sectPr.find(qn('w:pgSz'))
    if pg_sz is not None:
        if edition in ('spine','saddle') and cfg.get('bookFold', True):
            pg_sz.set(qn('w:orient'),'landscape')
        else:
            pg_sz.attrib.pop(qn('w:orient'),None)
    defaults={'canva':(2.54,2.54,2.54,2.54),'spine':(2.54,2.54,3,2.8),'saddle':(2.54,2.54,2.54,1)}
    top,bottom,left,right=defaults[edition]
    if edition in cfg.get('margins',{}): top,bottom,left,right=cfg['margins'][edition]
    section.top_margin=Cm(float(cfg.get('top',top))); section.bottom_margin=Cm(float(cfg.get('bottom',bottom)))
    section.left_margin=Cm(float(cfg.get('inside',left))); section.right_margin=Cm(float(cfg.get('outside',right)))
    section.gutter=Twips(0)
    section.header_distance=Cm(1.25); section.footer_distance=Cm(1.25)

def setup_settings(doc, edition, book_fold=True):
    settings=doc.settings._element
    for tag in ('mirrorMargins','bookFoldPrinting','evenAndOddHeaders','displayBackgroundShape'):
        for el in settings.findall(qn('w:'+tag)): settings.remove(el)
    if edition in ('spine','saddle'):
        if book_fold: settings.append(OxmlElement('w:bookFoldPrinting'))
        settings.append(OxmlElement('w:evenAndOddHeaders'))
    if edition=='canva': settings.append(OxmlElement('w:displayBackgroundShape'))

def _footer_title(footer, odd):
    for p in footer.paragraphs:
        text=p.text.strip()
        text=re.sub(r'^\s*\d+\s*[|｜]\s*','',text)
        text=re.sub(r'\s*[|｜]\s*\d+\s*$','',text)
        if text.strip(): return text.strip()
    return ''

def setup_header_footer(doc, edition, cfg):
    source=doc.sections[-1]
    base_footer=(cfg.get('footerText') or '').strip()
    odd_title=(cfg.get('oddFooter') or '').strip() or base_footer or _footer_title(source.footer,True) or (cfg.get('title') or '').strip() or 'Talib Club'
    even_title=(cfg.get('evenFooter') or '').strip() or base_footer or _footer_title(source.even_page_footer,False) or (cfg.get('title') or '').strip() or 'Talib Club'
    for sec in doc.sections:
        sec.header.is_linked_to_previous=False; sec.footer.is_linked_to_previous=False
        sec.header.paragraphs[0].text=''; sec.footer.paragraphs[0].text=''
        sec.even_page_header.is_linked_to_previous=False; sec.even_page_header.paragraphs[0].text=''
    if edition=='canva': return
    for index,sec in enumerate(doc.sections):
        sec.even_page_footer.is_linked_to_previous=False
        sec.even_page_footer.paragraphs[0].text=''
        # Keep a blank first/front-matter section when the manuscript already has one.
        if len(doc.sections)>1 and index==0:
            continue
        # Odd pages (right-hand page): outside/opening edge is RIGHT -> "ข้อความ | เลขหน้า"
        # Even pages (left-hand page): outside/opening edge is LEFT -> "เลขหน้า | ข้อความ"
        for p,title_text,align in [(sec.footer.paragraphs[0],odd_title,'right'),(sec.even_page_footer.paragraphs[0],even_title,'left')]:
            set_jc(p,align)
            if align=='right':
                rr=p.add_run(f"{title_text} | "); set_font(rr,15)
                add_field(p,'PAGE')
            else:
                add_field(p,'PAGE')
                rr=p.add_run(f" | {title_text}"); set_font(rr,15)
            for run in p.runs:
                run.font.color.rgb=RGBColor(127,127,127)
        if index>0 or len(doc.sections)==1:
            sectpr=sec._sectPr
            pg=sectpr.find(qn('w:pgNumType'))
            if pg is None: pg=OxmlElement('w:pgNumType'); sectpr.append(pg)
            pg.set(qn('w:start'),'1')

def add_field(p, instr):
    r=OxmlElement('w:r'); rpr=OxmlElement('w:rPr'); set_rpr(rpr,15); r.append(rpr); begin=OxmlElement('w:fldChar'); begin.set(qn('w:fldCharType'),'begin'); r.append(begin); p._p.append(r)
    r=OxmlElement('w:r'); rpr=OxmlElement('w:rPr'); set_rpr(rpr,15); r.append(rpr); it=OxmlElement('w:instrText'); it.set('{http://www.w3.org/XML/1998/namespace}space','preserve'); it.text=' '+instr+' '; r.append(it); p._p.append(r)
    r=OxmlElement('w:r'); rpr=OxmlElement('w:rPr'); set_rpr(rpr,15); r.append(rpr); end=OxmlElement('w:fldChar'); end.set(qn('w:fldCharType'),'end'); r.append(end); p._p.append(r)

def add_cover(doc,cfg):
    p=doc.add_paragraph(); p.alignment=WD_ALIGN_PARAGRAPH.CENTER
    r=p.add_run(cfg.get('title') or 'ชื่อหนังสือ'); set_font(r,26,True)
    for key in ('subtitle','author','translator','imprint','year'):
        val=cfg.get(key) or ('Talib Club' if key=='imprint' else '')
        if val: p=doc.add_paragraph(); p.alignment=WD_ALIGN_PARAGRAPH.CENTER; set_font(p.add_run(val),15)
    doc.add_page_break()
    p=doc.add_paragraph(); set_jc(p,'left'); r=p.add_run();
    for typ,txt in [('begin',''),('instr',' TOC \\o "1-2" \\h \\z \\u '),('separate',''),('text','สารบัญ — คลิกขวาและเลือก Update Field ใน Word'),('end','')]:
        el=OxmlElement('w:r'); x=OxmlElement('w:fldChar' if typ in ('begin','separate','end') else ('w:instrText' if typ=='instr' else 'w:t'))
        if typ in ('begin','separate','end'): x.set(qn('w:fldCharType'),typ)
        else: x.text=txt
        el.append(x); p._p.append(el)
    doc.add_page_break()

def format_docx(raw, edition, cfg):
    try: doc=Document(io.BytesIO(raw))
    except Exception as e: raise HTTPException(400,f'Could not open DOCX: {e}')
    template_id=cfg.get('template','classic_scholarly')
    supplied=cfg.get('templateConfig')
    if template_id not in TEMPLATES and isinstance(supplied,dict): template=deepcopy(supplied)
    else:
        if template_id not in TEMPLATES: template_id='classic_scholarly'
        template=deepcopy(TEMPLATES[template_id])
    if not isinstance(template.get('heading_1'),dict) or not isinstance(template.get('heading_2'),dict):
        template=deepcopy(TEMPLATES['classic_scholarly']); template_id='classic_scholarly'
    for key,value in cfg.get('componentOverrides',{}).items():
        if isinstance(value,dict) and isinstance(template.get(key),dict): template[key].update(value)
        elif key in template: template[key]=value
    setup_settings(doc,edition,cfg.get('bookFold',True))
    for style in doc.styles:
        try: set_style_font(style,15,style.font.bold)
        except Exception: continue
    set_style_font(doc.styles['Normal'],15)
    rhythm=template.get('paragraph_rhythm',{})
    doc.styles['Normal'].paragraph_format.line_spacing=float(rhythm.get('line_spacing',1.15))
    doc.styles['Normal'].paragraph_format.space_after=Pt(float(rhythm.get('space_after_pt',0)))
    for name,size in [('Heading 1',20),('Heading 2',float(template['heading_2'].get('size_pt',17)))]:
        try:
            st=doc.styles[name]; set_style_font(st,size,True); st.paragraph_format.keep_with_next=True
        except KeyError: pass
    try: set_style_font(doc.styles['Footnote Text'],12)
    except KeyError: pass
    blocks=classify_document(doc,cfg.get('blockOverrides',{}))
    classes={block['id']:block['type'] for block in blocks}
    ensure_front_matter_section(doc,classes)
    defaults={'canva':(2.54,2.54,2.54,2.54),'spine':(2.54,2.54,3,2.8),'saddle':(2.54,2.54,2.54,1)}
    margins=cfg.get('margins',{}).get(edition,defaults[edition])
    right_tab=max(567,8391-int(Cm(float(margins[2])).twips)-int(Cm(float(margins[3])).twips))
    configure_toc_styles(doc,right_tab)
    for block_id,p,in_table in walk_paragraphs(doc):
        strip_wordwrap(p); text=p.text.strip(); cls=classes.get(block_id,'body')
        if cls not in BLOCK_TYPES: cls='body'
        original_align=effective_alignment(p)
        if cls=='toc_entry':
            set_jc(p,'left'); set_toc_tabs(p,right_tab)
            p.paragraph_format.left_indent=Twips(0); p.paragraph_format.right_indent=Twips(0)
            p.paragraph_format.keep_together=True; p.paragraph_format.space_after=Pt(2)
        elif cls=='quote_source':
            set_jc(p,'right'); p.paragraph_format.space_before=Pt(0)
        elif cls in ('heading_1','heading_2'):
            opt=template['heading_1' if cls=='heading_1' else 'heading_2']
            if original_align not in ('center','right'): set_jc(p,opt.get('align','left'))
            previous_heading=False; next_heading=False
            if block_id.startswith('p:'):
                pi=int(block_id.split(':')[1])
                previous_heading=pi>0 and bool(doc.paragraphs[pi-1].text.strip()) and classes.get(f'p:{pi-1}') in ('heading_1','heading_2')
                next_heading=pi+1<len(doc.paragraphs) and bool(doc.paragraphs[pi+1].text.strip()) and classes.get(f'p:{pi+1}') in ('heading_1','heading_2')
            p.paragraph_format.space_before=Pt(0 if previous_heading else float(opt.get('space_before_pt',0)))
            p.paragraph_format.space_after=Pt(0 if next_heading else float(opt.get('space_after_pt',4)))
            p.paragraph_format.keep_with_next=bool(opt.get('keep_next',True))
            if cls=='heading_1' and not in_table:
                # A chapter heading starts on a fresh page; adjacent heading
                # paragraphs are treated as one multi-line title.
                p.paragraph_format.page_break_before=not previous_heading
            if cls=='heading_1' and opt.get('decoration') in (None,'none'):
                ppr=p._p.get_or_add_pPr(); bdr=ppr.find(qn('w:pBdr'))
                if bdr is not None:
                    bottom=bdr.find(qn('w:bottom'))
                    if bottom is not None: bdr.remove(bottom)
                    if not len(bdr): ppr.remove(bdr)
            if cls=='heading_1' and not next_heading and opt.get('decoration')=='thin_underline':
                ppr=p._p.get_or_add_pPr(); bdr=OxmlElement('w:pBdr'); edge=OxmlElement('w:bottom')
                edge.set(qn('w:val'),'single'); edge.set(qn('w:sz'),'4'); edge.set(qn('w:space'),'2'); edge.set(qn('w:color'),'999999'); bdr.append(edge); ppr.append(bdr)
            elif cls=='heading_1' and opt.get('decoration')=='subtle_band': _set_paragraph_shading(p,opt.get('band_fill','#F2F2F2'))
        elif cls=='arabic_block':
            if original_align!='right': set_jc(p,'center')
            set_bidi_paragraph(p)
        elif cls in ('quote_wahy','quote_general'):
            qopt=template['quote_wahy' if cls=='quote_wahy' else 'quote_general']; style=qopt.get('style','indent_nobar')
            p.paragraph_format.left_indent=Cm(float(qopt.get('indent_left_cm',0)))
            p.paragraph_format.right_indent=Cm(float(qopt.get('indent_right_cm',0)))
            ppr=p._p.get_or_add_pPr()
            if style=='bold_nobox':
                for tag in ('pBdr','shd'):
                    el=ppr.find(qn('w:'+tag))
                    if el is not None: ppr.remove(el)
            elif style=='thin_left_bar': _set_left_border(p,qopt.get('border_color','#CCCCCC'))
            elif style=='soft_box':
                _set_paragraph_shading(p,qopt.get('fill','#F5F5F5'))
                bdr=OxmlElement('w:pBdr')
                for edge in ('top','left','bottom','right'):
                    el=OxmlElement('w:'+edge); el.set(qn('w:val'),'single'); el.set(qn('w:sz'),'4'); el.set(qn('w:space'),'5'); el.set(qn('w:color'),qopt.get('border_color','#BBBBBB').lstrip('#')); bdr.append(el)
                ppr.append(bdr)
        elif cls in ('body','list_item','callout_body','table_description') and text and not p._p.xpath('.//w:tab'):
            english=bool(re.fullmatch(r'[A-Za-z0-9\s.,;:!?()\[\]"\-]+',text))
            if not english and original_align in ('both','justify','distribute','thaiDistribute') and (cls!='table_description' or len(text)>25): set_jc(p,'thaiDistribute')
            if cls=='body':
                mode=rhythm.get('mode','first_line_indent')
                p.paragraph_format.first_line_indent=Cm(float(rhythm.get('first_line_cm',.75 if mode=='first_line_indent' else 0)))
                p.paragraph_format.space_after=Pt(float(rhythm.get('space_after_pt',0)))
                p.paragraph_format.line_spacing=float(rhythm.get('line_spacing',1.15))
        segment_paragraph_runs(p,cls,template_id,template)
        if cls in ('cover_title','heading_1','heading_2'):
            color=template.get('colors',{}).get('canva_accent' if edition=='canva' else 'print_accent','#222222').lstrip('#')
            if len(color)==6:
                rgb=RGBColor(int(color[0:2],16),int(color[2:4],16),int(color[4:6],16))
                for run in p.runs: run.font.color.rgb=rgb
        if cls=='quote_source':
            italic=bool(template['quote_wahy'].get('source_italic',False))
            for run in p.runs: run.italic=italic; set_font(run,14,italic=italic)
        if cls=='book_title':
            for run in p.runs: run.italic=(template.get('book_title_style')=='italic')
            if template.get('book_title_style')=='quotes' and p.runs and not p.text.strip().startswith(('“','"')):
                p.runs[0].text='“'+p.runs[0].text
                p.runs[-1].text=p.runs[-1].text+'”'
        if cls in ('table_header','heading_1','heading_2','qa_question'):
            for run in p.runs: run.bold=True; set_font(run,20 if cls=='heading_1' else (float(template['heading_2'].get('size_pt',17)) if cls=='heading_2' else (15.5 if cls=='qa_question' else 15)),bold=True)
        if cls=='cover_title':
            for run in p.runs: run.bold=True; set_font(run,26,bold=True)
        if cls=='cover_metadata':
            for run in p.runs: run.bold=True; set_font(run,19,bold=True)
    format_nested_toc_paragraphs(doc,right_tab)
    # Remove duplicate/stale references; Canva has no header/footer references at all.
    for section in doc.sections:
        sectpr=section._sectPr
        for tag in ('headerReference','footerReference'):
            seen=set()
            for ref in list(sectpr.findall(qn('w:'+tag))):
                typ=ref.get(qn('w:type'),'default')
                if edition=='canva' or typ in seen: sectpr.remove(ref)
                else: seen.add(typ)
    root=doc._element
    for bg in root.findall(qn('w:background')): root.remove(bg)
    if edition=='canva':
        bg=OxmlElement('w:background'); bg.set(qn('w:color'),'F5F5F3'); root.insert(0,bg)
    setup_header_footer(doc,edition,cfg)
    for pxml in doc._element.xpath('.//w:p'):
        ppr=pxml.find(qn('w:pPr'))
        if ppr is not None:
            for el in ppr.findall(qn('w:wordWrap')): ppr.remove(el)
    for section in doc.sections:
        sectpr=section._sectPr
        for tag in ('headerReference','footerReference'):
            seen=set()
            for ref in list(sectpr.findall(qn('w:'+tag))):
                typ=ref.get(qn('w:type'),'default')
                if edition=='canva' or typ in seen: sectpr.remove(ref)
                else: seen.add(typ)
    for section in doc.sections: set_page(section,edition,cfg)
    out=io.BytesIO(); doc.save(out)
    return process_native_footnotes(out.getvalue(),template)

@app.get('/health')
def health(): return {'ok':True,'editions':['canva','spine','saddle']}

@app.get('/templates')
def get_templates(): return TEMPLATES

@app.put('/templates',dependencies=[Depends(require_admin)])
def update_templates(payload: dict=Body(...)):
    if not isinstance(payload,dict) or not payload: raise HTTPException(400,'Template collection must be a non-empty object')
    for key,value in payload.items():
        if not isinstance(value,dict) or not value.get('label'): raise HTTPException(400,f'Template {key} needs a label')
    TEMPLATES.clear(); TEMPLATES.update(payload)
    TEMPLATES_PATH.write_text(json.dumps(TEMPLATES,ensure_ascii=False,indent=2),encoding='utf-8')
    return {'ok':True,'templates':TEMPLATES}

@app.get('/dictionary')
def get_dictionary(): return DICT

@app.put('/dictionary',dependencies=[Depends(require_admin)])
def update_dictionary(payload: dict=Body(...)):
    allowed=('islamic_terms','compound_words','proper_names','keep_together_phrases','abbreviations','bound_prefixes')
    for key in allowed:
        values=payload.get(key,[])
        if not isinstance(values,list) or any(not isinstance(x,str) for x in values): raise HTTPException(400,f'{key} must be a list of text values')
    if not isinstance(payload.get('explicit_fixes',{}),dict): raise HTTPException(400,'explicit_fixes must be an object')
    DICT.clear(); DICT.update(payload)
    DICT_PATH.write_text(json.dumps(DICT,ensure_ascii=False,indent=2),encoding='utf-8')
    segmented.cache_clear()
    global _THAI_TRIE
    _THAI_TRIE=None
    return {'ok':True,'dictionary':DICT}

@app.post('/inspect')
async def inspect_file(file: UploadFile=File(...)):
    try: doc=Document(io.BytesIO(await read_docx_upload(file)))
    except Exception as e: raise HTTPException(400,f'Could not open DOCX: {e}')
    return {'blocks':classify_document(doc),'types':list(BLOCK_TYPES),'metadata':detect_metadata(doc)}

def _require_footer_text(cfg, editions):
    if any(e in ('spine','saddle') for e in editions):
        has_footer=any((cfg.get(k) or '').strip() for k in ('footerText','oddFooter','evenFooter'))
        if not has_footer:
            raise HTTPException(400,'กรุณากรอกข้อความก่อนเลขหน้า (Footer)')

@app.post('/format')
async def format_file(file: UploadFile=File(...), config: str=Form('{}')):
    cfg=json.loads(config); _require_footer_text(cfg, ('canva','spine','saddle')); raw=await read_docx_upload(file); payload={}
    for edition,suffix in [('canva','Canva'),('spine','SpinePrint'),('saddle','SaddleStitch')]:
        ecfg={**cfg}
        if edition in cfg.get('margins',{}): ecfg.update(dict(zip(('top','bottom','inside','outside'),cfg['margins'][edition])))
        payload[f'{edition}.docx']=format_docx(raw,edition,ecfg)
    buf=io.BytesIO()
    with zipfile.ZipFile(buf,'w',zipfile.ZIP_DEFLATED) as z:
        for name,data in payload.items(): z.writestr((cfg.get('filename') or 'book')+'_'+name,data)
    return StreamingResponse(io.BytesIO(buf.getvalue()),media_type='application/zip',headers={'Content-Disposition':'attachment; filename="talib-club-editions.zip"'})

@app.post('/format/{edition}')
async def format_one(edition: str, file: UploadFile=File(...), config: str=Form('{}')):
    names={'canva':'Canva','spine':'SpinePrint','saddle':'SaddleStitch'}
    if edition not in names: raise HTTPException(404,'Unknown edition')
    cfg=json.loads(config); _require_footer_text(cfg, (edition,))
    if edition in cfg.get('margins',{}): cfg.update(dict(zip(('top','bottom','inside','outside'),cfg['margins'][edition])))
    data=format_docx(await read_docx_upload(file),edition,cfg)
    filename=(cfg.get('filename') or 'book')+'_'+names[edition]+'.docx'
    return StreamingResponse(io.BytesIO(data),media_type='application/vnd.openxmlformats-officedocument.wordprocessingml.document',headers={'Content-Disposition':f'attachment; filename="{filename}"'})
