"""Check a Talib Club DOCX package for common OOXML regressions.

Usage: python backend/tests/verify_docx.py path/to/book_SpinePrint.docx --profile spine
"""
from __future__ import annotations
import argparse
import sys
import zipfile
from pathlib import Path
from lxml import etree

W='http://schemas.openxmlformats.org/wordprocessingml/2006/main'
R='http://schemas.openxmlformats.org/officeDocument/2006/relationships'
NS={'w':W,'r':R}
THEMES={'asciiTheme','hAnsiTheme','eastAsiaTheme','cstheme'}

def verify(path: Path, profile: str|None=None) -> list[str]:
    errors=[]
    try:
        with zipfile.ZipFile(path) as z:
            bad=z.testzip()
            if bad: errors.append(f'Corrupt ZIP member: {bad}')
            names=set(z.namelist())
            for required in ('[Content_Types].xml','word/document.xml','word/styles.xml','word/settings.xml','word/_rels/document.xml.rels'):
                if required not in names: errors.append(f'Missing package part: {required}')
            if errors: return errors
            root=etree.fromstring(z.read('word/document.xml'))
            styles=etree.fromstring(z.read('word/styles.xml'))
            settings=etree.fromstring(z.read('word/settings.xml'))
            rels=etree.fromstring(z.read('word/_rels/document.xml.rels'))
            media=[n for n in names if n.startswith('word/media/')]
            for p in root.xpath('.//w:p',namespaces=NS):
                ppr=p.find(f'{{{W}}}pPr')
                if ppr is not None and ppr.find(f'{{{W}}}wordWrap') is not None: errors.append('Found w:wordWrap')
                jc=ppr.find(f'{{{W}}}jc') if ppr is not None else None
                align=jc.get(f'{{{W}}}val') if jc is not None else ''
                has_tab=bool(p.xpath('.//w:tab',namespaces=NS))
                sty=ppr.find(f'{{{W}}}pStyle') if ppr is not None else None
                style_id=sty.get(f'{{{W}}}val','').lower() if sty is not None else ''
                if align=='thaiDistribute' and (has_tab or align in ('center','right') or style_id.startswith(('heading','toc'))):
                    errors.append('thaiDistribute is applied to a tabbed/heading/TOC paragraph')
            for owner in list(root.xpath('.//w:rPr',namespaces=NS))+list(styles.xpath('.//w:rPr',namespaces=NS)):
                fonts=owner.find(f'{{{W}}}rFonts')
                if fonts is not None:
                    for attr in THEMES:
                        if f'{{{W}}}{attr}' in fonts.attrib: errors.append(f'Theme font override remains: {attr}')
                    if bool(owner.xpath('ancestor::w:r[w:t]',namespaces=NS)):
                        for attr in ('ascii','hAnsi','cs','eastAsia'):
                            if fonts.get(f'{{{W}}}{attr}')!='TH SarabunPSK' and fonts.get(f'{{{W}}}{attr}')!='KFGQPC Uthmanic Script HAFS': errors.append(f'Missing explicit font slot: {attr}')
                sz=owner.find(f'{{{W}}}sz'); szcs=owner.find(f'{{{W}}}szCs')
                if (sz is None)!=(szcs is None): errors.append('w:sz and w:szCs are not both set')
                elif sz is not None and sz.get(f'{{{W}}}val')!=szcs.get(f'{{{W}}}val'): errors.append('w:sz and w:szCs values differ')
                b=owner.find(f'{{{W}}}b'); bcs=owner.find(f'{{{W}}}bCs')
                if (b is None)!=(bcs is None): errors.append('w:b and w:bCs are not paired')
                elif b is not None and (b.get(f'{{{W}}}val','1')!='1')!=(bcs.get(f'{{{W}}}val','1')!='1'): errors.append('w:b and w:bCs flags differ')
                it=owner.find(f'{{{W}}}i'); ics=owner.find(f'{{{W}}}iCs')
                if (it is None)!=(ics is None): errors.append('w:i and w:iCs are not paired')
                elif it is not None and (it.get(f'{{{W}}}val','1')!='1')!=(ics.get(f'{{{W}}}val','1')!='1'): errors.append('w:i and w:iCs flags differ')
            for sect in root.xpath('.//w:sectPr',namespaces=NS):
                for tag in ('headerReference','footerReference'):
                    types=[x.get(f'{{{W}}}type','default') for x in sect.findall(f'{{{W}}}{tag}')]
                    if len(types)!=len(set(types)): errors.append(f'Duplicate {tag} type in section')
                size=sect.find(f'{{{W}}}pgSz')
                if size is not None and (size.get(f'{{{W}}}w')!='8391' or size.get(f'{{{W}}}h')!='11906'):
                    errors.append('Section page size is not A5 in twips')
            if profile=='canva':
                bg=root.find(f'{{{W}}}background')
                if bg is None or bg.get(f'{{{W}}}color')!='F5F5F3': errors.append('Canva page background is not F5F5F3')
                if settings.find(f'{{{W}}}mirrorMargins') is not None or settings.find(f'{{{W}}}bookFoldPrinting') is not None or settings.find(f'{{{W}}}evenAndOddHeaders') is not None: errors.append('Canva profile contains print settings')
                if root.xpath('.//w:sectPr/w:headerReference|.//w:sectPr/w:footerReference',namespaces=NS): errors.append('Canva profile contains section header/footer references')
            if profile in ('spine','saddle'):
                if settings.find(f'{{{W}}}bookFoldPrinting') is None: errors.append(f'{profile} profile lacks bookFoldPrinting')
                if settings.find(f'{{{W}}}mirrorMargins') is not None: errors.append(f'{profile} profile should use bookFoldPrinting, not mirrorMargins')
                if settings.find(f'{{{W}}}evenAndOddHeaders') is None: errors.append('Print profile lacks evenAndOddHeaders')
                rel_map={x.get('Id'):x.get('Target') for x in rels}
                for sect in root.xpath('.//w:sectPr',namespaces=NS):
                    size=sect.find(f'{{{W}}}pgSz')
                    if size is not None and size.get(f'{{{W}}}orient')!='landscape':
                        errors.append(f'{profile} section pgSz lacks landscape orientation for book fold')
                    for ref in sect.findall(f'{{{W}}}footerReference'):
                        ftype=ref.get(f'{{{W}}}type','default')
                        rid=ref.get(f'{{{R}}}id')
                        target=rel_map.get(rid,'')
                        part=f'word/{target.lstrip("/")}' if target and not target.startswith('word/') else target
                        if part in names:
                            froot=etree.fromstring(z.read(part))
                            txt=''.join(froot.xpath('.//w:t/text()',namespaces=NS)).strip()
                            if not txt: continue
                            jcs=[jc.get(f'{{{W}}}val') for jc in froot.xpath('.//w:pPr/w:jc',namespaces=NS)]
                            if ftype=='default' and 'right' not in jcs:
                                errors.append('Odd page footer is not right-aligned (outside/opening edge)')
                            if ftype=='even' and 'left' not in jcs:
                                errors.append('Even page footer is not left-aligned (outside/opening edge)')
            refs={int(x.get(f'{{{W}}}id')) for x in root.xpath('.//w:footnoteReference',namespaces=NS)}
            if refs:
                if 'word/footnotes.xml' not in names: errors.append('Footnote references exist without word/footnotes.xml')
                else:
                    froot=etree.fromstring(z.read('word/footnotes.xml')); ids={int(x.get(f'{{{W}}}id')) for x in froot.findall(f'{{{W}}}footnote')}
                    if not refs.issubset(ids): errors.append('A footnoteReference ID is missing from word/footnotes.xml')
                    if not any(x.get('Type','').endswith('/footnotes') for x in rels): errors.append('Footnotes relationship is missing')
            if not media: pass # A manuscript may legitimately contain no images.
    except Exception as e:
        errors.append(f'Could not verify DOCX: {e}')
    return errors

def main():
    ap=argparse.ArgumentParser(); ap.add_argument('docx',type=Path); ap.add_argument('--profile',choices=('canva','spine','saddle'))
    args=ap.parse_args(); errors=verify(args.docx,args.profile)
    if errors:
        print(f'FAILED: {len(errors)} issue(s)')
        for err in sorted(set(errors)): print(f'- {err}')
        return 1
    print(f'OK: {args.docx} passed Talib Club DOCX checks')
    return 0

if __name__=='__main__': sys.exit(main())
