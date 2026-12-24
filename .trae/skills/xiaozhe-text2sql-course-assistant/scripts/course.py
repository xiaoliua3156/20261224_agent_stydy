#!/usr/bin/env python3
"""Text2SQL资料导航、版本对照与只读Docker检查；Python标准库。"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import sys
import urllib.request

MAP = json.loads((Path(__file__).resolve().parents[1] / 'references/course-map.json').read_text(encoding='utf-8'))


def classify(p):
    if (p / 'lessons/01/start/pom.xml').is_file() and (p / 'FREEZE.json').is_file() and (p / 'app/pom.xml').is_file():
        return 'full'
    if (p / 'lessons/01/end/pom.xml').is_file() and (p / 'lessons/16/end/compose.yaml').is_file():
        return 'demos'
    if p.name == 'lesson-03-demo' and (p / 'pom.xml').is_file() and (p / 'src/main/java/course/text2sql').is_dir():
        return 'standalone03'
    if (p / 'courses/basic/README.md').is_file() and list(p.glob('第01课-*.md')):
        return 'documents'
    if (p / 'code/agent-course-versions').is_dir() or (p / 'agent-course-versions').is_dir():
        return 'original-python-course'
    return None


def resolve(value):
    p = Path(value).expanduser().resolve()
    if not p.is_dir():
        raise ValueError('目录不存在：' + str(p))
    nested = p / 'text2sql-course'
    if classify(nested) == 'full':
        return nested, 'full'
    for candidate in [p] + list(p.parents):
        kind = classify(candidate)
        if kind:
            return candidate, kind
    raise ValueError('未识别为Text2SQL课程包。请选择完整课程包、演示配套包或图文包根目录。')


def inspect(value):
    try:
        root, kind = resolve(value)
    except ValueError:
        root = Path(value).expanduser().resolve()
        candidates = [{'root': str(x), 'kind': classify(x)} for x in sorted(root.iterdir()) if x.is_dir() and classify(x)] if root.is_dir() else []
        if candidates:
            return {'root': str(root), 'kind': 'workspace', 'can_run': False, 'candidates': candidates}
        raise
    requested = Path(value).expanduser().resolve()
    relative = requested.relative_to(root).parts if requested != root.parent else ()
    selected = {'selected_lesson': 3, 'selected_stage': 'end'} if kind == 'standalone03' else {}
    if len(relative) >= 2 and relative[0] == 'lessons' and relative[1].isdigit():
        selected = {'selected_lesson': int(relative[1])}
        if len(relative) >= 3 and relative[2] in ('start','end'):selected['selected_stage'] = relative[2]
    if kind == 'full' and relative and relative[0] == 'app':selected = {'selected_lesson': 16, 'selected_stage': 'end', 'selected_final': True}
    return dict(selected, **{'root': str(root), 'kind': kind, 'has_start': kind == 'full',
            'has_model_key_template': (root / '.env.example').is_file(),
            'can_run': kind in ('full', 'demos', 'standalone03'),
            'can_run_app': kind in ('full', 'demos', 'standalone03'),
            'note': '原Python项目请继续用xiaozhe-release-course-assistant。' if kind == 'original-python-course' else ''})


def docs_paths(root, docs_arg, lesson):
    docs = None
    if docs_arg:
        docs, kind = resolve(docs_arg)
        if kind != 'documents':
            raise ValueError('--docs-root需要Text2SQL图文包。')
    elif classify(root) == 'documents':
        docs = root
    record = MAP['lessons'][str(lesson)]
    result = {'story_file': None, 'new_basic_files': [], 'original_basic': record['original_basic'],
              'new_basic': record['new_basic'], 'original_basic_titles': [MAP['original_basics'][str(n)] for n in record['original_basic']], 'story_title': record['title']}
    if docs:
        demo_root = docs / 'courses/basic/demos'
        result['basic_demo_readmes'] = [str(x) for x in sorted(demo_root.rglob('README.md'))] if demo_root.is_dir() else []
        story = docs / record['story_file']
        result['story_file'] = str(story) if story.is_file() else None
        for number in record['new_basic']:
            file = docs / 'courses/basic' / MAP['basics'][str(number)]
            if file.is_file():
                result['new_basic_files'].append(str(file))
    return result


def choose(root_arg, number, stage, final=False):
    root, kind = resolve(root_arg)
    if kind not in ('full', 'demos', 'standalone03'):
        raise ValueError('当前是资料包或其他项目，没有可启动的Text2SQL代码。')
    if kind == 'standalone03':
        if number != 3 or stage != 'end' or final:
            raise ValueError('这是第03课独立完成版；其他课和start请使用对应课程包。')
        target, capability = root, 3
    elif final and kind == 'full':
        target, capability = root, 16
    else:
        if stage == 'start' and kind != 'full':
            raise ValueError('演示配套包只有end，没有start；逐版开发请使用完整课程包。')
        target = root / 'lessons' / f'{number:02}' / stage
        capability = number if stage == 'end' else number - 1
    if not (target / 'compose.yaml').is_file() or not (target / 'pom.xml').is_file() and target != root:
        raise ValueError('该课的Compose/代码不完整，请保留整个课程包层级。')
    if kind != 'standalone03' and not (root / 'data/init.sql.gz').is_file():
        raise ValueError('缺少data/init.sql.gz，不能只复制单个start/end目录。')
    return root, kind, target, capability


def lesson(args):
    root, kind = resolve(args.root)
    if args.final and args.stage != 'end':
        raise ValueError('--final只适用于完成版，不能与start混用。')
    number = 16 if args.final else args.lesson
    material = docs_paths(root, args.docs_root, number)
    readme = root / 'lessons' / f'{number:02}' / 'README.md'
    result = dict(material, root=str(root), kind=kind, lesson=number, stage=args.stage,
                  code_readme=str(readme) if readme.is_file() else None)
    if kind == 'documents':
        return dict(result, can_run=False, note='图文包没有问数主应用；其中的基础课与labs独立Demo按各自README运行。')
    root, kind, target, capability = choose(args.root, number, args.stage, args.final)
    if result['code_readme'] is None and (target / 'README.md').is_file():result['code_readme'] = str(target / 'README.md')
    result['runtime_readme'] = str(target / 'README.md') if (target / 'README.md').is_file() else result['code_readme']
    static = target / ('app/src/main/resources/static' if target == root and kind == 'full' else 'src/main/resources/static')
    if (static / 'demo.html').is_file():
        route = '/demo.html'
    elif (static / 'index.html').is_file():
        route = '/'
    else:
        route = '/health'
    java = target / ('app/src/main/java/course/text2sql' if target == root and kind == 'full' else 'src/main/java/course/text2sql')
    focus = MAP['lessons'][str(max(1, capability))]['focus']
    base = target / 'app' if target == root and kind == 'full' else target
    resources = MAP['lessons'][str(max(1, capability))].get('focus_paths', [])
    sources = [str(base / name) for name in resources if (base / name).is_file()]
    sources += [str(java / name) for name in focus if (java / name).is_file()]
    # URL is provisional until live Compose config establishes the published port.
    result.update(cwd=str(target), capability_version=f'V{capability:02}', can_run=True,
                  needs_model_key=capability >= 3, model_key_name='SILICONFLOW_API_KEY',
                  sources=sources, page_path=route, url='http://localhost:18323' + route,
                  health_url='http://localhost:18323/health',
                  startup={'cwd': str(target), 'argv': ['docker', 'compose', 'up', '-d', '--build', '--wait']},
                  status={'cwd': str(target), 'argv': ['docker', 'compose', 'ps']},
                  logs={'cwd': str(target), 'argv': ['docker', 'compose', 'logs', '--tail=80', 'app']},
                  stop={'cwd': str(target), 'argv': ['docker', 'compose', 'down']})
    result['doctor_request'] = {'command':'doctor','root':str(root),'lesson':number,'stage':args.stage,'final':args.final,'live':True}
    if kind == 'standalone03':
        result['code_readme'] = str(target / 'README.md') if (target / 'README.md').is_file() else None
    return result


def signatures(folder):
    return {str(f.relative_to(folder)): hashlib.sha256(f.read_bytes()).hexdigest()
            for f in folder.rglob('*') if f.is_file() and not any(x in f.parts for x in ('target', '.git', '__pycache__'))
            and f.name not in ('.env', '.DS_Store') and not f.name.startswith('._')}


def delta(args):
    root, kind = resolve(args.root)
    if kind != 'full':
        raise ValueError('当前包没有start，无法对照；请提供完整课程包，不把end冒充start。')
    current = root / 'lessons' / f'{args.lesson:02}'
    before, after = signatures(current / 'start'), signatures(current / 'end')
    if not before or not after:
        raise ValueError('start/end缺失或为空。')
    changed = sorted(k for k in set(before) | set(after) if before.get(k) != after.get(k))
    previous = root / 'lessons' / f'{args.lesson-1:02}/end'
    return {'lesson': args.lesson, 'start': str(current / 'start'), 'end': str(current / 'end'),
            'changed_files': changed, 'changed_java': [k for k in changed if k.endswith('.java')],
            'start_matches_previous_end': signatures(previous) == before if args.lesson > 1 else None,
            'patch': str(current / 'changes.patch') if (current / 'changes.patch').is_file() else None}


def topic(args):
    root, kind = resolve(args.root)
    if kind == 'original-python-course':
        raise ValueError('这是原Python项目，请使用原xiaozhe-release-course-assistant。')
    query = args.topic.casefold().strip()
    routes = [r for r in MAP['topics'] if any(word.casefold() in query for word in r['terms'])]
    numbers = sorted({n for r in routes for n in r['lessons']})
    return {'kind': kind, 'query': args.topic, 'lessons': [dict(number=n, **docs_paths(root, args.docs_root, n)) for n in numbers],
            'note': '' if numbers else '课程地图未匹配；搜索实际讲义标题与正文后再回答，不编造课号。'}


def configured(target):
    key = os.environ.get('SILICONFLOW_API_KEY', '').strip()
    if key:
        return key, 'environment'
    env = target / '.env'
    if env.is_file():
        for line in env.read_text(encoding='utf-8-sig').splitlines():
            match = re.match(r'^\s*(?:export\s+)?SILICONFLOW_API_KEY\s*=\s*(.*?)\s*$', line)
            if match:
                key = match[1].split(' #', 1)[0].strip().strip('\"\'')
                if key:
                    return key, '.env'
    return '', 'missing'


def docker_json(argv, target):
    proc = subprocess.run(argv, cwd=target, capture_output=True, text=True, timeout=45)
    if proc.returncode:
        raise ValueError('Docker只读检查失败：' + ' '.join(argv[:4]) + '；检查Docker是否运行或Compose配置是否有效。')
    return json.loads(proc.stdout) if proc.stdout.strip() else []


def doctor(args):
    card = lesson(args)
    if not card.get('can_run'):
        raise ValueError('图文包不能做运行检查。')
    target = Path(card['cwd']); key, source = configured(target)
    placeholder = key.lower() in ('', 'your-api-key', 'your_api_key', 'changeme', 'replace-me') or key.startswith(('sk-xxx', 'sk-your'))
    result = {'cwd': str(target), 'capability_version': card['capability_version'], 'needs_model_key': card['needs_model_key'],
              'model_key_configured': not placeholder, 'key_source': source, 'key_file_exists': (target / '.env').is_file(),
              'can_start': not card['needs_model_key'] or not placeholder, 'live_checked': False}
    if not args.live:
        return result
    if not shutil.which('docker'):
        return dict(result, can_start=False, docker_available=False, issue='缺少Docker；请按系统安装Docker Desktop或Engine。')
    config = docker_json(['docker', 'compose', 'config', '--format', 'json'], target)
    project = config['name']; services = config['services']; ports = []
    for name, service in services.items():
        for item in service.get('ports', []):
            if item.get('published'):
                ports.append({'service': name, 'port': int(item['published']), 'host_ip': item.get('host_ip', '')})
    raw = subprocess.run(['docker', 'ps', '--format', '{{json .}}'], capture_output=True, text=True, timeout=30)
    if raw.returncode:
        return dict(result, can_start=False, docker_available=False, issue='Docker未运行或当前账号无法连接，请先打开Docker。')
    names = [json.loads(line)['ID'] for line in raw.stdout.splitlines() if line.strip()]
    containers = docker_json(['docker', 'inspect'] + names, target) if names else []
    collisions = []; current = []
    for obj in containers:
        labels = obj.get('Config', {}).get('Labels') or {}; wd = labels.get('com.docker.compose.project.working_dir', '')
        mine = labels.get('com.docker.compose.project') == project and Path(wd or '/').resolve() == target
        info = {'name': obj['Name'].lstrip('/'), 'project': labels.get('com.docker.compose.project'), 'working_dir': wd,
                'service': labels.get('com.docker.compose.service')}
        if mine:
            current.append(info)
        exposed = {int(x['HostPort']) for bindings in obj.get('NetworkSettings', {}).get('Ports', {}).values() if bindings for x in bindings}
        if not mine and exposed & {x['port'] for x in ports}:
            collisions.append(dict(info, ports=sorted(exposed & {x['port'] for x in ports})))
    owned_ports = {int(x['HostPort']) for obj in containers for bindings in obj.get('NetworkSettings', {}).get('Ports', {}).values() if bindings for x in bindings}
    for published in ports:
        port_value = published['port']
        if port_value in owned_ports:
            continue
        with socket.socket() as sock:
            sock.settimeout(0.4)
            if sock.connect_ex(('127.0.0.1', port_value)) == 0:
                collisions.append({'name': None, 'project': None, 'working_dir': None, 'service': published['service'], 'ports': [port_value], 'kind': 'host-process'})
    port = next((x['port'] for x in ports if x['service'] == 'app'), None)
    healthy = False
    if port and any(x['service'] == 'app' for x in current):
        try:
            with urllib.request.urlopen(f'http://127.0.0.1:{port}/health', timeout=5) as response:
                healthy = json.load(response) == {'status': 'ok'}
        except (OSError, ValueError):
            pass
    result.update(live_checked=True, docker_available=True, project=project, services=sorted(services),
                  published_ports=ports, current_containers=current, collisions=collisions,
                  healthy=healthy, already_running=healthy and not collisions,
                  can_start=result['can_start'] and not collisions,
                  url=f'http://localhost:{port}' + card['page_path'] if port else None)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=['inspect', 'lesson', 'topic', 'delta', 'doctor'])
    parser.add_argument('--root', required=True); parser.add_argument('--docs-root')
    parser.add_argument('--lesson', type=int, choices=range(1, 17), default=None)
    parser.add_argument('--stage', choices=['start', 'end'], default=None)
    parser.add_argument('--final', action='store_true'); parser.add_argument('--topic', default='')
    parser.add_argument('--live', action='store_true'); args = parser.parse_args()
    try:
        selection = inspect(args.root)
        if args.lesson is None and args.stage is None and selection.get('selected_final'):args.final = True
        if args.lesson is None:args.lesson = selection.get('selected_lesson', 16)
        if args.stage is None:args.stage = 'end' if args.final else selection.get('selected_stage', 'end')
        result = selection if args.command == 'inspect' else globals()[args.command](args)
        print(json.dumps(result, ensure_ascii=False, indent=2)); return 0
    except (ValueError, OSError, subprocess.TimeoutExpired) as error:
        print(json.dumps({'error': str(error)}, ensure_ascii=False)); return 2


if __name__ == '__main__':
    sys.exit(main())
