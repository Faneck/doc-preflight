"""Read-only, bounded structural and privacy checks. Findings are candidates."""
from dataclasses import dataclass, field, asdict
from io import BytesIO
from pathlib import PurePath
import re, zipfile, xml.etree.ElementTree as ET

MAX_FILE = 16 * 1024 * 1024
MAX_XML = 8 * 1024 * 1024
MAX_TOTAL_XML = 32 * 1024 * 1024
MAX_PDF_PAGES = 100
AI_SAMPLE = 4000
W = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'
EMAIL = re.compile(r'(?<![\w.+-])[\w.+-]+@[\w.-]+\.[A-Za-zА-Яа-я]{2,}(?![\w.-])')
PHONE = re.compile(r'(?<!\w)(?:\+\d{1,3}[ .()-]*)?(?:\(?\d{2,4}\)?[ .-]+){1,3}\d{2,4}(?!\w)')
IBAN = re.compile(r'\b[A-Z]{2}\d{2}(?:[ ]?[A-Z0-9]){11,30}\b')
class AuditError(ValueError): pass
@dataclass(frozen=True)
class Finding:
    code: str
    category: str
    location: str
    detail: str
    count: int = 1

@dataclass
class Report:
    kind: str
    findings: list[Finding] = field(default_factory=list)
    limitations: list[str] = field(default_factory=list)
    text: str = field(default='',repr=False)
    template: bool = False
    def add(self, code, category, location, detail, count=1):
        if count and len(self.findings)<1000:
            self.findings.append(Finding(code,category,location,detail,count))
        elif count and not any('1000' in x for x in self.limitations):
            self.limitations.append('Finding list capped at 1000 entries; results incomplete.')
    def public(self):
        return {'kind':self.kind,'template':self.template,'findings':[asdict(f) for f in self.findings],
                'limitations':self.limitations,'text_chars':len(self.text),'ai_sample_chars':min(len(self.text),AI_SAMPLE)}

def _tag(e): return e.tag.rsplit('}',1)[-1]
def _read_xml(z,name):
    info=z.getinfo(name)
    if info.file_size>MAX_XML: raise AuditError('XML part exceeds the safety limit.')
    data=z.read(info)
    # Reject declarations even in UTF-16 or UTF-32 (strip NUL bytes for check).
    if re.search(rb'<!\s*(DOCTYPE|ENTITY)',data.replace(b'\x00',b''),re.I):
        raise AuditError('XML declarations are not supported.')
    return ET.fromstring(data)

def _word_parts(data):
    try:
        with zipfile.ZipFile(BytesIO(data)) as z:
            infos=z.infolist(); names=[i.filename for i in infos]
            if len(names)!=len(set(names)) or len(names)>2000: raise AuditError('Ambiguous or oversized Word package.')
            if 'word/document.xml' not in names: raise AuditError('Not a DOCX package.')
            chosen=[i for i in infos if re.fullmatch(r'word/(?:document|styles|numbering|settings|header\d*|footer\d*|footnotes|endnotes|comments[^/]*)\.xml|docProps/[^/]+\.xml|(?:[^/]+/)*_rels/[^/]*\.rels|\[Content_Types\]\.xml',i.filename)]
            if sum(i.file_size for i in chosen)>MAX_TOTAL_XML: raise AuditError('Word XML exceeds safety limit.')
            parts={i.filename:_read_xml(z,i.filename) for i in chosen}
            main=parts['word/document.xml']
            if main.tag!=W+'document' or main.find(W+'body') is None:raise AuditError('Unsupported Word document structure.')
            return names,parts
    except (zipfile.BadZipFile,RuntimeError,ET.ParseError,KeyError,OSError,NotImplementedError) as exc:
        raise AuditError('Cannot read Word package.') from exc

def _paras(root):
    for p in root.iter(W+'p'):
        yield p,''.join((t.text or '') for t in p.iter() if t.tag in (W+'t',W+'delText'))

def _sensitive(r,text,loc):
    for code,pat,desc in [('EMAIL',EMAIL,'Possible email addresses'),('PHONE',PHONE,'Possible telephone numbers (may include other numbers)'),('IBAN',IBAN,'Possible IBAN-like identifiers')]:
        count=len(pat.findall(text))
        if count: r.add(code,'privacy',loc,desc,count)

def _truth(e): return e.attrib.get(W+'val','1').lower() not in ('0','false','off')

def _props(e):
    """Only properties with explicit values. Theme and layout aren't resolved."""
    if e is None:return {}
    res={}
    for container in e:
        if _tag(container) not in ('pPr','rPr'):continue
        for child in container:
            key=_tag(child)
            if key in ('sz','szCs','jc','outlineLvl','b','i','vanish'):
                v=child.get(W+'val','1' if key in ('b','i','vanish') else '')
                if v:res[key]=v
            if key in ('rFonts','ind','spacing'):
                allowed={'rFonts':('ascii','hAnsi','eastAsia','cs','asciiTheme','hAnsiTheme'),
                         'ind':('left','right','start','end','firstLine','hanging'),
                         'spacing':('before','after','line','lineRule')}[key]
                for a in allowed:
                    if W+a in child.attrib:res[key+'.'+a]=child.get(W+a)
    return res

def _styles(root):
    if root is None:return {},{},{}
    styles={}; bases={}; defaults={}
    dd=root.find(W+'docDefaults')
    if dd is not None:
        for x in dd:
            defaults.update(_props(x))
    for st in root.findall(W+'style'):
        sid=st.get(W+'styleId')
        if not sid or st.get(W+'type')!='paragraph':continue
        styles[sid]=_props(st)
        base=st.find(W+'basedOn')
        bases[sid]=base.get(W+'val') if base is not None else None
    return styles,bases,defaults

def _resolved(sid,st):
    styles,bases,defaults=st; chain=[]; seen=set()
    while sid in styles and sid not in seen:
        chain.append(styles[sid]);seen.add(sid);sid=bases.get(sid)
    out=defaults.copy()
    for x in reversed(chain):out.update(x)
    return out

def _pstyle(p):
    el=p.find(W+'pPr/'+W+'pStyle')
    return el.get(W+'val','Normal') if el is not None else 'Normal'

def _toc(root):
    # A field instruction may be fragmented across runs.
    return bool(re.search(r'\bTOC\b',' '.join((e.text or '') for e in root.iter(W+'instrText'))+' '+' '.join(e.get(W+'instr','') for e in root.iter(W+'fldSimple')),re.I))

def _template(r,parts,template):
    _,tparts=_word_parts(template)
    main=parts['word/document.xml']; ref=tparts['word/document.xml']
    curr=_styles(parts.get('word/styles.xml')); target=_styles(tparts.get('word/styles.xml'))
    used=set()
    for idx,(p,text) in enumerate(_paras(main),1):
        if not text.strip():continue
        style=_pstyle(p); location=f'word/document.xml: paragraph {idx}'
        if style not in target[0]:
            if style not in used: r.add('STYLE_UNKNOWN','format',location,'Paragraph style not explicitly defined in reference template.')
        else:
            expected=_resolved(style,target); actual=_resolved(style,curr)
            if style not in used:
                diff=sorted(k for k in expected.keys()&actual.keys() if expected[k]!=actual[k])
                if diff:r.add('STYLE_DIFF','format',location,'Declared style properties differ: '+', '.join(diff))
            direct=_props(p)
            diff=sorted(k for k in expected.keys()&direct.keys() if expected[k]!=direct[k])
            if diff:r.add('DIRECT_DIFF','format',location,'Direct paragraph properties differ: '+', '.join(diff))
            # Text run emphasis may be intentional. Candidate only.
            run_diffs=set()
            for run in p.iter(W+'r'):
                if not any((t.text or '').strip() for t in run.iter(W+'t')):continue
                rp=_props(run)
                run_diffs.update(k for k in expected.keys()&rp.keys() if (k.startswith('rFonts.') or k in ('sz','szCs')) and expected[k]!=rp[k])
            if run_diffs:r.add('RUN_FORMAT','format',location,'Direct run font/size differs (may be intentional): '+', '.join(sorted(run_diffs)))
        used.add(style)
    if _toc(ref) and not _toc(main):r.add('TOC_MISSING','format','word/document.xml','Reference contains a TOC field; target has no recognized TOC field.')
    refsects=list(ref.iter(W+'sectPr')); cursects=list(main.iter(W+'sectPr'))
    if len(refsects)==len(cursects):
        for i,(a,b) in enumerate(zip(cursects,refsects),1):
            for tag in ('pgMar','pgSz'):
                ca,cb=a.find(W+tag),b.find(W+tag)
                if ca is None or cb is None:continue
                diff=[k.rsplit('}',1)[-1] for k in ca.attrib.keys()&cb.attrib.keys() if ca.get(k)!=cb.get(k)]
                if diff:r.add('SECTION_DIFF','format',f'Section {i}','Declared '+tag+' differs: '+', '.join(sorted(diff)))
    elif refsects or cursects:
        r.add('SECTION_COUNT','format','word/document.xml','Section count differs from reference; check whether intentional.')

def _docx(data,r,template):
    names,parts=_word_parts(data)
    for name,root in parts.items():
        if name.startswith('docProps/'):
            fields=[_tag(e) for e in root.iter() if _tag(e) in ('creator','lastModifiedBy','Company','Manager','description','property') and ((e.text or '').strip() or len(e))]
            if fields:r.add('METADATA','privacy',name,'Personal/custom metadata fields present: '+', '.join(sorted(set(fields))),len(fields))
        if name.endswith('.rels'):
            n=sum(e.get('TargetMode','').lower()=='external' for e in root)
            if n:r.add('EXTERNAL_LINK','privacy',name,'External relationships; review before sharing.',n)
        if not name.startswith('word/') or not name.endswith('.xml') or name in ('word/styles.xml','word/numbering.xml','word/settings.xml'):continue
        if name.startswith('word/comments'):
            n=sum(_tag(e)=='comment' for e in root.iter())
            if n:r.add('COMMENTS','privacy',name,'Review comments, including resolved comments.',n)
        n=sum(_tag(e) in ('ins','del','moveFrom','moveTo') or _tag(e).endswith('PrChange') for e in root.iter())
        if n:r.add('TRACKED_CHANGES','privacy',name,'Revision markup can contain prior text.',n)
        n=sum(_truth(e) for e in root.iter() if e.tag in (W+'vanish',W+'webHidden'))
        if n:r.add('HIDDEN_TEXT','privacy',name,'Hidden-text declarations (inspect effective visibility).',n)
        for i,(p,text) in enumerate(_paras(root),1):
            loc=f'{name}: paragraph {i}';_sensitive(r,text,loc)
            if re.search(r' {2,}',text.strip()):r.add('DOUBLE_SPACE','format',loc,'Multiple consecutive spaces; check if intended.')
            # Restrict AI input to visible main body; deleted/hidden runs excluded.
            if name=='word/document.xml' and len(r.text)<48000:
                excluded={id(x) for parent in p.iter() if parent.tag in (W+'del',W+'moveFrom') for x in parent.iter()}
                visible=[]
                for run in p.iter(W+'r'):
                    if id(run) in excluded or any(_truth(e) for e in run.iter(W+'vanish')):continue
                    visible.extend(t.text or '' for t in run.iter(W+'t'))
                r.text=(''+r.text+'\n'+''.join(visible))[:48000]
    n=sum(name.startswith(('word/embeddings/','word/activeX/')) or name.lower().endswith('vbaproject.bin') for name in names)
    if n:r.add('EMBEDDED','privacy','DOCX package','Embedded objects or macro components present.',n)
    if template is not None:r.template=True;_template(r,parts,template)
    if not r.text.strip():r.add('NO_TEXT','coverage','word/document.xml','No main-body text extracted; check images and unsupported structures.')
    r.limitations.extend(['DOCX structural checks only; no Word page rendering, full inherited formatting, fields evaluation or OCR.',
                          'Headers/footers/comments are inspected as XML. Hidden text inherited from styles, images, identifiers and content outside scanned parts can be missed.'])

def _pdf(data,r):
    try:
        from pypdf import PdfReader
    except ImportError as exc:raise AuditError('PDF support requires pypdf. Install requirements.txt.') from exc
    try:
        if not data.startswith(b'%PDF-'):raise AuditError('Missing PDF header.')
        reader=PdfReader(BytesIO(data),strict=False)
        if reader.is_encrypted:raise AuditError('Encrypted PDF is not supported. Use an authorized decrypted copy.')
        if len(reader.pages)>MAX_PDF_PAGES:raise AuditError('PDF exceeds 100-page prototype limit.')
        metadata=reader.metadata or {}
        fields=[str(k) for k,v in metadata.items() if k in ('/Author','/Creator','/Subject','/Keywords','/Title') and str(v).strip()]
        if fields:r.add('METADATA','privacy','PDF metadata','Review metadata fields: '+', '.join(fields),len(fields))
        root=reader.root_object; names=root.get('/Names')
        if names is not None:
            names=names.get_object()
            if '/EmbeddedFiles' in names:r.add('ATTACHMENT','privacy','PDF catalog','Embedded file name tree present.')
            if '/JavaScript' in names:r.add('ACTIVE_CONTENT','privacy','PDF catalog','JavaScript name tree present; not executed.')
        if '/OpenAction' in root or '/AA' in root:r.add('ACTIVE_CONTENT','privacy','PDF catalog','Open action or additional actions present; not executed.')
        if '/AF' in root:r.add('ATTACHMENT','privacy','PDF catalog','Associated file entries present.')
        if '/Metadata' in root:r.add('METADATA','privacy','PDF catalog','XMP metadata stream present; content not inspected.')
        for i,page in enumerate(reader.pages,1):
            loc=f'Page {i}'
            if page.get('/Annots'):r.add('ANNOTATION','privacy',loc,'Annotations or links present; review their contents.',len(page['/Annots']))
            if page.get('/AF'):r.add('ATTACHMENT','privacy',loc,'Associated file entries present.')
            text=page.extract_text() or ''
            if not text.strip():r.add('NO_TEXT','coverage',loc,'No extractable text; image/scanned content not checked.')
            _sensitive(r,text,loc)
            if text.strip() and len(r.text)<48000:r.text=(r.text+f'\n[Page {i}]\n'+text)[:48000]
        r.limitations.append('PDF text/structure checks only; no OCR, visual inspection, annotation body inspection or PDF forensic analysis.')
    except AuditError:raise
    except Exception as exc:raise AuditError('Cannot parse this PDF safely.') from exc

def inspect(name:str,data:bytes,template:bytes|None=None)->Report:
    if not isinstance(data,bytes) or not data or len(data)>MAX_FILE:raise AuditError('File must be nonempty and at most 16 MiB.')
    if template is not None and (not isinstance(template,bytes) or not template or len(template)>MAX_FILE):raise AuditError('Template must be a DOCX at most 16 MiB.')
    ext=PurePath(name).suffix.lower()
    if ext not in ('.docx','.pdf'):raise AuditError('Only DOCX and PDF are supported.')
    if ext=='.pdf' and template is not None:raise AuditError('Reference comparison is DOCX-only.')
    r=Report(ext[1:])
    if ext=='.docx':_docx(data,r,template)
    else:_pdf(data,r)
    r.text=r.text.strip()
    r.limitations.append('Candidate findings only, not a guarantee of safe sharing. No files are modified. Personal names and other identifiers may be missed.')
    return r
