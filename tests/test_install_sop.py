"""Exercise route checklists and interrupted install recovery without touching hardware."""
from pathlib import Path
import json
import os
import stat
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

SKILL = Path(os.environ.get('PORT_SKILL_TEST_PATH', str(Path(__file__).resolve().parents[1] / 'skills/nethunter-pro-install')))


class SOP(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory(prefix='手机 续作 ')
        self.addCleanup(temporary.cleanup)
        self.case = Path(temporary.name)

    def run_cli(self, script, *args, exit_code=0, env=None):
        proc = subprocess.run([sys.executable, '-B', '-X', 'utf8', str(SKILL/'scripts'/script),
                               *map(str, args)], capture_output=True, encoding='utf8', timeout=15, env=env)
        self.assertEqual(proc.returncode, exit_code, proc.stderr + proc.stdout)
        return json.loads(proc.stdout)

    def template(self, goal):
        return self.run_cli('sop_progress.py', 'template', '--goal', goal)

    def record(self, state):
        path = self.case/'progress.json'
        path.write_text(json.dumps(state, ensure_ascii=False), encoding='utf-8-sig')
        initial = path.read_bytes()
        result = self.run_cli('sop_progress.py', 'review', self.case)
        self.assertEqual(path.read_bytes(), initial)
        self.assertFalse(result['write_authorized_by_report'])
        return result

    def test_assessment_excludes_apply_and_startup(self):
        stages = self.template('assess')['stages']
        self.assertIn('materials', stages)
        self.assertFalse({'trial', 'apply', 'first-boot', 'persistence'} & stages.keys())

    def test_resumes_older_case_without_inventing_evidence(self):
        result = self.run_cli('sop_progress.py', 'review', self.case)
        self.assertEqual(result['next_stage'], 'scope')
        self.assertFalse(any(self.case.iterdir()))

    def test_interrupted_write_remains_pending_verification(self):
        state = self.template('install')
        for stage in list(state['stages'])[:6]:
            state['stages'][stage] = {'status': 'verified', 'note': 'logs/confirmed.txt'}
        state['stages']['apply'] = {'status': 'running', 'note': '连接中断，回执待核对'}
        job = {'stage': 'apply', 'operation': 'Check last verified write extent', 'log': 'logs/write.txt'}
        state['active_job'] = job
        result = self.record(state)
        self.assertEqual(result['active_job'], job)
        self.assertEqual(result['next_stage'], 'apply')
        self.assertIn('apply', result['running_stages'])

    def test_repair_still_shows_blocked_features_after_restart(self):
        state = self.template('repair')
        for stage in state['stages']:
            state['stages'][stage] = {'status': 'verified', 'note': 'logs/confirmed.txt'}
        state['stages']['trial'] = {'status': 'not-applicable', 'note': '本轮仅更改运行服务'}
        state['stages']['features'] = {'status': 'blocked', 'note': '目标缺少匹配的原生驱动'}
        result = self.record(state)
        self.assertEqual(result['unfinished'], {'features': 'blocked'})

    def test_verified_without_evidence_is_rejected(self):
        state = self.template('install')
        state['stages']['scope']['status'] = 'verified'
        (self.case/'progress.json').write_text(json.dumps(state), encoding='utf-8')
        result = self.run_cli('sop_progress.py', 'review', self.case, exit_code=2)
        self.assertIn('error', result)

    def test_project_scoped_tool_is_found_without_executing_it(self):
        tool_dir = self.case/'local tools'
        tool_dir.mkdir()
        dummy = tool_dir/('fastboot.exe' if os.name == 'nt' else 'fastboot')
        dummy.write_bytes(b'not an executable')
        dummy.chmod(dummy.stat().st_mode | stat.S_IXUSR)
        result = self.run_cli('host_check.py', '--workspace', self.case, '--profile', 'fastboot',
                              '--tool-dir', tool_dir, '--volume', f'build={tool_dir}',
                              env=dict(os.environ, PATH=''))
        self.assertEqual(result['tool_candidates']['fastboot'], str(dummy))
        self.assertEqual(result['profiles']['fastboot']['missing_candidates'], [])
        self.assertGreater(result['additional_volumes']['build']['total'], 0)
        self.assertEqual(list(tool_dir.iterdir()), [dummy])
        self.assertEqual(dummy.read_bytes(), b'not an executable')

    def test_missing_build_tools_are_reported_without_installing(self):
        result = self.run_cli('host_check.py', '--workspace', self.case, '--profile', 'port',
                              env=dict(os.environ, PATH=''))
        self.assertIn(['aarch64-linux-gnu-gcc', 'clang'], result['profiles']['port']['missing_candidates'])
        self.assertFalse(result['device_connected_or_modified'])
        self.assertFalse(any(self.case.iterdir()))


if __name__ == '__main__':
    unittest.main(verbosity=2)
