import base64,http.client,json,threading,unittest,subprocess,sys,tempfile
from pathlib import Path
from docpreflight.server import create_server
from test_audit import doc
class ServerTests(unittest.TestCase):
    def setUp(self):
        self.server=create_server(0)
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start()
        self.port=self.server.server_port
        self.origin=f'http://127.0.0.1:{self.port}'
    def tearDown(self):
        self.server.shutdown();self.server.server_close();self.thread.join()
    def call(self,path,body=None,headers=None):
        c=http.client.HTTPConnection('127.0.0.1',self.port,timeout=10)
        h={} if headers is None else headers.copy()
        if body is not None:h.setdefault('Content-Type','application/json')
        c.request('GET' if body is None else 'POST',path,body=json.dumps(body) if body is not None else None,headers=h)
        r=c.getresponse();data=r.read();status=r.status;c.close();return status,data
    def test_root_csp_and_protected_request(self):
        status,body=self.call('/')
        self.assertEqual(200,status);self.assertIn(self.server.token.encode(),body)
        self.assertEqual(403,self.call('/api/inspect',{})[0])
        h={'Origin':'https://example.test','X-DocPreflight-Token':self.server.token}
        self.assertEqual(403,self.call('/api/inspect',{},h)[0])
    def test_readonly_report_through_http(self):
        b=doc('<w:p><w:r><w:t>test@example.test</w:t></w:r></w:p>')
        h={'Origin':self.origin,'X-DocPreflight-Token':self.server.token}
        status,data=self.call('/api/inspect',{'name':'fake.docx','data':base64.b64encode(b).decode()},h)
        self.assertEqual(200,status)
        self.assertIn('EMAIL',[f['code'] for f in json.loads(data)['findings']])
        self.assertNotIn(b'test@example.test',data)
    def test_host_rejected_and_no_path_access(self):
        self.assertEqual(403,self.call('/',headers={'Host':'external.example'})[0])
        self.assertEqual(404,self.call('/../../etc/passwd')[0])
    def test_cli_inspect(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'x.docx';p.write_bytes(doc('<w:p><w:r><w:t>hello@example.test</w:t></w:r></w:p>'))
            r=subprocess.run([sys.executable,'-m','docpreflight','inspect',str(p)],capture_output=True,check=True)
            self.assertIn('EMAIL',[f['code'] for f in json.loads(r.stdout)['findings']])
if __name__=='__main__':unittest.main()
