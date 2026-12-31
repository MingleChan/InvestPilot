"""Installer contracts: no market calls, destructive repairs or false readiness."""
from contextlib import nullcontext
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from investpilot import bootstrap as b


class BootstrapTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix='投资 安装 ')
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        patcher = patch.object(b, 'ROOT', self.root)
        patcher.start()
        self.addCleanup(patcher.stop)
        (self.root/'requirements').mkdir()
        (self.root/'requirements/optional.txt').write_text('dummy==1.0\n')

    def make_dist(self):
        out = self.root/'dist'; out.mkdir()
        hashes={}
        for name in b.OUTPUTS:
            path=out/name; path.write_bytes(b'fixture asset'); hashes[name]=b.digest(path)
        (out/'build-manifest.json').write_text(json.dumps({'schema':1,'inputs':{},'outputs':hashes}))

    def test_ready_prebuilt_does_not_even_look_for_node(self):
        self.make_dist()
        with patch.object(b,'python_problems',return_value=[]), patch.object(b,'command',side_effect=AssertionError), patch.object(b,'node_tools',side_effect=AssertionError):
            self.assertEqual(b.prepare(False),b.local_python())
            self.assertFalse((self.root/b.STATE).exists())

    def test_corrupt_and_missing_workspaces_are_not_ready(self):
        self.make_dist()
        path=self.root/'dist/review.css'
        path.write_bytes(b'changed');self.assertIn('review.css',b.dist_problems()[0])
        path.unlink();self.assertIn('review.css',b.dist_problems()[0])

    def test_metadata_only_is_not_proof_of_importability(self):
        with tempfile.TemporaryDirectory() as folder:
            sub=Path(folder)
            # Probes run against an actual blank virtual interpreter, never the user environment.
            v=sub/'.venv';subprocess.run([sys.executable,'-m','venv','--without-pip',v],check=True)
            py=v/('Scripts/python.exe' if os.name=='nt' else 'bin/python')
            site=Path(subprocess.check_output([py,'-c',"import sysconfig;print(sysconfig.get_path('purelib'))"],text=True).strip())
            meta=site/'dummy-1.0.dist-info';meta.mkdir()
            (meta/'METADATA').write_text('Metadata-Version: 2.1\nName: dummy\nVersion: 1.0\n')
            self.assertIn('ModuleNotFoundError',b.python_problems(py,{'dummy':'1.0'})[0])
            self.assertIn('!=',b.python_problems(py,{'dummy':'2.0'})[0])
            (site/'dummy.py').write_text("import socket;socket.create_connection(('example.invalid',123))")
            self.assertIn('RuntimeError',b.python_problems(py,{'dummy':'1.0'})[0])

    def test_check_only_creates_nothing_when_not_ready(self):
        self.make_dist()
        with self.assertRaisesRegex(b.SetupError,'nothing installed'):
            b.prepare(False,check=True)
        self.assertFalse((self.root/'.venv').exists())
        self.assertFalse((self.root/b.STATE).exists())

    def test_existing_nonvenv_directory_untouched(self):
        folder=self.root/'.venv';folder.mkdir();keep=folder/'user.txt';keep.write_text('keep')
        with self.assertRaisesRegex(b.SetupError,'Rename'):
            b.python_problems(b.local_python(),{})
        self.assertEqual(keep.read_text(),'keep')

    def test_install_stops_on_pip_failure_before_build_or_serve(self):
        self.make_dist();ledger=self.root/'sentinel';ledger.write_bytes(b'not an account')
        with patch.object(b,'required',side_effect=b.SetupError('package index unavailable')), patch.object(b.os,'execve',side_effect=AssertionError):
            self.assertEqual(b.main(['start','--no-browser']),1)
        self.assertEqual(ledger.read_bytes(),b'not an account')
        self.assertIn('package index unavailable',(self.root/b.STATE/'last-error.log').read_text())

    def test_inconsistent_lock_fails_before_npm_ci(self):
        (self.root/'package-lock.json').write_text(json.dumps({'packages':{'':{'dependencies':{'foo':'1.0'}}}}))
        (self.root/'package.json').write_text(json.dumps({'dependencies':{'foo':'2.0'}}))
        with patch.object(b,'command',side_effect=AssertionError),self.assertRaisesRegex(b.SetupError,'disagree'):
            b.npm_problems('node')

    def test_pin_includes_and_conflicts(self):
        path=self.root/'requirements/test.txt';path.write_text('-r optional.txt\nplaywright==1.62.0\n')
        self.assertEqual(b.pins(path),{'dummy':'1.0','playwright':'1.62.0'})
        path.write_text('-r optional.txt\ndummy==2.0\n')
        with self.assertRaisesRegex(b.SetupError,'conflicting'):
            b.pins(path)

    def test_package_install_environment_cannot_redirect_to_global_target(self):
        with patch.dict(os.environ,{'PIP_TARGET':'arbitrary','PYTHONPATH':'elsewhere','PIP_USER':'true'}):
            self.assertFalse({'PIP_TARGET','PYTHONPATH','PIP_USER'} & b.environment().keys())

    def test_cross_platform_source_hash_and_missing_prerequisite(self):
        path=self.root/'source';path.write_bytes(b'line1\r\nline2\r\n');sha=b.digest(path,normalize=True)
        path.write_bytes(b'line1\nline2\n');self.assertEqual(sha,b.digest(path,normalize=True))
        with patch.object(b.shutil,'which',return_value=None),self.assertRaisesRegex(b.SetupError,'Node.js >=18'):
            b.node_tools()


    def test_package_manager_never_echoes_private_index_path_or_query(self):
        secret='SYNTHETIC-SECRET'
        url='https://example.invalid/'+secret+'/simple?token='+secret
        result=subprocess.CompletedProcess([],8,stdout='Looking in indexes: '+url,stderr='SSLError '+url)
        with patch.object(b,'command',return_value=result):
            with self.assertRaisesRegex(b.SetupError,'TLS certificate') as error:
                b.required(['dummy'],'install')
        self.assertNotIn(secret,str(error.exception))
        self.assertNotIn('example.invalid',str(error.exception))


    def test_offline_pip_repair_project_venv_missing_then_corrupt(self):
        folder=self.root/'.venv'
        subprocess.run([sys.executable,'-m','venv','--without-pip',folder],check=True)
        py=b.local_python()
        self.assertFalse(b.pip_usable(py))
        with patch.dict(os.environ,{'PIP_NO_INDEX':'1','PIP_INDEX_URL':'https://invalid.invalid/no-use'}):
            b.ensure_local_pip(py)
            self.assertTrue(b.pip_usable(py))
            # Existing dist-info falsely claims pip is healthy. No package deletion
            # or global installation is necessary to restore this environment.
            path=Path(subprocess.check_output([py,'-I','-c','import pip;print(pip.__file__)'],text=True).strip())
            self.assertTrue(path.resolve().is_relative_to(folder.resolve()))
            path.write_text("raise ImportError('controlled damaged project pip')")
            self.assertFalse(b.pip_usable(py))
            b.ensure_local_pip(py)
            self.assertTrue(b.pip_usable(py))

    def test_pip_repair_refuses_system_interpreter(self):
        with patch.object(b,'pip_usable',return_value=False):
            with self.assertRaisesRegex(b.SetupError,'outside the project'):
                b.ensure_local_pip(sys.executable)
