"""Generate a standalone, offline HTML trace inspector from results.json."""
import html
import json
from pathlib import Path


def table(run):
    return "".join(
        f'<li><strong>{run[k]}</strong>{label}</li>'
        for k, label in (("calls", "Calls"), ("failed", "Failed calls"),
                         ("p95_ms", "p95 round trip (ms)"), ("calls_per_second", "Calls / second"))
    )


def build(report):
    template = Path(__file__).with_name("template.html").read_text(encoding="utf8")
    rows = []
    for index, (before, after) in enumerate(zip(report["baseline"]["rows"], report["guarded"]["rows"], strict=True)):
        if before["name"] != after["name"]:
            raise ValueError("Mismatched scenarios")
        label = "Failed" if after["errors"] else "Fixed" if before["errors"] else "Passed"
        cells = []
        for row in (before, after):
            steps = "".join("<li><code>" + html.escape(step["input"]) +
                            "</code><b>" + html.escape(step["action"]) +
                            "</b> / visits " + html.escape(str(step["visits"])) +
                            f' / {step["ms"]:.2f} ms</li>' for step in row["trace"])
            errors = html.escape(" · ".join(row["errors"]) or "All expectations met")
            cells.append(f"<section><ol>{steps}</ol><p>{errors}</p></section>")
        rows.append(f'<details data-result="{label}"><summary>#{index+1} {html.escape(before["name"])}'
                    f'<span>{label}</span></summary><div class="pair"><div><h3>Baseline</h3>{cells[0]}</div>'
                    f'<div><h3>Guarded</h3>{cells[1]}</div></div></details>')
    return (template.replace("@VERDICT@", report["verdict"])
            .replace("@OLD@", table(report["baseline"])).replace("@NEW@", table(report["guarded"]))
            .replace("@ROWS@", "".join(rows)))


if __name__ == "__main__":
    report = json.loads(Path("results.json").read_text(encoding="utf8"))
    Path("report.html").write_text(build(report), encoding="utf8")
