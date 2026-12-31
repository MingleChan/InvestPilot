"""Local draft parsing, including optional spreadsheet/OCR runtimes; never writes."""
import base64,binascii,csv,io,zipfile,shutil,subprocess
from pathlib import Path
from investpilot.data.domain import Invalid
ALIASES={'类型':'type','账户':'account','日期':'date','来源':'source','流水号':'ref','标的':'instrument','数量':'qty','期初总成本':'cost','价格':'price','金额':'amount','手续费':'fee','税费':'tax','比例':'ratio','转入账户':'to','流前净资产':'pre_nav','对方流前净资产':'to_pre_nav','行业':'industry'}
COLS=set('type account date source ref instrument qty cost price amount fee tax ratio to pre_nav to_pre_nav industry currency'.split())
def table(items):
    it=iter(items);header=next(it,None)
    if not header:raise Invalid('文件没有标题行')
    cols=[str(x or '').strip() for x in header];cols=[ALIASES.get(k,k) for k in cols]
    if len(cols)>26 or len(set(cols))!=len(cols) or set(cols)-COLS or not {'date','account','type','source'}<=set(cols):raise Invalid('标题重复、未知或缺少 type/account/date/source；可下载模板')
    rows=[]
    for n,rr in enumerate(it,2):
        if not any(x not in ('',None) for x in rr):continue
        if len(rr)>len(cols) and any(x not in ('',None) for x in rr[len(cols):]):raise Invalid(f'第 {n} 行多出列')
        row={}
        for k,v in zip(cols,rr):
            if v in (None,''):continue
            if k=='date' and hasattr(v,'strftime'):v=v.strftime('%Y-%m-%d')
            row[k]=str(v).strip()
        rows.append(row)
        if len(rows)>500:raise Invalid('最多 500 行')
    if not rows:raise Invalid('只有标题，没有待确认流水')
    return dict(rows=rows,ocr_text='',notice='草稿未写入。核对后先预览，再确认。')
def decode(req):
    filename=req.get('filename');s=req.get('base64')
    if not isinstance(filename,str) or not isinstance(s,str) or len(s)>980000:raise Invalid('限 700 KiB 本地文件')
    try:b=base64.b64decode(s,validate=True)
    except (ValueError,binascii.Error):raise Invalid('文件编码错误')
    if len(b)>700*1024:raise Invalid('文件超过 700 KiB')
    ext=Path(filename).suffix.lower()
    if ext=='.csv':
        for enc in ('utf-8-sig','gb18030'):
            try:raw=b.decode(enc);break
            except UnicodeError:pass
        else:raise Invalid('CSV 非 UTF-8 或 GB18030')
        try:return table(csv.reader(io.StringIO(raw),strict=True))
        except csv.Error as e:raise Invalid('CSV 格式错误') from e
    if ext=='.xlsx':
        try:import openpyxl
        except ImportError:raise Invalid('未安装本地 openpyxl，请保存为 CSV')
        try:
            with zipfile.ZipFile(io.BytesIO(b)) as z:
                if len(z.infolist())>120 or sum(x.file_size for x in z.infolist())>5*1024*1024:raise Invalid('工作簿展开过大')
                for n in z.namelist():
                    if n.endswith(('.xml','.rels')):
                        raw=z.read(n)
                        if b'<!DOCTYPE' in raw.upper() or b'<!ENTITY' in raw.upper() or b'TargetMode="External"' in raw:raise Invalid('不接受外部引用或 XML 实体')
                    if 'vba' in n.lower():raise Invalid('不接受宏')
            wb=openpyxl.load_workbook(io.BytesIO(b),read_only=True,keep_links=False)
            try:
                if len(wb.sheetnames)!=1:raise Invalid('请仅保留一张导入工作表')
                sh=wb.active
                if (sh.max_row or 0)>501 or (sh.max_column or 0)>26:raise Invalid('工作表过大')
                def cells():
                    for n,line in enumerate(sh.iter_rows(),1):
                        if n>501 or len(line)>26:raise Invalid('工作表过大')
                        if any(c.data_type=='f' for c in line):raise Invalid('公式不能作为交易凭据，请粘贴为值')
                        yield [c.value for c in line]
                return table(cells())
            finally:wb.close()
        except Invalid:raise
        except Exception as e:raise Invalid('无法读取工作簿') from e
    if ext in ('.png','.jpg','.jpeg'):
        try:from PIL import Image
        except ImportError:raise Invalid('无本地 Pillow；请手工录入')
        exe=shutil.which('tesseract')
        if not exe:raise Invalid('未安装本地 Tesseract；请手工录入，不会上传截图')
        try:
            with Image.open(io.BytesIO(b)) as im:
                if im.format not in ('JPEG','PNG') or im.width*im.height>8_000_000:raise Invalid('仅允许 800 万像素内 PNG／JPEG')
                im.verify()
            cfg=subprocess.run([exe,'--list-langs'],capture_output=True,timeout=4).stdout.decode('utf8','replace').splitlines()
            lang='chi_sim+eng' if 'chi_sim' in cfg and 'eng' in cfg else 'chi_sim' if 'chi_sim' in cfg else 'eng'
            p=subprocess.run([exe,'stdin','stdout','-l',lang,'--psm','6'],input=b,capture_output=True,timeout=18)
            if p.returncode:raise Invalid('本地文字识别失败，请手工录入')
            raw=p.stdout.decode('utf8','replace').strip()[:12000]
            if not raw:raise Invalid('未识别到文本，未猜测任何数字')
            return dict(rows=[],ocr_text=raw,notice='离线 OCR：'+lang+'，仅作对照草稿，请人工映射并核对后确认。')
        except Invalid:raise
        except Exception as e:raise Invalid('无法识别该图片；请手工录入') from e
    raise Invalid('支持 CSV、XLSX、PNG 和 JPEG')
