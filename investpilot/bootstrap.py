"""Cross-platform, project-local installer. Checks are offline; no provider API is called."""
import argparse
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parent.parent
MIN_PY = (3, 11, 5)
VIEWS = ('assets', 'data', 'funds', 'lab', 'monitor', 'research', 'review', 'strategies')
OUTPUTS = {'index.html', 'app.js', 'app.css', 'InvestPilot.html', 'THIRD_PARTY_NOTICES.txt',
           'evidence.json', 'holdings.csv', 'manifest.webmanifest', 'investpilot-icon.svg',
           *(f'{name}.{ext}' for name in VIEWS for ext in ('html', 'js', 'css'))}
STATE = '.bootstrap'
class SetupError(RuntimeError):
    pass

def info(msg):
    print('[InvestPilot]', msg, file=sys.stderr, flush=True)

def pins(path, seen=None):
    """Read exact pins, following relative includes; incompatible declarations are errors."""
    found = {} if seen is None else seen
    for line in path.read_text(encoding='utf-8').splitlines():
        line = line.split('#')[0].strip()
        if not line:
            continue
        if line.startswith('-r '):
            pins(path.parent / line[3:].strip(), found)
            continue
        m = re.fullmatch(r'([a-zA-Z][a-zA-Z0-9_]*)==([a-zA-Z0-9.]+)', line)
        if not m or (m[1] in found and found[m[1]] != m[2]):
            raise SetupError(f'Invalid or conflicting pin in {path.name}: {line}')
        found[m[1]] = m[2]
    return found

def environment():
    e = os.environ.copy()
    for k in ('PYTHONPATH','PYTHONHOME','PIP_USER','PIP_PREFIX','PIP_TARGET','PIP_ROOT','PIP_REQUIRE_VIRTUALENV'):
        e.pop(k, None)
    e.update(PYTHONNOUSERSITE='1', PYTHONDONTWRITEBYTECODE='1', PIP_DISABLE_PIP_VERSION_CHECK='1',
             npm_config_audit='false', npm_config_fund='false', npm_config_update_notifier='false')
    # Do not require a writable home directory for npm package downloads.
    e.setdefault("npm_config_cache",str(ROOT/STATE/"npm-cache"))
    return e

def command(args, *, capture=False):
    return subprocess.run(list(map(str,args)), cwd=ROOT, env=environment(), stdin=None,
                          stdout=subprocess.PIPE if capture else sys.stderr,
                          stderr=subprocess.PIPE if capture else None, text=capture,
                          encoding='utf-8' if capture else None, errors='replace' if capture else None)

def diagnostic(raw):
    # Never echo subprocess output: package indexes, proxy URLs and even pip's
    # "Looking in indexes:" line can contain passwords or tokens in paths/queries.
    text=raw.lower()
    categories=(
        (('investpilot_unmanaged_dist',),'dist contains personal or unrecognized files; back up and move them outside dist before rebuilding (nothing was replaced)'),
        (('certificate_verify_failed','sslerror','self-signed','unable to get local issuer'),'TLS certificate validation failed; check the approved CA and proxy'),
        (('eacces','eperm','permission denied','access is denied'),'permission denied; use a writable project directory'),
        (('enospc','no space left'),'insufficient disk space'),
        (('timed out','etimedout','econn','network','proxyerror','eai_again','name resolution'),'network, proxy, or package registry unreachable'),
        (('no matching distribution','could not find a version','etarget'),'pinned package unavailable for this platform, interpreter, or package index'),
        (('eintegrity','checksum'),'package integrity check failed; check the cache and configured registry'),
        (('ensurepip','no module named pip'),'Python venv/pip support is missing'),
        (('module not found','cannot find module','could not resolve'),'a required module could not be resolved'),
    )
    return next((message for tokens,message in categories if any(t in text for t in tokens)),
                'inspect the package source, platform, and project permissions')

def required(args, label):
    info(label + '...')
    result=command(args,capture=True)
    if result.returncode:
        raise SetupError(f'{label} failed (exit {result.returncode}): '
                         +diagnostic(result.stdout+' '+result.stderr)+'. Correct the problem and rerun.')

def local_python():
    return ROOT / '.venv' / ('Scripts/python.exe' if os.name=='nt' else 'bin/python')

_PROBE = """
import importlib, importlib.metadata as md, json, os, sys
bad=[]
if sys.version_info < (3,11,5) or sys.prefix == sys.base_prefix or os.path.realpath(sys.prefix)!=os.path.realpath(sys.argv[1]):
    print('invalid project interpreter or Python <3.11.5'); sys.exit(3)
def no_net(event,args):
    if event in ('socket.connect','socket.getaddrinfo'): raise RuntimeError('network not allowed in import probe')
sys.addaudithook(no_net)
apis={'akshare':('stock_zh_a_hist_em',), 'baostock':('login','query_history_k_data_plus'),
      'truststore':('inject_into_ssl',),'duckdb':('connect',),'fastapi':('FastAPI','Request'),
      'uvicorn':('run',)}
for name, expected in json.loads(sys.argv[2]).items():
    try:
        got=md.version(name)
        if got!=expected: bad.append(f'{name}: {got} != {expected}')
        else:
            module=importlib.import_module('playwright.sync_api' if name=='playwright' else name)
            for attr in apis.get(name,()):
                if not callable(getattr(module,attr,None)): raise ImportError('missing API '+attr)
    except Exception as e: bad.append(f'{name}: {type(e).__name__}')
if bad: print('INVESTPILOT_PROBE:'+json.dumps(bad)); sys.exit(2)
"""
def python_problems(py, wanted):
    folder = py.parents[1]
    cfg = folder/'pyvenv.cfg'
    if folder.is_symlink():
        raise SetupError('Refusing to modify a symlinked .venv; use a project-local virtual environment.')
    if not py.is_file():
        if folder.exists():
            raise SetupError('Incomplete .venv: project Python is missing. Rename .venv as a backup and retry; nothing was deleted.')
        return ['.venv missing']
    if not cfg.is_file() or not re.search(r'^include-system-site-packages\s*=\s*false\s*$', cfg.read_text().lower(), re.M):
        raise SetupError('Existing .venv is not isolated. Rename it as a backup and retry.')
    p = command([py,'-I','-B','-c',_PROBE,folder,json.dumps(wanted)],capture=True)
    if p.returncode not in (0,2):
        raise SetupError('Invalid .venv (need project-local Python >=3.11.5). Rename it as a backup and retry.')
    if p.returncode:
        reports=[line for line in p.stdout.splitlines() if line.startswith('INVESTPILOT_PROBE:')]
        if reports:
            reasons=json.loads(reports[-1].split(':',1)[1])
            return [x for x in reasons if isinstance(x,str) and re.fullmatch(r'[A-Za-z0-9_.:+!= -]+',x)] or ['Python import check failed']
        return ['Python import check failed']
    p = command([py,'-I','-B','-m','pip','check'], capture=True)
    return [] if not p.returncode else ['pip check: installed dependency graph is inconsistent']

def pip_usable(py):
    return command([py,'-I','-B','-m','pip','--version'],capture=True).returncode==0

def ensure_local_pip(py):
    """Recover *only* this project's pip, from Python's bundled offline wheels."""
    if pip_usable(py): return False
    expected=ROOT/'.venv'
    valid = command([py,'-I','-B','-c',
        "import os,sys;sys.exit(not (sys.prefix!=sys.base_prefix and os.path.realpath(sys.prefix)==os.path.realpath(sys.argv[1])))",
        expected],capture=True)
    if valid.returncode:
        raise SetupError('Refusing pip repair outside the project .venv.')
    info('Restoring the project-local pip from Python ensurepip (offline)...')
    # ensurepip itself is stdlib and disables index access. When pip's dist-info
    # survives but its module is damaged, ensurepip can report already satisfied.
    command([py,'-I','-B','-m','ensurepip','--upgrade','--default-pip'],capture=True)
    if pip_usable(py): return True
    # For a metadata-only or half-installed pip, load the exact bundled wheel
    # directly, without importing the damaged site-package or deleting the venv.
    rescue = """
import ensurepip,os,runpy,sys,sysconfig
from pathlib import Path
if sys.prefix==sys.base_prefix or Path(sys.prefix).resolve()!=Path(sys.argv[1]).resolve():sys.exit(2)
roots=[Path(ensurepip.__file__).parent/'_bundled']
system_wheels=sysconfig.get_config_var('WHEEL_PKG_DIR')
if system_wheels:roots.append(Path(system_wheels))
wheel=next((p for root in roots for p in root.glob('pip-'+ensurepip.version()+'-*.whl')),None)
if wheel is None:sys.exit(3)
# Ignore user pip configuration for this offline seed repair, including configured
# install targets, mirrors, proxies or log files. No provider data is accessed.
for k in list(os.environ):
    if k.upper().startswith('PIP_'):del os.environ[k]
os.environ['PIP_CONFIG_FILE']=os.devnull
sys.path.insert(0,str(wheel))
sys.argv=['pip','--disable-pip-version-check','--require-virtualenv','install','--no-index',
          '--no-deps','--ignore-installed','--no-user','--prefix',sys.prefix,str(wheel)]
runpy.run_module('pip',run_name='__main__',alter_sys=True)
"""
    command([py,'-I','-B','-c',rescue,expected],capture=True)
    if not pip_usable(py):
        raise SetupError('Project .venv pip repair failed: install a Python with venv/ensurepip, or rename the damaged .venv as a backup and retry. No system pip was used.')
    return True

def ensure_python(py, wanted, reqs):
    problems = python_problems(py, wanted)
    if not problems:
        return
    info('Python: ' + '; '.join(problems))
    if not py.is_file():
        required([sys.executable,'-I','-m','venv',ROOT/'.venv'], 'create local .venv (needs the Python venv module)')
    if ensure_local_pip(py) and not python_problems(py,wanted):
        return  # Only pip was broken: do not contact a package registry.
    base = [py,'-I','-m','pip','--require-virtualenv','install','--no-user','--prefix',ROOT/'.venv']
    args = [*base,*(v for path in reqs for v in ('-r',path))]
    required(args, 'install Python dependencies; check access to your package index and TLS certificates')
    remaining = python_problems(py,wanted)
    if remaining:
        # A distribution can have valid metadata but damaged files. Repair named
        # top-level packages first, without reinstalling other healthy packages.
        names = [name for name in wanted if any(
            re.search(r'(?:^|; )'+re.escape(name)+r': ',reason) for reason in remaining)]
        if names:
            info('Repairing installed package files: ' + ', '.join(names))
            required([*base,'--force-reinstall','--no-deps',*(f'{n}=={wanted[n]}' for n in names)],
                     'repair damaged Python package files')
            remaining=python_problems(py,wanted)
    if remaining:
        info('Repairing broken transitive dependencies: ' + '; '.join(remaining))
        required([*args,'--force-reinstall'], 'repair local Python dependency closure')
        remaining = python_problems(py,wanted)
    if remaining:
        raise SetupError('Python post-install verification failed: ' + '; '.join(remaining))

def digest(path, *, normalize=False):
    data=path.read_bytes()
    if normalize: data=data.replace(b'\r\n',b'\n')
    return hashlib.sha256(data).hexdigest()

def dist_problems():
    dist=ROOT/'dist'
    try:
        record=json.loads((dist/'build-manifest.json').read_text(encoding='utf-8'))
        if record.get('schema')!=1 or set(record['outputs'])!=OUTPUTS:
            return ['dist manifest invalid']
        for file in sorted(OUTPUTS):
            path=dist/file
            if not path.is_file() or not path.stat().st_size or digest(path)!=record['outputs'][file]:
                return [f'dist/{file} missing or changed']
        # A binary-only distribution need not carry sources.
        if (ROOT/'frontend/src').is_dir():
            files=[ROOT/f for f in ('package.json','package-lock.json','tools/build-frontend.mjs','tools/protect-dist.mjs','tsconfig.json','THIRD_PARTY_NOTICES.txt')]
            for d in ('frontend', 'templates'):
                files.extend(p for p in (ROOT/d).rglob('*') if p.is_file())
            actual={p.relative_to(ROOT).as_posix():digest(p,normalize=True) for p in files}
            if actual!=record['inputs']:
                return ['frontend sources or lock changed since last build']
        return []
    except (OSError,ValueError,KeyError,TypeError,AttributeError):
        return ['dist build manifest missing or broken']

def node_tools():
    node=shutil.which('node')
    npm=shutil.which('npm.cmd' if os.name=='nt' else 'npm')
    if not node or not npm:
        raise SetupError('Source/full installation needs Node.js >=18 and npm >=9 on PATH. A complete prebuilt zip can start without Node.')
    for prog,minimum in ((node,18),(npm,9)):
        p=command([prog,'--version'],capture=True)
        m=re.match(r'^v?(\d+)',p.stdout.strip())
        if p.returncode or not m or int(m[1])<minimum:
            raise SetupError('Source/full installation needs Node.js >=18 and npm >=9 on PATH.')
    return node,npm

def npm_problems(node):
    """Check locked versions, including the actual esbuild binary (no registry operations)."""
    lock=json.loads((ROOT/'package-lock.json').read_text(encoding='utf-8'))
    manifest=json.loads((ROOT/'package.json').read_text(encoding='utf-8'))
    if any(manifest.get(k,{})!=lock['packages'][''].get(k,{}) for k in ('dependencies','devDependencies')):
        raise SetupError('package.json and package-lock.json disagree; restore a matched pair before installing.')
    p=command([node,'-p',"process.platform+' '+process.arch"],capture=True)
    if p.returncode: raise SetupError('Unable to identify Node platform.')
    plat,cpu=p.stdout.split()
    bad=[]
    for name,spec in lock['packages'].items():
        if not name or ('os' in spec and plat not in spec['os']) or ('cpu' in spec and cpu not in spec['cpu']): continue
        try:
            meta=json.loads((ROOT/name/'package.json').read_text(encoding='utf-8'))
            if meta.get('version')!=spec['version']: bad.append(name)
        except (ValueError,OSError): bad.append(name)
    if not bad:
        probe="""for(const n of ['react','react-dom','react-dom/client','typescript'])require(n);require('esbuild').transformSync('let n=1');"""
        if command([node,'-e',probe],capture=True).returncode: bad.append('Node import or esbuild binary broken')
    return bad

@contextmanager
def install_lock():
    folder=ROOT/STATE
    folder.mkdir(exist_ok=True)
    with (folder/'install.lock').open('a+b') as f:
        try:
            if os.name=='nt':
                import msvcrt
                if not f.tell(): f.write(b'0'); f.flush()
                f.seek(0); msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
            else:
                import fcntl
                fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except OSError as e:
            raise SetupError('Another installation is running. Wait for it to finish and retry.') from e
        yield

def prepare(full, check=False, with_test=False, group="all"):
    needs_ui = group in ("all", "frontend")
    needs_py = group != "frontend"
    reqs=[ROOT/"requirements"/({"all":"optional","frontend":"optional","akshare":"akshare","test":"test"}[group]+".txt")]
    if with_test: reqs.append(ROOT/'requirements/test.txt')
    wanted={}
    for path in reqs: pins(path,wanted)
    py=local_python()
    if needs_py and not py.is_file() and sys.version_info<MIN_PY:
        raise SetupError('Install Python >=3.11.5 (3.12 recommended) with venv, then retry.')
    ui=dist_problems() if needs_ui else []
    node=npm=None; badnpm=[]
    if (full and needs_ui) or ui:
        if not (ROOT/'frontend/src').is_dir() or not (ROOT/'package-lock.json').is_file():
            raise SetupError('Frontend source/lock missing; re-extract the complete release (including dist) or use the full source tree.')
        node,npm=node_tools(); badnpm=npm_problems(node)
    badpy=python_problems(py,wanted) if needs_py else []
    if not (badpy or badnpm or ui): return py
    if check:
        raise SetupError('Check only (nothing installed): '+'; '.join(badpy+badnpm+ui))
    with install_lock():
        if badpy: ensure_python(py,wanted,reqs)
        if badnpm:
            info('npm ci: ' + ', '.join(badnpm))
            required([npm,'ci','--include=dev','--include=optional','--no-audit','--no-fund'], 'install locked npm dependencies')
            missing=npm_problems(node)
            if missing: raise SetupError('npm post-install verification failed: '+', '.join(missing))
        if ui:
            info('Building frontend: '+', '.join(ui))
            required([npm,'run','build'], 'build frontend')
            remaining=dist_problems()
            if remaining: raise SetupError('Frontend build verification failed: '+', '.join(remaining))
    return py

def main(argv=None):
    argv=list(sys.argv[1:] if argv is None else argv)
    installing=argv[:1]==['install']
    if installing:
        p=argparse.ArgumentParser(description='Install or check all project dependencies (isolated Python + locked npm).')
        p.add_argument('group',nargs='?',choices=('all','frontend','akshare','test'),default='all')
        p.add_argument('--check',action='store_true',help='report missing dependencies; install nothing')
        p.add_argument('--with-test',action='store_true',help='also install Python test tools (browser binary installed separately)')
        args=p.parse_args(argv[1:])
    elif argv[:1]!=['start']:
        raise SystemExit('Use install [--check] [--with-test] or start [serve options].')
    try:
        py=prepare(installing,check=installing and args.check,with_test=installing and args.with_test,group=args.group if installing else "all")
        if installing:
            if args.group=='test' and not args.check and not os.environ.get('INVESTPILOT_CHROMIUM'):
                required([py,'-I','-m','playwright','install','chromium'],'install explicit test browser')
            info('Requested dependencies are ready.'); return 0
        # The low-level server is entered only after a verified environment. Replace
        # this process so stop/ctrl-C reaches the server, not a lingering wrapper.
        cmd=[str(py),'-m','investpilot.server.http','serve',*argv[1:]]
        if os.name=='nt':
            return subprocess.call(cmd,cwd=ROOT,env=environment())
        os.chdir(ROOT)
        os.execve(py,cmd,environment())
    except (SetupError,OSError,ValueError,KeyError) as ex:
        # OS errors can embed sensitive user paths; diagnostics are allowlisted.
        message=str(ex) if isinstance(ex,SetupError) else f'{type(ex).__name__}: check project files and permissions.'
        info(message)
        if not (installing and args.check):
            try:
                directory=ROOT/STATE; directory.mkdir(exist_ok=True)
                (directory/'last-error.log').write_text(message+'\n',encoding='utf-8')
                info('Setup diagnostic: .bootstrap/last-error.log')
            except OSError: pass
        return 1

if __name__=='__main__':
    raise SystemExit(main())
