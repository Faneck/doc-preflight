import argparse,json,sys,webbrowser
from pathlib import Path
from docpreflight.audit import inspect,AuditError,MAX_FILE
from docpreflight.server import create_server

def _read_file(p):
    p=Path(p)
    with p.open('rb') as f: data=f.read(MAX_FILE+1)
    if len(data)>MAX_FILE:raise AuditError('File exceeds 16 MiB.')
    return data

def main():
    parser=argparse.ArgumentParser(description='DocPreflight: local document preflight, not a safety certification.')
    sub=parser.add_subparsers(dest='command')
    cli=sub.add_parser('inspect');cli.add_argument('file');cli.add_argument('--template')
    srv=sub.add_parser('serve');srv.add_argument('--port',type=int,default=0);srv.add_argument('--no-browser',action='store_true')
    args=parser.parse_args()
    if args.command=='inspect':
        try:
            result=inspect(Path(args.file).name,_read_file(args.file),_read_file(args.template) if args.template else None)
            print(json.dumps(result.public(),ensure_ascii=False,indent=2));return 0
        except (AuditError,OSError) as exc:print(str(exc),file=sys.stderr);return 2
    server=create_server(getattr(args,'port',0))
    print(f'DocPreflight running locally: {server.origin}\nClose this terminal or press Ctrl+C to stop.',flush=True)
    if not getattr(args,'no_browser',False):webbrowser.open(server.origin)
    try:server.serve_forever()
    except KeyboardInterrupt:pass
    finally:server.server_close()
    return 0
if __name__=='__main__':raise SystemExit(main())
