"""Optional actual-browser smoke test; requires playwright and Chromium."""
from pathlib import Path
import tempfile,threading,os,hashlib
from http.server import ThreadingHTTPServer
from test_ai import Handler
from playwright.sync_api import sync_playwright, expect
from docpreflight.server import create_server
root=Path(__file__).resolve().parents[1]
def main():
    mock=None
    try:
        mock=ThreadingHTTPServer(("127.0.0.1",11434),Handler)
        threading.Thread(target=mock.serve_forever,daemon=True).start()
    except OSError:
        print("Skipping AI UI mock: port 11434 busy.")
    server=create_server(0)
    threading.Thread(target=server.serve_forever,daemon=True).start()
    try:
        with sync_playwright() as p:
            b=p.chromium.launch(executable_path=os.environ.get('CHROMIUM','/usr/bin/chromium'),headless=True,args=['--no-sandbox'])
            context=b.new_context(viewport={'width':1360,'height':1000},accept_downloads=True)
            page=context.new_page();errors=[];external=[]
            page.on('pageerror',lambda e:errors.append(str(e)))
            page.on('request',lambda r:external.append(r.url) if not r.url.startswith(server.origin) else None)
            page.goto(server.origin)
            page.locator('#lang').select_option('ru')
            sample=root/'examples/sample.docx';original=hashlib.sha256(sample.read_bytes()).digest()
            page.locator('#file').set_input_files(str(sample))
            page.locator('#template').set_input_files(str(root/'examples/reference.docx'))
            page.locator('#inspect').click()
            expect(page.locator("#status")).to_contain_text("Проверка завершена",timeout=10000)
            assert page.locator('#findings').get_by_text('EMAIL',exact=False).count()>=1
            assert page.locator('#findings').get_by_text('STYLE_DIFF',exact=False).count()>=1
            assert page.locator('#findings').get_by_text('HIDDEN_TEXT',exact=False).count()>=1
            assert page.locator('#ai').is_disabled()
            page.locator('#consent').check()
            assert page.locator('#ai').is_enabled()
            if mock:
                page.locator("#ai").click()
                expect(page.locator("#aiText")).to_have_text("Check the wording.",timeout=10000)
                assert Handler.messages[-1]["keep_alive"]==0
            with page.expect_download() as di:page.locator('#save').click()
            import json
            with tempfile.TemporaryDirectory() as d:
                path=Path(d)/'report.json';di.value.save_as(path)
                report=json.loads(path.read_text())
                assert report['template'] and 'sample@example.test' not in path.read_text()
            screenshot=os.environ.get('DOCPREFLIGHT_SCREENSHOT')
            if screenshot: page.screenshot(path=screenshot,full_page=True)
            assert hashlib.sha256(sample.read_bytes()).digest()==original
            page.locator('#template').set_input_files([])
            page.locator('#file').set_input_files(str(root/'examples/sample.pdf'))
            page.locator('#inspect').click();expect(page.locator("#status")).to_contain_text("Проверка завершена",timeout=10000)
            assert page.locator('#findings').get_by_text('EMAIL',exact=False).count()>=1
            assert not errors,errors
            assert not external,external
            b.close()
    finally:
        server.shutdown();server.server_close()
        if mock:mock.shutdown();mock.server_close()
    print('Browser smoke passed: DOCX + template, PDF, language, export, original unchanged, no external browser requests; AI flow tested with local simulated Ollama if port available.')
if __name__=='__main__':main()
