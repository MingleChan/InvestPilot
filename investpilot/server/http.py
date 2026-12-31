"""Start the local read-only data desk and the separate fictional demo. Python 3.10+."""
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from urllib.parse import urlsplit
import webbrowser,json,mimetypes,sqlite3
from investpilot.server.application import Service,STATIC,parameters,MAX_BODY
from investpilot.paths import DIST as ROOT
def serve(args):
    if not (ROOT/'data.html').is_file():
        raise SystemExit('缺少前端构建产物。请运行 python -m investpilot install，然后运行 python -m investpilot build。')
    service=Service()
    class Handler(BaseHTTPRequestHandler):
        def handle_req(self):
            parts=urlsplit(self.path);method=self.command
            hosts={'127.0.0.1:'+str(self.server.server_port),'localhost:'+str(self.server.server_port)}
            headers={k.lower():v for k,v in self.headers.items()};data=b'';typ='application/json; charset=utf-8'
            if headers.get('host') not in hosts:s,val=403,{'error':'仅本机提供服务'}
            elif parts.path.startswith('/api/'):
                try:n=int(headers.get('content-length',0))
                except ValueError:n=-1
                if n<0 or n>MAX_BODY:s,val=413,{'error':'请求大小非法（最多 1 MiB）'}
                elif headers.get('transfer-encoding'):s,val=400,{'error':'不接受分块上传'}
                else:
                    try:s,val=service.dispatch(method,parts.path,parameters(parts.query),headers,self.rfile.read(n) if n else b'',hosts)
                    except (sqlite3.Error,OSError):s,val=503,{'error':'本地数据仓库不可用；检查空间和权限'}
            elif method=='GET' and parts.path in STATIC:
                p=ROOT/STATIC[parts.path]
                try:data=p.read_bytes();s=200;typ=(mimetypes.guess_type(p.name)[0] or 'application/octet-stream')+'; charset=utf-8';val=None
                except OSError:s,val=404,{'error':'资源不存在，请检查安装包'}
            else:s,val=404,{'error':'Not found'}
            if val is not None:data=json.dumps(val,ensure_ascii=False).encode()
            self.send_response(s);self.send_header('Content-Type',typ);self.send_header('Content-Length',str(len(data)));self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.send_header('Referrer-Policy','no-referrer');self.send_header('X-Frame-Options','DENY');self.end_headers()
            try:self.wfile.write(data)
            except (BrokenPipeError,ConnectionResetError):pass
        do_GET=do_POST=handle_req
        def log_message(self,*_):pass
    with ThreadingHTTPServer(('127.0.0.1',args.port),Handler) as http:
        url=f'http://127.0.0.1:{http.server_port}/'+('' if args.workspace=='demo' else args.workspace);print('InvestPilot:',url,flush=True)
        if not args.no_browser:webbrowser.open(url)
        service.monitor.start()
        try:http.serve_forever()
        except KeyboardInterrupt:pass
        finally:service.monitor.stop()


if __name__ == '__main__':
    from investpilot.__main__ import parser
    options = parser().parse_args()
    if options.command != 'serve' or not 0 <= options.port <= 65535:
        raise SystemExit('Expected serve options and a port in 0..65535.')
    serve(options)
