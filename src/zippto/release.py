"""Stamp the browser asset set so returning visitors receive new code and data together."""
import csv
import hashlib
import json
import html
import sys
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[2]


def version(read):
    manifest = read("browser-files.json")
    digest = hashlib.sha256(manifest)
    for filename in ["app/data/quick.json", "app/data/drill.json", *json.loads(manifest)]:
        digest.update(hashlib.sha256(read(filename)).digest())
    return digest.hexdigest()[:16]


def bundle(read):
    """Fetch small UTF-8 modules and report inputs in one request."""
    files = {path: read(path).decode() for path in json.loads(read("browser-files.json"))
             if not path.endswith(".bin") and path != "app/data/instant.json"}
    return json.dumps(files, ensure_ascii=False, indent=1) + "\n"


def instant_sql():
    """Serve every fixed answer and its exact SQL even while Python loads."""
    source = (ROOT/"report/answer_table.md").read_text()
    answers = [line.split(" | ")[-1].removesuffix(" |")
               for line in source.split("## Q1")[0].splitlines() if line[2:3].isdigit()]
    queries = re.findall(r"^## (Q[0-9]+[^\n]*)\n.*?```sql\n(.*?)\n```", source, re.M | re.S)
    assert len(answers) == len(queries) == 12
    return "".join(
        f"<details><summary>{html.escape(title)}</summary><p>{html.escape(answer)}</p>"
        f"<pre><code>{html.escape(sql)}</code></pre></details>"
        for (title, sql), answer in zip(queries, answers, strict=True))


def render_readout(page):
    start, end = "<!-- BEGIN READOUT -->", "<!-- END READOUT -->"
    if page.count(start) != 1 or page.count(end) != 1 or page.index(start) >= page.index(end):
        raise ValueError("Expected one ordered pair of readout markers")
    html = page.partition(start)[0] + start + '\n<div id="readout">' + summary_tables() + '</div>\n' + end + page.partition(end)[2]
    for marker in ('id="readout"', '<h3>Forecast for', '<h3>Staffing at unchanged fees', 'Download staffing plan'):
        if html.count(marker) != 1:
            raise ValueError(f"Missing or duplicated dashboard content: {marker}")
    return html


def summary_tables():
    """Make the actual experiment and forecast readouts available before Python starts."""
    tables = ROOT/"report/tables"
    def grid(headers, rows):
        title = "".join(f"<th>{html.escape(h)}</th>" for h in headers)
        body = "".join("<tr>"+"".join(f"<td>{html.escape(cell)}</td>" for cell in row)+"</tr>" for row in rows)
        return f"<table><thead><tr>{title}</tr></thead><tbody>{body}</tbody></table>"
    with (tables/"experiment_primary.csv").open() as file:
        rows = []
        for r in csv.DictReader(file):
            fmt = ".2%" if "conversion" in r["metric"] else ".4f" if "orders per user" in r["metric"] else ".2f"
            rows.append([r["metric"],*[format(float(r[k]),fmt) for k in ("treatment","control","diff","lo","hi")]])
    experiment = grid(["Night metric","Free","Control","Difference","95% low","95% high"],rows)
    with (tables/"forecast_network.csv").open() as file:
        rows = [[r["scenario"],*[format(float(r[k]),",.0f") for k in ("orders","lo80","hi80")]]
                for r in csv.DictReader(file) if r["period"]=="All 28 nights"]
    forecast = grid(["Fee scenario","Night orders","80% low","80% high"],rows)
    check = json.loads((tables/"scalars.json").read_text())["forecast_check"]
    with (tables/"forecast_rolling.csv").open() as file:
        validation = grid(["Training nights", "Actual", "Seasonal", "Blend", "Policy 80% interval"],
                          [[r["training"], r["actual"], r["seasonal"], f"{float(r['blend']):,.0f}",
                            f"{float(r['low']):,.0f}–{float(r['high']):,.0f}"] for r in csv.DictReader(file)])
    with (tables/"forecast_staffing.csv").open() as file:
        reader = csv.reader(file)
        staffing = grid(next(reader), list(reader))
    with (tables/"experiment_weekly.csv").open() as file:
        weekly = grid(["Launch week","Lift per assigned user","95% low","95% high"],
                      [[r["week"], *[f"{float(r[k]):.1%}" for k in ("lift","lift_lo","lift_hi")]]
                       for r in csv.DictReader(file)])
    with (tables/"day_orders_groups.csv").open() as file:
        daytime = grid(["Night cohort","Users","Day orders before","After","Change vs never","95% low","95% high"],
                       [[r["group"],r["users"],*[f"{float(r[k]):.3f}" for k in
                         ("day_orders_before","day_orders_after","did_vs_never","lo","hi")]]
                        for r in csv.DictReader(file)])
    return ("<h3>Free delivery experiment</h3><p>All assigned users across four cities, weeks 9–16. Differences are free minus control.</p>"
            +experiment+f'<details><summary>Weekly night order lift · exploratory intervals</summary>{weekly}</details>'
            +f'<details><summary>Did night buyers order more during the day?</summary><p>Eight weeks before and after launch per buyer. Self-selected groups. The intervals include zero.</p><div style="overflow:auto">{daytime}</div></details>'
            +"<h3>Forecast for 23 November to 20 December</h3>"+forecast
            +f"<p>At unchanged fees, plan staffing for {check['ensemble']:,.0f} orders. The policy interval covered {check['covered']} of {check['origins']} overlapping checks and missed the primary holdout.</p>"
            +'<details><summary>How reliable are the ranges?</summary><p>Only 56 nights are available. Each 28-night test starts seven days later, so targets overlap by 21 nights. Coverage is descriptive. The last seasonal baseline beat the blend. Use the stress range for contingency planning.</p>'+validation+'</details>'
            +f"<h3>Staffing at unchanged fees</h3><p>Network P10–P90 scenario range <strong>{check['staff_low']:,.0f}–{check['staff_high']:,.0f}</strong> orders. Reusing six weekly errors independently gives {check['staff_paths']:,} possible four-week paths. Persistent errors could widen this range. The largest four-week miss was {check['staff_max_miss']:,.0f} orders.</p>"
            +f"<p>Stress range {check['stress_low']:,.0f}–{check['stress_high']:,.0f} if the worst weekly miss persists. Neither range guarantees coverage. Columns show Monday start dates.</p>"
            +'<div style="overflow:auto">'+staffing+'</div><a href="report/tables/forecast_staffing.csv" download>Download staffing plan</a>')


def preview():
    """Show worked examples computed by the Streamlit engine."""
    sys.path.insert(0, str(ROOT/"app"))
    import ask
    import browser_db
    import metrics
    db = browser_db.Connection()
    old = metrics.BROWSER
    try:
        metrics.BROWSER = True
        rows = []
        for question in [*ask.EXAMPLES[:2], "How many day orders did night buyers place?",
                         "Forecast night orders for the next 4 weeks"]:
            reply = ask.answer(db, question)
            if not reply.understood:
                raise ValueError(question)
            answer = html.escape(reply.text.split("\n")[0].replace("**",""))
            rows.append(f"<details><summary>{html.escape(question)}</summary><p>{answer}</p></details>")
        return "".join(rows)
    finally:
        metrics.BROWSER = old
        sys.path.pop(0)


def instant_bundle():
    """Embed version-matched facts and logic so chat needs no runtime or secondary fetch."""
    folder = ROOT/"report"/"tables"
    def rows(name):
        with (folder/(name+".csv")).open() as f:
            return list(csv.DictReader(f))
    data = json.loads((ROOT/"app/data/instant.json").read_text())
    data["answers"] = [r.split(" | ")[-1].removesuffix(" |") for r in
                       (ROOT/"report/answer_table.md").read_text().split("## Q1")[0].splitlines() if r[2:3].isdigit()]
    assert len(data["answers"])==12
    primary = {r["metric"]:r for r in rows("experiment_primary")}
    lift = float(primary["Night orders per user"]["lift"])
    impact = float(primary["Night margin per user, before store cost (Rs)"]["diff"])
    data["experiment"] = f"Night orders per assigned user {lift:+.2%}. Night margin per assigned user ₹{impact:+.2f}. Restore the ₹25 fee."
    data["scenarios"] = [r for r in rows("forecast_network") if r["period"]=="All 28 nights"]
    data["forecast"] = "\n".join(f"{r['scenario']} · {float(r['orders']):,.0f} ({float(r['lo80']):,.0f}–{float(r['hi80']):,.0f})"
                                   for r in rows("forecast_network") if r["period"]=="All 28 nights")
    day = float(rows("day_orders_groups")[0]["day_orders_after"])
    never = json.loads((folder/"scalars.json").read_text())["day_orders_never_night_users"]["after"]
    data["day"] = f"No clear daytime gain. Night buyers averaged {day:.3f} day orders versus {never:.3f} for everyone else."
    payload = json.dumps(data,ensure_ascii=False,separators=(",",":")).replace("<",r"\u003c")
    return (ROOT/"app/semantic.js").read_text()+"\nconst instantData="+payload+";"


if __name__ == "__main__":
    (ROOT / "browser-text.json").write_text(bundle(lambda name: (ROOT / name).read_bytes()))
    token = version(lambda name: (ROOT / name).read_bytes())
    index = ROOT / ".github/fixtures/browser.html"
    page = re.sub(r"\?release=[a-f0-9]{16}", "?release="+token, index.read_text())
    page = re.sub(r"// START INSTANT.*?// END INSTANT", lambda _: "// START INSTANT\n"+instant_bundle()+"\n// END INSTANT", page,flags=re.S)
    page = re.sub(r"// LOCAL PLAN START.*?// LOCAL PLAN END", lambda _: "// LOCAL PLAN START\n"+(ROOT/"app/local-plan.js").read_text()+"// LOCAL PLAN END", page, flags=re.S)
    cube = (ROOT / "app/data/quick.json").read_text().strip().replace("<", r"\u003c")
    page = re.sub(r"const quickData=.*?; // embedded cube", lambda _: "const quickData="+cube+"; // embedded cube", page)
    with (ROOT / "report/tables/experiment_primary.csv").open() as file:
        effects = {row["metric"]: row for row in csv.DictReader(file)}
    lift = float(effects["Night orders per user"]["lift"])
    change = float(effects["Night margin per user, before store cost (Rs)"]["diff"])
    headline = (f"Free delivery changed night orders per user by {lift:+.2%} and night contribution "
                f"by ₹{change:+.2f} per user. Restore the ₹25 fee and test fewer stores.")
    page = render_readout(page)
    page = re.sub(r'<div id="examples">.*?</div>', '<div id="examples">'+preview()+'</div>', page)
    page = re.sub(r'<div id="answers">.*?</div>', lambda _: '<div id="answers">'+instant_sql()+'</div>', page, flags=re.S)
    index.write_text(re.sub(r'<p id="headline">.*?</p>', '<p id="headline">'+headline+'</p>', page))
    print(token)
