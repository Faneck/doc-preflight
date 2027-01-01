import json, threading, unittest
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from docpreflight.ai import review, AIError
class Handler(BaseHTTPRequestHandler):
    messages=[]; remote=False
    def log_message(self,*a):pass
    def answer(self,payload):
        b=json.dumps(payload).encode();self.send_response(200);self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(b)));self.end_headers();self.wfile.write(b)
    def do_GET(self):
        record={'name':'qwen3:4b','size':2500000000}
        if self.remote:record['remote_model']='cloud'
        self.answer({'models':[record]})
    def do_POST(self):
        body=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        self.messages.append(body)
        self.answer({'done':True,'message':{'content':'Check the wording.'}})
class AITests(unittest.TestCase):
    def setUp(self):
        Handler.messages=[];Handler.remote=False
        self.server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start()
        self.port=self.server.server_port
    def tearDown(self):
        self.server.shutdown();self.server.server_close();self.thread.join()
    def test_local_request_and_unload(self):
        response=review('qwen3:4b','x'*8000,'en',port=self.port)
        self.assertEqual('Check the wording.',response)
        body=Handler.messages[0]
        self.assertEqual(0,body['keep_alive'])
        self.assertFalse(body['stream'])
        self.assertLess(len(body['messages'][-1]['content']),4500)
        self.assertIn('untrusted',body['messages'][0]['content'])
    def test_refuse_cloud_model(self):
        with self.assertRaises(AIError):review('qwen3:cloud','test','en',port=self.port)
        self.assertEqual([],Handler.messages)
    def test_remote_alias_refused(self):
        Handler.remote=True
        with self.assertRaises(AIError):review('qwen3:4b','test','en',port=self.port)
        self.assertEqual([],Handler.messages)
    def test_missing_model(self):
        with self.assertRaises(AIError):review('uninstalled:7b','test','en',port=self.port)
        self.assertEqual([],Handler.messages)
if __name__=='__main__':unittest.main()
