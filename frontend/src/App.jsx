import React, { useEffect, useMemo, useState } from 'react';
import {
  AlignJustify, ArrowRight, BookMarked, BookOpen, Check, CheckCircle2,
  ChevronDown, CircleHelp, Download, Eye, FileArchive, FileCheck2, FileText,
  LoaderCircle, Plus, Save, Settings2, Sparkles, Upload,
} from 'lucide-react';

const editions = [
  { id: 'canva', name: 'Canva', short: 'จัดหน้าต่อใน Canva', desc: 'ขอบเท่ากัน', paper: '#f5f5f2', m: [2.54, 2.54, 2.54, 2.54] },
  { id: 'spine', name: 'สันกาว', short: 'หนังสือเล่มทั่วไป', desc: 'เผื่อสันเข้าเล่ม', paper: '#fffefa', m: [2.54, 2.54, 3, 2.8] },
  { id: 'saddle', name: 'เย็บมุงหลังคา', short: 'พับกลางเล่ม', desc: 'สำหรับเล่มบาง', paper: '#fffefa', m: [2.54, 2.54, 2.54, 1] },
];

const types = {
  cover_title: 'ชื่อเรื่องปก', cover_metadata: 'ข้อมูลปก', heading_1: 'หัวข้อบท', heading_2: 'หัวข้อย่อย',
  toc_entry: 'รายการสารบัญ', quote_wahy: 'คำแปลอายะฮ์/หะดีษ', quote_general: 'คำอ้างอิงทั่วไป',
  quote_source: 'แหล่งอ้างอิง', qa_question: 'คำถาม', arabic_block: 'ข้อความอาหรับ',
  callout_body: 'กล่องเนื้อหา', list_item: 'รายการ', table_header: 'หัวตาราง',
  table_description: 'เนื้อหาในตาราง', bibliography: 'บรรณานุกรม', book_title: 'ชื่อหนังสือที่อ้างถึง',
  footnote: 'เชิงอรรถ', body: 'เนื้อหาทั่วไป',
};

const defaults = {
  classic_scholarly: {
    label: 'วิชาการคลาสสิก', description: 'ชัดเจน สุขุม เหมาะกับงานวิชาการและศาสนศึกษา',
    heading_1: { align: 'center', size_pt: 20, bold: true, decoration: 'none', space_before_pt: 16, space_after_pt: 6, keep_next: true },
    heading_2: { align: 'left', size_pt: 17, bold: true, space_before_pt: 11, space_after_pt: 4, keep_next: true },
    quote_wahy: { style: 'bold_nobox', size_pt: 15, arabic_size_pt: 16, source_align: 'right', source_size_pt: 14, source_italic: true },
    quote_general: { style: 'thin_left_bar', indent_left_cm: .7, indent_right_cm: .4, border_color: '#CCCCCC', bold: false },
    book_title_style: 'italic', person_name_nbsp: true, honorific_size_pt: 14,
    paragraph_rhythm: { mode: 'first_line_indent', first_line_cm: .75, space_after_pt: 2, line_spacing: 1.18 },
    colors: { canva_accent: '#1B4332', print_accent: '#222222', muted: '#4A4A4A' },
  },
  clean_monograph: {
    label: 'หนังสือแปลสมัยใหม่', description: 'โปร่ง อ่านต่อเนื่อง เหมาะกับหนังสือขนาดยาว',
    heading_1: { align: 'left', size_pt: 20, bold: true, decoration: 'chapter_label', space_before_pt: 18, space_after_pt: 6, keep_next: true },
    heading_2: { align: 'left', size_pt: 17, bold: true, space_before_pt: 11, space_after_pt: 4, keep_next: true },
    quote_wahy: { style: 'thin_left_bar', size_pt: 15, arabic_size_pt: 16, indent_left_cm: .6, indent_right_cm: .6, border_color: '#666666', bold: false, source_align: 'right', source_size_pt: 14, source_italic: false },
    quote_general: { style: 'indent_nobar', indent_left_cm: .7, indent_right_cm: .5, bold: false },
    book_title_style: 'italic', person_name_nbsp: true, honorific_size_pt: 14,
    paragraph_rhythm: { mode: 'first_line_indent', first_line_cm: .75, space_after_pt: 0, line_spacing: 1.15 },
    colors: { canva_accent: '#2D3748', print_accent: '#333333', muted: '#555555' },
  },
  minimal_lecture: {
    label: 'บรรยายและถอดเสียง', description: 'เรียบง่าย คงจังหวะเนื้อหาจากต้นฉบับ',
    heading_1: { align: 'center', size_pt: 20, bold: true, decoration: 'none', space_before_pt: 18, space_after_pt: 6, keep_next: true },
    heading_2: { align: 'center', size_pt: 17, bold: true, space_before_pt: 12, space_after_pt: 4, keep_next: true },
    quote_wahy: { style: 'bold_nobox', size_pt: 15, arabic_size_pt: 16, source_align: 'right', source_size_pt: 14, source_italic: false },
    quote_general: { style: 'indent_nobar', indent_left_cm: .6, indent_right_cm: .4, bold: false },
    book_title_style: 'quotes', person_name_nbsp: true, honorific_size_pt: 15,
    paragraph_rhythm: { mode: 'spaced_paragraphs', first_line_cm: 0, space_after_pt: 5, line_spacing: 1.17 },
    colors: { canva_accent: '#111111', print_accent: '#111111', muted: '#555555' },
  },
  qa_booklet: {
    label: 'คู่มือถาม–ตอบ', description: 'จัดคำถามและคำตอบให้สแกนอ่านง่าย',
    heading_1: { align: 'left', size_pt: 20, bold: true, decoration: 'subtle_band', band_fill: '#F2F2F2', space_before_pt: 14, space_after_pt: 6, keep_next: true },
    heading_2: { align: 'left', size_pt: 15.5, bold: true, space_before_pt: 9, space_after_pt: 3, keep_next: true },
    quote_wahy: { style: 'soft_box', size_pt: 15, arabic_size_pt: 16, fill: '#F5F5F5', border_color: '#BBBBBB', source_align: 'right', source_size_pt: 14, source_italic: true },
    quote_general: { style: 'thin_left_bar', indent_left_cm: .6, indent_right_cm: .4, border_color: '#CCCCCC', bold: false },
    book_title_style: 'italic', person_name_nbsp: true, honorific_size_pt: 14,
    paragraph_rhythm: { mode: 'spaced_paragraphs', first_line_cm: 0, space_after_pt: 4, line_spacing: 1.15 },
    colors: { canva_accent: '#2F4F4F', print_accent: '#2D3748', muted: '#555555' },
  },
};
Object.assign(defaults, {
  literary_narrative: { ...structuredClone(defaults.clean_monograph), label: 'เรื่องเล่าและชีวประวัติ', description: 'อ่านลื่น เหมาะกับเรื่องเล่าและประวัติบุคคล', heading_1: { align: 'center', size_pt: 21, bold: true, decoration: 'none', space_before_pt: 22, space_after_pt: 10, keep_next: true }, heading_2: { align: 'left', size_pt: 16, bold: true, space_before_pt: 14, space_after_pt: 6, keep_next: true }, paragraph_rhythm: { mode: 'first_line_indent', first_line_cm: .8, space_after_pt: 3, line_spacing: 1.22 } },
  arabic_study: { ...structuredClone(defaults.classic_scholarly), label: 'อาหรับและศาสนศึกษา', description: 'แยกข้อความอาหรับ คำแปล และคำอธิบาย', heading_1: { align: 'center', size_pt: 20, bold: true, decoration: 'none', space_before_pt: 18, space_after_pt: 8, keep_next: true }, heading_2: { align: 'right', size_pt: 17, bold: true, space_before_pt: 12, space_after_pt: 5, keep_next: true }, quote_wahy: { style: 'soft_box', size_pt: 15, arabic_size_pt: 18, fill: '#F5F7F3', border_color: '#AAB7AA', source_align: 'right', source_size_pt: 14, source_italic: true }, paragraph_rhythm: { mode: 'spaced_paragraphs', first_line_cm: 0, space_after_pt: 4, line_spacing: 1.2 } },
  practical_handbook: { ...structuredClone(defaults.qa_booklet), label: 'คู่มือใช้งาน', description: 'ลำดับขั้น รายการ และคำเตือนที่อ่านง่าย', heading_1: { align: 'left', size_pt: 19, bold: true, decoration: 'subtle_band', band_fill: '#EAF0EC', space_before_pt: 14, space_after_pt: 6, keep_next: true }, heading_2: { align: 'left', size_pt: 16, bold: true, space_before_pt: 9, space_after_pt: 3, keep_next: true }, quote_wahy: { style: 'indent_nobar', size_pt: 15, arabic_size_pt: 16, source_align: 'right', source_size_pt: 14, source_italic: false }, paragraph_rhythm: { mode: 'spaced_paragraphs', first_line_cm: 0, space_after_pt: 3, line_spacing: 1.15 } },
  essay_collection: { ...structuredClone(defaults.minimal_lecture), label: 'บทความและข้อคิด', description: 'โปร่งสบายสำหรับบทความสั้นและรวมข้อคิด', heading_1: { align: 'center', size_pt: 19, bold: true, decoration: 'none', space_before_pt: 18, space_after_pt: 8, keep_next: true }, heading_2: { align: 'left', size_pt: 16, bold: true, space_before_pt: 12, space_after_pt: 5, keep_next: true }, quote_wahy: { style: 'thin_left_bar', size_pt: 15, arabic_size_pt: 16, source_align: 'right', source_size_pt: 14, source_italic: false }, paragraph_rhythm: { mode: 'spaced_paragraphs', first_line_cm: 0, space_after_pt: 6, line_spacing: 1.2 } },
});

function SectionHeading({ number, title, hint, complete = false }) {
  return <div className="sectionHeading"><span className={`stepNumber ${complete ? 'complete' : ''}`}>{complete ? <Check size={14} /> : number}</span><div><h2>{title}</h2>{hint && <p>{hint}</p>}</div></div>;
}

export default function App() {
  const [edition, setEdition] = useState('spine');
  const [template, setTemplate] = useState('classic_scholarly');
  const [templates, setTemplates] = useState(defaults);
  const [file, setFile] = useState(null);
  const [blocks, setBlocks] = useState([]);
  const [blockOverrides, setBlockOverrides] = useState({});
  const [busy, setBusy] = useState(false);
  const [reading, setReading] = useState(false);
  const [done, setDone] = useState(false);
  const [flip, setFlip] = useState(false);
  const [mirror, setMirror] = useState(true);
  const [margins, setMargins] = useState({});
  const [meta, setMetadata] = useState({ title: '', subtitle: '', author: '', translator: '', imprint: '', evenFooter: '', oddFooter: '' });
  const [dictionary, setDictionary] = useState(null);
  const [term, setTerm] = useState('');
  const [termKind, setTermKind] = useState('islamic_terms');
  const [notice, setNotice] = useState('');
  const [showAllTemplates, setShowAllTemplates] = useState(false);
  const [showTemplateOptions, setShowTemplateOptions] = useState(false);
  const [showPreview, setShowPreview] = useState(false);

  const api = import.meta.env.VITE_API_URL || '/api';
  const currentEdition = editions.find(x => x.id === edition);
  const values = margins[edition] || currentEdition.m;
  const design = templates[template] || defaults.classic_scholarly;
  const templateEntries = useMemo(() => Object.entries(templates), [templates]);

  useEffect(() => {
    fetch(api + '/templates').then(r => r.ok ? r.json() : null).then(x => x && setTemplates(x)).catch(() => {});
    fetch(api + '/dictionary').then(r => r.ok ? r.json() : null).then(x => x && setDictionary(x)).catch(() => {});
  }, []);

  function setMeta(key, value) { setMetadata(x => ({ ...x, [key]: value })); }

  async function inspect(nextFile) {
    if (!nextFile) return;
    setFile(nextFile); setDone(false); setReading(true); setBlocks([]); setBlockOverrides({});
    setNotice('กำลังอ่านต้นฉบับ…');
    try {
      const fd = new FormData(); fd.append('file', nextFile);
      const response = await fetch(api + '/inspect', { method: 'POST', body: fd });
      if (!response.ok) throw new Error(`เซิร์ฟเวอร์ตอบกลับ ${response.status}`);
      const data = await response.json(); const detected = data.metadata || {};
      setBlocks(data.blocks || []);
      const text = (data.blocks || []).map(block => block.text || '').join(' ');
      const suggestion = /ถอดคลิป|ถอดเสียง|บรรยายโดย/.test(text) ? 'minimal_lecture' : /ถาม.?ตอบ|คำถาม|คำตอบ|ฟัตวา/.test(text) ? 'qa_booklet' : 'classic_scholarly';
      setTemplate(suggestion); setShowTemplateOptions(false); setShowAllTemplates(false);
      setMetadata(x => ({ ...x, title: x.title || detected.title || '', author: x.author || detected.author || '', translator: x.translator || detected.translator || '', imprint: x.imprint || detected.imprint || '' }));
      setNotice(`อ่านต้นฉบับแล้ว · แนะนำ “${(templates[suggestion] || defaults[suggestion]).label}”`);
    } catch (error) { setNotice(`อ่านไฟล์ไม่สำเร็จ: ${error.message}`); }
    finally { setReading(false); }
  }

  async function download(target = 'all') {
    if (!file || busy) return;
    setBusy(true); setDone(false); setNotice('กำลังจัดหน้าและเตรียมไฟล์…');
    const waitingTimer = setTimeout(() => {
      setNotice('เซิร์ฟเวอร์อาจกำลังเริ่มทำงาน การตอบกลับครั้งแรกอาจใช้เวลาประมาณ 1 นาที กรุณารอสักครู่…');
    }, 5000);
    try {
      const fd = new FormData(); fd.append('file', file);
      fd.append('config', JSON.stringify({ ...meta, template, templateConfig: design, componentOverrides: design, blockOverrides, mirror, margins: { canva: margins.canva || editions[0].m, spine: margins.spine || editions[1].m, saddle: margins.saddle || editions[2].m } }));
      const response = await fetch(api + (target === 'all' ? '/format' : `/format/${target}`), { method: 'POST', body: fd });
      if (!response.ok) throw new Error(response.status === 404 ? 'ไม่พบ API สำหรับจัดรูปเล่ม' : `เซิร์ฟเวอร์ตอบกลับ ${response.status}`);
      const blob = await response.blob(); const href = URL.createObjectURL(blob); const link = document.createElement('a');
      link.href = href; link.download = target === 'all' ? 'Talib-Club-หนังสือทั้งสามรูปแบบ.zip' : `${meta.title || 'หนังสือ'}_${target}.docx`; link.click();
      setTimeout(() => URL.revokeObjectURL(href), 1000); setDone(true); setNotice('จัดหน้าเรียบร้อย ไฟล์พร้อมใช้งาน');
    } catch (error) { setNotice(`ส่งออกไม่สำเร็จ: ${error.message} · ตรวจว่า backend ยังเปิดอยู่`); }
    finally { clearTimeout(waitingTimer); setBusy(false); }
  }

  async function loadSample() {
    try {
      const response = await fetch('/sample.docx'); if (!response.ok) throw new Error();
      const sample = new File([await response.blob()], 'ตัวอย่างต้นฉบับ.docx', { type: 'application/vnd.openxmlformats-officedocument.wordprocessingml.document' });
      inspect(sample);
    } catch { setNotice('ไม่พบไฟล์ตัวอย่าง กรุณาเลือกไฟล์ .docx ของคุณ'); }
  }

  function editPart(part, key, value) { setTemplates(x => ({ ...x, [template]: { ...x[template], [part]: { ...x[template][part], [key]: value } } })); }
  function adminAuthHeaders() {
    if (import.meta.env.VITE_ADMIN_AUTH_REQUIRED !== 'true') return {};
    let token = sessionStorage.getItem('talibAdminToken');
    if (!token) {
      token = window.prompt('ใส่รหัสผู้ดูแลจาก Render > API service > Environment > TALIB_ADMIN_TOKEN');
      if (!token) throw new Error('ยกเลิกการบันทึก');
      token = token.trim();
      sessionStorage.setItem('talibAdminToken', token);
    }
    return { Authorization: `Bearer ${token}` };
  }
  function checkAdminResponse(response, action) {
    if (response.status === 401) {
      sessionStorage.removeItem('talibAdminToken');
      throw new Error('รหัสผู้ดูแลไม่ถูกต้อง กรุณาลองบันทึกอีกครั้ง');
    }
    if (!response.ok) throw new Error(action);
  }
  async function saveTemplates() {
    try {
      const response = await fetch(api + '/templates', { method: 'PUT', headers: { 'Content-Type': 'application/json', ...adminAuthHeaders() }, body: JSON.stringify(templates) });
      checkAdminResponse(response, 'บันทึกเทมเพลตไม่สำเร็จ'); setNotice('บันทึกเทมเพลตแล้ว');
    } catch (error) { setNotice(error.message); }
  }
  async function addTerm() {
    if (!term.trim() || !dictionary) return;
    const updated = { ...dictionary, [termKind]: [...new Set([...(dictionary[termKind] || []), term.trim()])] };
    setDictionary(updated); setTerm('');
    try {
      const response = await fetch(api + '/dictionary', { method: 'PUT', headers: { 'Content-Type': 'application/json', ...adminAuthHeaders() }, body: JSON.stringify(updated) });
      checkAdminResponse(response, 'บันทึกพจนานุกรมไม่สำเร็จ'); setNotice('เพิ่มคำในพจนานุกรมแล้ว');
    } catch (error) { setNotice(error.message || 'บันทึกพจนานุกรมไม่สำเร็จ'); }
  }
  function blockSelect(id, value) { setBlockOverrides(x => ({ ...x, [id]: value })); setBlocks(x => x.map(b => b.id === id ? { ...b, type: value } : b)); }
  function duplicateTemplate() { const id = `custom_${Date.now()}`; setTemplates(x => ({ ...x, [id]: { ...structuredClone(design), label: `เทมเพลตใหม่ ${Object.keys(x).length + 1}`, description: 'เทมเพลตที่ปรับแต่งเอง' } })); setTemplate(id); }

  return <div className="appShell">
    <header className="topbar">
      <a className="brand" href="#top" aria-label="Talib Club หน้าแรก"><span className="brandMark"><BookOpen size={21} /></span><span><b>Talib Club</b><small>BOOK STUDIO</small></span></a>
      <div className="topbarRight"><span className="serviceStatus"><i /> ระบบพร้อมใช้งาน</span><button className="helpButton" type="button" title="วิธีใช้งาน"><CircleHelp size={17} /><span>ช่วยเหลือ</span></button></div>
    </header>

    <main className="mainShell" id="top">
      <section className="hero">
        <div className="heroCopy">
          <div className="eyebrow"><Sparkles size={14} /> พื้นที่จัดรูปเล่มหนังสือ</div>
          <h1>เปลี่ยนต้นฉบับ<br /><em>ให้พร้อมเป็นหนังสือ</em></h1>
          <p>เลือกไฟล์ เลือกรูปแบบ แล้วดาวน์โหลดได้เลย<br className="desktopBreak" /> ระบบช่วยอ่านชื่อหนังสือและจัดเนื้อหาให้อัตโนมัติ</p>
        </div>
        <div className="heroNote"><div className="heroMiniBook"><span /><span /><span /></div><div><b>อ่านง่าย พร้อมเข้าเล่ม</b><small>จัดหน้ากระดาษ A5 ให้โดยอัตโนมัติ</small></div></div>
        <nav className="steps" aria-label="ขั้นตอนการจัดรูปเล่ม">
          <a className={file ? 'stepItem done' : 'stepItem active'} href="#upload"><span>{file ? <Check size={14} /> : '1'}</span> เลือกไฟล์</a><i />
          {file ? <a className="stepItem active" href="#design"><span>2</span> ตรวจแบบแนะนำ</a> : <span className="stepItem"><span>2</span> ตรวจแบบแนะนำ</span>}<i />
          <span className={`stepItem ${file ? 'active' : ''} ${done ? 'done' : ''}`}><span>{done ? <Check size={14} /> : '3'}</span> ดาวน์โหลด</span>
        </nav>
        <button className="mobilePreviewToggle" type="button" onClick={() => setShowPreview(x => !x)}><Eye size={14} /> {showPreview ? 'ซ่อนตัวอย่าง' : 'ดูตัวอย่างหน้าหนังสือ'}</button>
      </section>

      <div className="studioGrid">
        <section className="setupColumn" aria-label="ตั้งค่าหนังสือ">
          <article className="card uploadCard" id="upload">
            <SectionHeading number="01" title="เริ่มจากต้นฉบับของคุณ" hint="รองรับไฟล์ Microsoft Word (.docx)" complete={!!file} />
            <label className={`dropZone ${file ? 'hasFile' : ''}`} onDragOver={e => e.preventDefault()} onDrop={e => { e.preventDefault(); inspect(e.dataTransfer.files[0]); }}>
              <input type="file" accept=".docx" onChange={e => inspect(e.target.files?.[0])} />
              <span className="uploadIcon">{file ? <FileCheck2 size={23} /> : <Upload size={23} />}</span>
              <span className="uploadText"><b>{file ? file.name : 'ลากไฟล์มาวางตรงนี้'}</b><small>{file ? `${(file.size / 1024).toFixed(0)} KB · ${reading ? 'กำลังอ่านต้นฉบับ…' : notice.includes('อ่านไฟล์ไม่สำเร็จ') ? 'มีปัญหาในการอ่านไฟล์' : 'พร้อมจัดรูปเล่ม'}` : 'หรือคลิกเพื่อเลือกจากในเครื่อง'}</small></span>
              <span className="chooseFile">{file ? 'เปลี่ยนไฟล์' : 'เลือกไฟล์'} <ArrowRight size={14} /></span>
            </label>
            <button className="sampleLink" type="button" onClick={loadSample}><FileText size={15} /> ลองใช้ไฟล์ตัวอย่าง</button>
          </article>

          {!file ? <div className="nextStepsHint"><span className="nextHintIcon"><Sparkles size={18} /></span><div><b>เริ่มจากเลือกไฟล์ก่อน</b><p>ระบบจะอ่านต้นฉบับ แนะนำรูปแบบหนังสือ และตั้งค่าขอบให้เอง</p></div><span className="nextHintArrow"><ArrowRight size={16} /></span></div> : <>
            <article className="card designCard" id="design">
              <SectionHeading number="02" title="รูปแบบที่แนะนำ" hint="ระบบเลือกให้จากลักษณะเนื้อหา เปลี่ยนได้ทุกเมื่อ" complete />
              <div className="recommendedTemplate"><span className="templateThumb thumb0"><i /><i /><i /><i /></span><div className="templateInfo"><b>{design.label}</b><small>{design.description}</small></div><span className="recommendBadge"><Sparkles size={12} /> แนะนำ</span></div>
              <button className="changeTemplate" type="button" onClick={() => setShowTemplateOptions(x => !x)}>{showTemplateOptions ? 'ปิดตัวเลือก' : 'เปลี่ยนเทมเพลต'} <ChevronDown size={14} className={showTemplateOptions ? 'rotate' : ''} /></button>
              {showTemplateOptions && <div className="templateOptions"><div className="templateGrid">
                {templateEntries.slice(0, showAllTemplates ? templateEntries.length : 4).map(([id, item], index) => <button type="button" key={id} className={`templateCard ${template === id ? 'selected' : ''}`} onClick={() => { setTemplate(id); setShowTemplateOptions(false); }}>
                  <span className={`templateThumb thumb${index % 4}`}><i /><i /><i /><i /></span><span className="templateInfo"><b>{item.label}</b><small>{item.description}</small></span><span className="selectMark">{template === id && <Check size={13} />}</span>
                </button>)}
              </div>{templateEntries.length > 4 && <button className="moreTemplates" type="button" onClick={() => setShowAllTemplates(x => !x)}>{showAllTemplates ? 'แสดงเทมเพลตน้อยลง' : `ดูเทมเพลตทั้งหมด ${templateEntries.length} แบบ`} <ChevronDown size={15} className={showAllTemplates ? 'rotate' : ''} /></button>}</div>}
            </article>
            <article className="card bindingCard">
              <SectionHeading number="03" title="เลือกวิธีเข้าเล่ม" hint="ค่าเริ่มต้นคือสันกาว หากไม่แน่ใจใช้แบบนี้ได้" />
              <div className="bindingGrid">{editions.map(item => <button type="button" key={item.id} className={`bindingOption ${edition === item.id ? 'selected' : ''}`} onClick={() => setEdition(item.id)}>
                <span className="bindingIcon"><BookOpen size={18} /></span><span className="bindingInfo"><b>{item.name}</b><small>{item.short}</small><small className="bindingDetail">{item.desc} · ขอบใน {item.m[2]} ซม.</small></span><span className="radioMark">{edition === item.id && <i />}</span>
              </button>)}</div>
            </article>
          </>}

          {file && <details className="advanced card">
            <summary><span className="advancedIcon"><Settings2 size={16} /></span><span><b>ตั้งค่าเพิ่มเติม</b><small>ข้อมูลหนังสือ ขอบกระดาษ และการตรวจเนื้อหา</small></span><ChevronDown size={17} className="advancedChevron" /></summary>
            <div className="advancedBody">
              <div className="advancedGroup"><h3>ข้อมูลหนังสือและ Footer <small>ไม่บังคับ</small></h3><p>ระบบเติมข้อมูลที่อ่านได้จากต้นฉบับให้อัตโนมัติ</p>
                <div className="fields">{[['title', 'ชื่อหนังสือ'], ['subtitle', 'ชื่อรอง'], ['author', 'ผู้เขียน'], ['translator', 'ผู้แปล / ผู้เรียบเรียง'], ['imprint', 'สำนักพิมพ์ / ผู้ออกแบบ'], ['evenFooter', 'ชื่อหน้าคู่'], ['oddFooter', 'ชื่อหน้าคี่']].map(([key, label]) => <label key={key}>{label}<input value={meta[key]} placeholder="ไม่ต้องกรอกก็ได้" onChange={e => setMeta(key, e.target.value)} /></label>)}</div>
              </div>
              <div className="advancedGroup"><h3>ขอบกระดาษ <small>ซม.</small></h3><div className="marginGrid">{['บน', 'ล่าง', 'ด้านใน', 'ด้านนอก'].map((label, i) => <label key={label}>{label}<input type="number" step="0.1" value={values[i]} onChange={e => setMargins(x => ({ ...x, [edition]: values.map((v, j) => i === j ? Number(e.target.value) : v) }))} /></label>)}</div>{edition !== 'canva' && <label className="checkboxLine"><input type="checkbox" checked={mirror} onChange={e => setMirror(e.target.checked)} /> สลับขอบในและขอบนอกระหว่างหน้าคู่/หน้าคี่</label>}</div>
              <div className="advancedGroup"><div className="inspectorHead"><div><h3>ตรวจการจำแนกเนื้อหา</h3><p>{notice || 'ตรวจว่าหัวข้อและเนื้อหาถูกจัดประเภทถูกต้อง'}</p></div><span>{blocks.length} ส่วน</span></div>
                {blocks.length ? <div className="blockList">{blocks.map(block => <div className="blockRow" key={block.id}><span className={`confidence ${block.confidence < .7 ? 'low' : ''}`}>{Math.round(block.confidence * 100)}%</span><div className="blockText"><b>{block.text || '(ย่อหน้าว่าง)'}</b><small>{block.id} · แนะนำ: {types[block.suggested] || block.suggested}</small></div><select value={blockOverrides[block.id] || block.type} onChange={e => blockSelect(block.id, e.target.value)}>{Object.entries(types).map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></div>)}</div> : <p className="emptyInspector">เลือกไฟล์แล้วระบบจะแสดงรายการให้ตรวจทานที่นี่</p>}
              </div>
              <details className="dictionaryEditor"><summary><BookMarked size={15} /> จัดการพจนานุกรมไทย–อิสลาม</summary><p>เพิ่มคำเฉพาะหรือชื่อบุคคลเพื่อป้องกันการตัดบรรทัดผิด</p><div className="termRow"><select value={termKind} onChange={e => setTermKind(e.target.value)}><option value="islamic_terms">คำศัพท์อิสลาม</option><option value="compound_words">คำประสม</option><option value="proper_names">ชื่อเฉพาะ</option><option value="keep_together_phrases">วลีที่ไม่ให้แยกบรรทัด</option><option value="bound_prefixes">คำหน้าที่ต้องผูก</option><option value="abbreviations">คำย่อ</option></select><input value={term} onChange={e => setTerm(e.target.value)} placeholder="พิมพ์คำหรือชื่อ" /><button type="button" onClick={addTerm} disabled={!term.trim()}><Plus size={14} /> เพิ่ม</button></div></details>
              <details className="dictionaryEditor"><summary><Settings2 size={15} /> ปรับแต่งเทมเพลตนี้</summary><div className="overrideGrid"><label>ตำแหน่งหัวข้อบท<select value={design.heading_1?.align || 'left'} onChange={e => editPart('heading_1', 'align', e.target.value)}><option value="left">ชิดซ้าย</option><option value="center">กึ่งกลาง</option><option value="right">ชิดขวา</option></select></label><label>ขนาดหัวข้อย่อย<input type="number" step="0.5" value={design.heading_2?.size_pt || 17} onChange={e => editPart('heading_2', 'size_pt', Number(e.target.value))} /></label><label>ระยะหลังย่อหน้า<input type="number" step="1" value={design.paragraph_rhythm?.space_after_pt || 0} onChange={e => setTemplates(x => ({ ...x, [template]: { ...x[template], paragraph_rhythm: { ...x[template].paragraph_rhythm, space_after_pt: Number(e.target.value) } } }))} /></label><label>รูปแบบคำอ้างอิง<select value={design.quote_wahy?.style || 'bold_nobox'} onChange={e => editPart('quote_wahy', 'style', e.target.value)}><option value="bold_nobox">ตัวหนา ไม่มีกรอบ</option><option value="thin_left_bar">เส้นด้านซ้าย</option><option value="soft_box">กล่องสีอ่อน</option><option value="indent_nobar">ย่อหน้า ไม่มีกรอบ</option></select></label></div><div className="templateActions"><button type="button" onClick={saveTemplates}><Save size={14} /> บันทึกเทมเพลต</button><button type="button" onClick={duplicateTemplate}><Plus size={14} /> สร้างสำเนา</button></div></details>
            </div>
          </details>}

          <div className="downloadBar">
            <div className="downloadMessage"><span className={`downloadState ${done ? 'success' : ''}`}>{busy ? <LoaderCircle size={17} className="spin" /> : done ? <CheckCircle2 size={17} /> : <FileArchive size={17} />}</span><span><b>{done ? 'จัดหน้าเสร็จแล้ว' : file ? 'พร้อมจัดรูปเล่ม' : 'พร้อมเริ่มเมื่อคุณเลือกไฟล์'}</b><small aria-live="polite">{notice || 'ไม่ต้องกรอกข้อมูลก็เริ่มจัดหน้าได้'}</small></span></div>
            <button className="downloadButton" type="button" onClick={() => download('all')} disabled={!file || busy || reading}>{reading ? 'กำลังอ่านไฟล์…' : busy ? 'กำลังจัดหน้า…' : done ? 'ดาวน์โหลดอีกครั้ง' : 'จัดหน้าและดาวน์โหลด'} <ArrowRight size={17} /></button>
          </div>
          <details className="singleDownload"><summary>ต้องการดาวน์โหลดแยกทีละรูปแบบ?</summary><div>{editions.map(item => <button type="button" key={item.id} onClick={() => download(item.id)} disabled={!file || busy}><Download size={14} /> {item.name}</button>)}</div></details>
        </section>

        <aside className={`previewColumn ${showPreview ? 'previewVisible' : ''}`} aria-label="ตัวอย่างหน้าหนังสือ">
          <div className="previewSticky">
            <div className="previewTop"><div><span className="previewEyebrow"><i /> ตัวอย่างสด</span><h2>หน้าหนังสือของคุณ</h2></div><span className="pageCounter">หน้า 04 <AlignJustify size={14} /></span></div>
            <div className="previewToolbar"><div className="editionPills">{editions.map(item => <button type="button" key={item.id} className={edition === item.id ? 'active' : ''} onClick={() => setEdition(item.id)}>{item.name}</button>)}</div><button type="button" className="pageFlip" onClick={() => setFlip(x => !x)}>{flip ? 'หน้าคู่' : 'หน้าคี่'} <ChevronDown size={13} /></button></div>
            <div className="previewStage"><div className={`bookPage ${flip ? 'evenPage' : ''}`} style={{ background: currentEdition.paper }}>
              <div className="pageTopline"><span>{meta.imprint || 'TALIB CLUB'}</span><span>หนังสือ</span></div>
              <div className="pageBody"><span className="pageKicker">{template === 'minimal_lecture' ? 'บรรยายและถอดเสียง' : 'บทที่ ๑'}</span><h3>{meta.title || design.label}</h3><div className="pageAccent" />
                <p className="sampleThai">การจัดหน้าที่ดีช่วยให้ผู้อ่านติดตามเนื้อหาได้ต่อเนื่อง อ่านสบาย และมองเห็นส่วนสำคัญของหนังสืออย่างชัดเจน</p>
                <p className="sampleArabic" dir="rtl">بِسْمِ اللَّهِ الرَّحْمَٰنِ الرَّحِيمِ</p>
                <p className="sampleThai second">ความรู้เริ่มต้นจากการอ่าน การใคร่ครวญ และการนำสิ่งที่ได้เรียนรู้ไปปฏิบัติ</p>
                <div className="sampleQuote">“ผู้แสวงหาความรู้ ย่อมพบหนทางที่กว้างไกล”</div><span className="sampleSource">— แหล่งอ้างอิง · ๑:๑</span>
              </div>
              <div className="pageBottom"><span>{flip ? meta.evenFooter || meta.title || 'ชื่อหนังสือ' : 'Talib Club'}</span><b>{flip ? '4' : '5'}</b></div>
            </div></div>
            <div className="previewCaption"><span><CheckCircle2 size={15} /> ตัวอย่างเปลี่ยนตามรูปแบบที่เลือก</span><span>A5 · 14.8 × 21 ซม.</span></div>
            <div className="previewTip"><span><Sparkles size={16} /></span><p><b>จัดหน้าให้อัตโนมัติ</b><small>หัวข้อเริ่มหน้าใหม่ ชื่อไม่ขาดบรรทัด และรักษาสระไทยให้อ่านชัด</small></p></div>
          </div>
        </aside>
      </div>
      <footer className="siteFooter"><span>© TALIB CLUB</span><span>สร้างหนังสือที่อ่านสบาย ทีละขั้นตอน</span></footer>
    </main>
  </div>;
}
