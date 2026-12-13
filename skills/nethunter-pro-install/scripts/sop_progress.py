"""Print an execution checklist or read a local checkpoint. No device I/O."""
import argparse
import json
from pathlib import Path
import sys

INSTALL = ('scope', 'identity', 'tools', 'baseline', 'materials', 'trial', 'apply',
           'first-boot', 'features', 'persistence', 'handoff')
GOALS = {
    'assess': ('scope', 'identity', 'tools', 'materials', 'handoff'),
    'install': INSTALL,
    'repair': INSTALL,
    'restore': INSTALL,
}
STATUSES = {'pending', 'running', 'blocked', 'verified', 'not-applicable'}
TERMINAL = {'verified', 'not-applicable'}


def template(goal):
    return {'schema': 1, 'goal': goal, 'active_job': None,
            'stages': {stage: {'status': 'pending', 'note': ''} for stage in GOALS[goal]}}


def nonempty(value):
    return isinstance(value, str) and bool(value.strip())


def review(case_dir):
    case_dir = case_dir.resolve(strict=True)
    if not case_dir.is_dir():
        raise ValueError('Expected an existing case directory.')
    path = case_dir / 'progress.json'
    scope = {'device_connected_or_modified': False, 'write_authorized_by_report': False}
    if not path.is_file():
        return {**scope, 'progress': 'missing', 'next_stage': 'scope',
                'action': 'Read the latest case and logs before preparing a checkpoint.'}
    progress = json.loads(path.read_text(encoding='utf-8-sig'))
    if not isinstance(progress, dict) or progress.get('schema') != 1:
        raise ValueError('Unsupported progress schema or goal.')
    goal = progress.get('goal')
    if not isinstance(goal, str) or goal not in GOALS:
        raise ValueError('Unsupported progress schema or goal.')
    stages = progress.get('stages')
    if not isinstance(stages, dict) or set(stages) != set(GOALS[goal]):
        raise ValueError('Stages do not match the selected goal. Compare with the template.')
    for stage, entry in stages.items():
        if not isinstance(entry, dict) or not isinstance(entry.get('status'), str) or entry['status'] not in STATUSES:
            raise ValueError('Invalid status for '+stage)
        if entry['status'] != 'pending' and not nonempty(entry.get('note')):
            raise ValueError('Record evidence, a live job reference, or a reason for '+stage)
    job = progress.get('active_job')
    running = [stage for stage in GOALS[goal] if stages[stage]['status'] == 'running']
    if job is not None and (not isinstance(job, dict) or
                            not all(nonempty(job.get(k)) for k in ('stage', 'operation', 'log')) or
                            job['stage'] not in stages):
        raise ValueError('active_job needs stage, operation and log.')
    unfinished = [stage for stage in GOALS[goal] if stages[stage]['status'] not in TERMINAL]
    result = {**scope, 'goal': goal, 'active_job': job, 'running_stages': running,
              'next_stage': unfinished[0] if unfinished else None,
              'unfinished': {stage: stages[stage]['status'] for stage in unfinished}}
    if job is not None or running:
        result['action'] = 'Read the original process, device state and log before any repeated action.'
    elif unfinished:
        result['action'] = 'Resume the earliest unfinished step and advance independent work.'
    else:
        result['action'] = 'All steps are recorded. Compare the evidence and limitations with the user goal.'
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='action', required=True)
    sub.add_parser('template').add_argument('--goal', choices=GOALS, required=True)
    sub.add_parser('review').add_argument('case_dir', type=Path)
    args = parser.parse_args()
    try:
        result = template(args.goal) if args.action == 'template' else review(args.case_dir)
    except (OSError, ValueError) as exc:
        print(json.dumps({'error': str(exc)}, ensure_ascii=True))
        return 2
    print(json.dumps(result, ensure_ascii=True, indent=2))
    return 0


if __name__ == '__main__':
    sys.exit(main())
