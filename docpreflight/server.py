"""Small loopback-only browser interface; never persists uploaded documents."""
import base64,binascii,hmac,json,secrets,threading
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from docpreflight.audit import inspect,AuditError,MAX_FILE
from docpreflight.ai import review,AIError
WEB=Path(__file__).with_name('web')
MAX_REQUEST=46*1024*1024

def decode_file(data):
    if not isinstance(data,str) or len(data)>4*((MAX_FILE+2)//3):raise AuditError('Invalid or oversized document.')
    try:b=base64.b64decode(data,validate=True)
    except (ValueError,binascii.Error):raise AuditError('Invalid document encoding.') from None
    if not b or len(b)>MAX_FILE:raise AuditError('Document must be 1 byte to 16 MiB.')
    return b

class LocalServer(ThreadingHTTPServer):
    daemon_threads=True
    def __init__(self,port):
        super().__init__(('127.0.0.1',port),Handler)
        self.token=secrets.token_urlsafe(32)
        self.host=f'127.0.0.1:{self.server_port}'
        self.origin='http://'+self.host
        self.work=threading.BoundedSemaphore(1)

class Handler(BaseHTTPRequestHandler):
    def setup(self):
        super().setup()
        self.connection.settimeout(15)
    def log_message(self,*args):pass # Document names, content, token are not logged.
    def _send(self,status,body,mime='application/json; charset=utf-8'):
        if isinstance(body,dict):body=json.dumps(body,ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header('Content-Type',mime)
        self.send_header('Content-Length',str(len(body)))
        self.send_header('Cache-Control','no-store')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Referrer-Policy','no-referrer')
        self.send_header('X-Frame-Options','DENY')
        self.send_header('Content-Security-Policy',"default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'")
        self.end_headers();self.wfile.write(body)
    def _host(self):
        return self.headers.get('Host')==self.server.host
    def do_GET(self):
        if not self._host():return self._send(403,{'error':'Invalid local host.'})
        paths={'/':('index.html','text/html; charset=utf-8'),'/app.js':('app.js','application/javascript; charset=utf-8'),'/style.css':('style.css','text/css; charset=utf-8')}
        if self.path not in paths:return self._send(404,{'error':'Not found.'})
        filename,mime=paths[self.path]
        body=(WEB/filename).read_bytes()
        if filename=='index.html':body=body.replace(b'{{TOKEN}}',self.server.token.encode())
        self._send(200,body,mime)
    def do_POST(self):
        if not self._host() or self.headers.get('Origin')!=self.server.origin or not hmac.compare_digest(self.headers.get('X-DocPreflight-Token',''),self.server.token):
            return self._send(403,{'error':'Request not authorized.'})
        if self.path not in ('/api/inspect','/api/review'):return self._send(404,{'error':'Not found.'})
        if self.headers.get('Transfer-Encoding') or self.headers.get('Content-Type','').split(';')[0]!='application/json':
            return self._send(400,{'error':'Expected JSON with Content-Length.'})
        try:n=int(self.headers.get('Content-Length','0'))
        except ValueError:return self._send(400,{'error':'Invalid request length.'})
        if n<=0 or n>MAX_REQUEST:return self._send(413,{'error':'Request too large.'})
        if not self.server.work.acquire(blocking=False):return self._send(409,{'error':'Another analysis is in progress.'})
        try:
            raw=self.rfile.read(n)
            if len(raw)!=n:raise AuditError('Incomplete request.')
            body=json.loads(raw)
            if not isinstance(body,dict) or not isinstance(body.get('name'),str) or len(body['name'])>260:raise AuditError('Invalid input.')
            file=decode_file(body.get('data'))
            tpl=decode_file(body['template']) if body.get('template') is not None else None
            report=inspect(body['name'],file,tpl)
            if self.path=='/api/review':
                if body.get('consent') is not True:raise AuditError('Explicit local excerpt review consent required.')
                reply=review(body.get('model',''),report.text,body.get('language','en'))
                self._send(200,{'suggestions':reply,'excerpt_chars':report.public()['ai_sample_chars']})
            else:self._send(200,report.public())
        except (AuditError,AIError) as exc:self._send(400,{'error':str(exc)})
        except (TypeError,ValueError,UnicodeError,TimeoutError):self._send(400,{'error':'Invalid document or request.'})
        except Exception:self._send(500,{'error':'Analysis failed. No safe-sharing conclusion can be made.'})
        finally:self.server.work.release()

def create_server(port=0):return LocalServer(port)
