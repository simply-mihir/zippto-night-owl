"""Reproduce the 200 independently phrased SQL checks on a local rebuilt warehouse."""
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]
FOLDER = ROOT / "docs/validation"


def evaluate(con, module=ROOT / "app/semantic.js", bank="audit"):
    cases = json.loads((FOLDER/f"{bank}-questions.json").read_text())
    assert len(cases) == 200
    script = """
    const api=require(process.argv[1]), data=require('./app/data/instant.json');
    const questions=JSON.parse(require('fs').readFileSync(0,'utf8'));
    process.stdout.write(JSON.stringify(questions.map(q=>api.run(data,q))));
    """
    answers = json.loads(subprocess.check_output(
        ["node", "-e", script, str(module)], cwd=ROOT, input=json.dumps(list(cases)), text=True))
    for (prompt,sql),reply in zip(cases.items(),answers,strict=True):
        expected = con.execute(sql).fetchall()
        paired = len(expected[0]) == 2
        target = {row[0].replace('_',' ') if paired else '': float(row[-1]) for row in expected}
        rows = reply.get('rows',[])
        got = {row.get('label',''):row['value'] for row in rows}
        valid = (len(rows)==len(target) and target.keys()==got.keys()
                 and all(abs(got[k]-v)<0.00501 for k,v in target.items()))
        yield dict(question=prompt, expected=target, response=reply['text'],
                   verdict='declined' if not reply['ok'] else 'correct' if valid else 'wrong')


if __name__ == '__main__':
    import duckdb
    import sys
    with duckdb.connect(str(ROOT/'data/zippto.duckdb'),read_only=True) as con:
        print(json.dumps(list(evaluate(con,*sys.argv[1:])),ensure_ascii=False,indent=1))
