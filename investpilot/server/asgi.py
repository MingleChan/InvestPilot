"""Optional same-origin FastAPI entry: python -m uvicorn investpilot.server.asgi:app --host 127.0.0.1 --port 8785."""
from fastapi import FastAPI,Request
from fastapi.responses import JSONResponse,FileResponse
from starlette.concurrency import run_in_threadpool
from .application import Service,STATIC,MAX_BODY
app=FastAPI(docs_url=None,redoc_url=None,openapi_url=None)
from investpilot.paths import DIST as dist
svc=Service()
@app.api_route('/{path:path}',methods=['GET','POST'])
async def route(path:str,request:Request):
    port=request.scope['server'][1];hosts={f'localhost:{port}',f'127.0.0.1:{port}'}
    hdr={'Cache-Control':'no-store','X-Frame-Options':'DENY','Referrer-Policy':'no-referrer','X-Content-Type-Options':'nosniff'}
    if request.headers.get('host','') not in hosts:return JSONResponse({'error':'仅本机提供服务'},403,headers=hdr)
    path='/'+path
    if path.startswith('/api/'):
        chunks=bytearray()
        async for chunk in request.stream():
            if len(chunks)+len(chunk)>MAX_BODY:return JSONResponse({'error':'文件过大'},413,headers=hdr)
            chunks.extend(chunk)
        code,result=await run_in_threadpool(svc.dispatch,request.method,path,dict(request.query_params),dict(request.headers),bytes(chunks),hosts)
        return JSONResponse(result,code,headers=hdr)
    if request.method=='GET' and path in STATIC and (dist/STATIC[path]).is_file():return FileResponse(dist/STATIC[path],headers=hdr)
    return JSONResponse({'error':'Not found'},404,headers=hdr)


@app.on_event('startup')
async def start_monitor():svc.monitor.start()
@app.on_event('shutdown')
async def stop_monitor():svc.monitor.stop()
