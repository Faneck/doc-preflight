import io, unittest, zipfile
from pypdf import PdfWriter
from docpreflight.audit import inspect, AuditError
W='http://schemas.openxmlformats.org/wordprocessingml/2006/main'
def wrap(body):
    return f'<w:document xmlns:w="{W}"><w:body>{body}</w:body></w:document>'
def doc(body, styles='', extras=None):
    f=io.BytesIO()
    with zipfile.ZipFile(f,'w',zipfile.ZIP_DEFLATED) as z:
        z.writestr('word/document.xml',wrap(body))
        if styles: z.writestr('word/styles.xml',f'<w:styles xmlns:w="{W}">{styles}</w:styles>')
        for k,v in (extras or {}).items(): z.writestr(k,v)
    return f.getvalue()
def pdf():
    w=PdfWriter();w.add_blank_page(200,200);w.add_metadata({'/Author':'A test author'})
    w.add_attachment('test.txt',b'synthetic')
    b=io.BytesIO();w.write(b);return b.getvalue()
def codes(r): return {f.code for f in r.findings}
class AuditTests(unittest.TestCase):
    def test_fragmented_email_and_hidden_comment(self):
        b=doc('<w:p><w:r><w:t>alice@</w:t></w:r><w:r><w:t>example.test</w:t></w:r></w:p><w:p><w:r><w:rPr><w:vanish/></w:rPr><w:t>secret</w:t></w:r></w:p>', extras={'word/comments.xml':f'<w:comments xmlns:w="{W}"><w:comment><w:p><w:r><w:t>private@example.test</w:t></w:r></w:p></w:comment></w:comments>'})
        r=inspect('sample.docx',b)
        self.assertTrue({'EMAIL','HIDDEN_TEXT','COMMENTS'}<=codes(r))
        self.assertNotIn('alice@example.test',str(r.public()))
        self.assertTrue(any(f.location.startswith('word/comments.xml') for f in r.findings if f.code=='EMAIL'))
    def test_style_and_direct_mismatch(self):
        sty=lambda half:f'<w:style w:type="paragraph" w:styleId="Normal"><w:rPr><w:sz w:val="{half}"/></w:rPr><w:pPr><w:jc w:val="left"/></w:pPr></w:style>'
        body='<w:p><w:pPr><w:pStyle w:val="Normal"/><w:jc w:val="center"/></w:pPr><w:r><w:t>Sample</w:t></w:r></w:p>'
        r=inspect('sample.docx',doc(body,sty(20)),doc('<w:p/>',sty(24)))
        self.assertTrue({'STYLE_DIFF','DIRECT_DIFF'}<=codes(r))
    def test_clean_matching_template(self):
        s='<w:style w:type="paragraph" w:styleId="Normal"><w:rPr><w:sz w:val="22"/></w:rPr></w:style>'
        b=doc('<w:p><w:r><w:t>Example paragraph.</w:t></w:r></w:p>',s)
        r=inspect('example.docx',b,b)
        self.assertFalse({'STYLE_DIFF','DIRECT_DIFF'}&codes(r))
        self.assertTrue(r.limitations)
    def test_pdf_metadata_attachment_no_text(self):
        r=inspect('example.pdf',pdf())
        self.assertTrue({'METADATA','ATTACHMENT','NO_TEXT'}<=codes(r))
        self.assertNotIn('A test author',str(r.public()))
    def test_bad_zip_and_bad_extension(self):
        for name in ('bad.docx','bad.exe','bad.pdf'):
            with self.subTest(name=name), self.assertRaises(AuditError): inspect(name,b'bad')
    def test_xml_dtd_refused(self):
        b=doc('<w:p/>',extras={'word/comments.xml':'<!DOCTYPE a [<!ENTITY x "x">]><a>&x;</a>'})
        with self.assertRaises(AuditError): inspect('bad.docx',b)
    def test_tracked_changes_and_toc(self):
        tpl=doc('<w:p><w:r><w:instrText> TOC \\o </w:instrText></w:r></w:p>')
        b=doc('<w:p><w:del><w:r><w:delText>old</w:delText></w:r></w:del></w:p>')
        r=inspect('x.docx',b,tpl)
        self.assertTrue({'TRACKED_CHANGES','TOC_MISSING'}<=codes(r))
    def test_pdf_encrypted(self):
        w=PdfWriter();w.add_blank_page(100,100);w.encrypt('test');b=io.BytesIO();w.write(b)
        with self.assertRaises(AuditError):inspect('encrypted.pdf',b.getvalue())
if __name__=='__main__': unittest.main()

class CoverageRegression(unittest.TestCase):
    def test_blank_pdf_does_not_offer_ai_text(self):
        r=inspect('blank.pdf',pdf())
        self.assertEqual(0,r.public()['ai_sample_chars'])
    def test_unrelated_xml_cannot_pass_as_word(self):
        b=io.BytesIO()
        with zipfile.ZipFile(b,'w') as z:z.writestr('word/document.xml','<unrelated/>')
        with self.assertRaises(AuditError):inspect('bad.docx',b.getvalue())
