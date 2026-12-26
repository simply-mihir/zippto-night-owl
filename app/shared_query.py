"""Run the published planner in Pyodide's worker or a local Node runtime.

Only the bundled module is executable. Data and questions are arguments, never
interpolated into JavaScript source or shell commands.
"""
import csv
import json
from functools import lru_cache
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent


@lru_cache(maxsize=1)
def worker():
    from js import Function
    source = (HERE / "semantic.js").read_text()
    create = Function.new("payload", source + """
      const data=JSON.parse(payload);
      return (question,previous)=>JSON.stringify(NightOwl.turn(data,question,previous));
    """)
    return create((HERE / "data/instant.json").read_text())


def scenarios():
    with (HERE.parent / "report/tables/forecast_network.csv").open() as source:
        return [r for r in csv.DictReader(source) if r["period"] == "All 28 nights"]


def batch(questions):
    if sys.platform == "emscripten":
        evaluate = worker()
        return [json.loads(evaluate(q,"")) for q in questions]
    import subprocess
    script = """
      const api=require('./semantic.js'),data=require('./data/instant.json');
      const [prompts,scenarios]=JSON.parse(require('fs').readFileSync(0,'utf8'));
      data.scenarios=scenarios;
      process.stdout.write(JSON.stringify(prompts.map(q=>api.run(data,q))));
    """
    output = subprocess.check_output(["node", "-e", script], input=json.dumps([questions,scenarios()]),
                                     text=True, cwd=HERE, timeout=12)
    return json.loads(output)


def query(question):
    if not question.strip() or len(question)>360:
        return None
    try:
        result = batch([question])[0]
    except Exception as exc:
        # Local Python-only installations may lack Node. Surface runtime
        # failures in the UI instead of silently claiming a shared result.
        return {"ok":False, "unavailable":type(exc).__name__}
    return None if result.get("metric") == "report" else result

def follow_up(previous, question):
    """Use the same conversational resolver as the opening view."""
    if sys.platform == "emscripten":
        return json.loads(worker()(question, previous))
    import subprocess
    script = """
      const api=require('./semantic.js'),data=require('./data/instant.json');
      const [q,p,scenarios]=JSON.parse(require('fs').readFileSync(0,'utf8'));
      data.scenarios=scenarios;
      process.stdout.write(JSON.stringify(api.turn(data,q,p)));
    """
    return json.loads(subprocess.check_output(
        ["node","-e",script], cwd=HERE, input=json.dumps([question,previous,scenarios()]),
        text=True, timeout=10))
