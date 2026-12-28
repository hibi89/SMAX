"""Match developer test results to A01–44. Never certifies external acceptance."""
import argparse
import ast
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
DOC = ROOT / 'docs/autonomy'


def require(ok, label):
    if not ok:
        raise ValueError(label)


def results(log):
    matches = re.findall(r'^test_\w+ \((test_\w+)\.[\w.]+\.(test_\w+)\) \.\.\. ok$', log, re.M)
    names = {module+'.'+method for module, method in matches}
    counts = re.findall(r'^Ran (\d+) tests in ', log, re.M)
    require(counts == [str(len(names))] and len(matches) == len(names)
            and log.rstrip().endswith('\nOK'), 'missing, duplicate, skipped or failed tests')
    return names


def check(passed=None):
    cases = json.loads(Path(__file__).with_name('acceptance_cases.json').read_text(encoding='utf8'))
    ids = re.findall(r'^\| (A\d\d) \|', (DOC/'ACCEPTANCE.md').read_text(encoding='utf8'), re.M)
    require([r['id'] for r in cases] == ids == [f'A{i:02}' for i in range(1,45)], 'case list')
    expected = {}
    build = (DOC/'BUILD.md').read_text(encoding='utf8')
    for sq, req, start, end in re.findall(r'^\| (SQ-\d+) / (R\d+) .*?\| A(\d+)~(\d+) \|', build, re.M):
        for i in range(int(start), int(end)+1):
            expected[f'A{i:02}'] = (sq, req)
    methods = {p.stem+'.'+node.name for p in (ROOT/'autonomy').glob('test_*.py')
               for node in ast.walk(ast.parse(p.read_text(encoding='utf8')))
               if isinstance(node, ast.FunctionDef) and node.name.startswith('test_')}
    linked = set()
    for r in cases:
        key = r['id']
        require(expected.get(key) == (r['sq'], r['requirement']), key+' assignment')
        require(r['systems'] and r['evidence'] and (r['tests'] or r['checks']), key+' coverage')
        for sha in r['evidence']:
            require(re.fullmatch('[0-9a-f]{40}', sha) and
                    (DOC/'systems/evidence'/sha/'summary.md').is_file(), key+' evidence')
        linked.update(r['tests'])
        require(set(r['tests']) <= methods, key+' unknown method')
        if passed is not None:
            require(set(r['tests']) <= passed, key+' missing result')
    require({s for r in cases for s in r['systems']} == {f'SYS-{i:02}' for i in range(1,8)}, 'systems')
    return dict(cases=len(cases), methods=len(linked), matched=None if passed is None else len(linked),
                ui='NOT_CHECKED_BY_THIS_TOOL', independent='NOT_RUN', second_pc='NOT_RUN')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--log', type=Path, help='verbose unittest log for autonomy')
    args = parser.parse_args()
    print(json.dumps(check(results(args.log.read_text(encoding='utf8')) if args.log else None)))
