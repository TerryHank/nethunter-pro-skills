"""Exercise diagnostics with real disposable paths and absent session conditions."""
import json, os
from pathlib import Path
import subprocess, sys, tempfile, unittest

ROOT=Path(__file__).resolve().parent.parent
SCRIPTS=ROOT/'skills/nethunter-pro-install/scripts'

class Diagnostics(unittest.TestCase):
    def run_json(self,name,*args):
        result=subprocess.run([sys.executable,'-B',str(SCRIPTS/name),*map(str,args)],
            capture_output=True,text=True,encoding='utf-8',timeout=20,
            env=dict(os.environ,DBUS_SESSION_BUS_ADDRESS='',XDG_RUNTIME_DIR=''))
        return result.returncode,json.loads(result.stdout)

    def test_unicode_existing_workspace_is_read_only(self):
        with tempfile.TemporaryDirectory(prefix='手机 preparation ') as folder:
            path=Path(folder);marker=path/'keep.txt';marker.write_bytes(b'unchanged')
            code,result=self.run_json('host_check.py','--workspace',path)
            self.assertEqual(code,0)
            self.assertGreater(result['workspace_bytes']['total'],0)
            self.assertFalse(result['device_connected_or_modified'])
            self.assertEqual(list(path.iterdir()),[marker])
            self.assertEqual(marker.read_bytes(),b'unchanged')

    def test_missing_workspace_returns_structured_error(self):
        with tempfile.TemporaryDirectory() as folder:
            code,result=self.run_json('host_check.py','--workspace',Path(folder)/'missing')
            self.assertEqual(code,2);self.assertIn('error',result)

    def test_file_is_not_treated_as_workspace(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'file';path.write_bytes(b'a')
            code,result=self.run_json('host_check.py','--workspace',path)
            self.assertEqual(code,2);self.assertIn('error',result)

    def test_desktop_without_session_does_not_start_one(self):
        code,result=self.run_json('desktop_probe.py')
        self.assertEqual(code,0)
        self.assertFalse(result['device_connected_or_modified'])
        self.assertEqual(result['desktop']['status'],'not-tested')
        self.assertNotIn('serial',json.dumps(result))

if __name__=='__main__':unittest.main(verbosity=2)
