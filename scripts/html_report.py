"""Build the shorts-qa HTML report. Everything is inside one file and nothing loads from the internet."""
import base64
import os
from html import escape
from posixpath import join
from urllib.parse import quote

STYLE = """
:root{color-scheme:light dark;--bg:#f6f6f4;--card:#fff;--ink:#1c1d1f;--soft:#5f636b;--line:#dddeda;
--pass:#1a7f42;--warn:#9a5b00;--fail:#c02626;--skip:#5f636b;--shot:#cfd6e4;--shot2:#aebad0}
@media(prefers-color-scheme:dark){:root{--bg:#141517;--card:#1e2023;--ink:#ecedee;--soft:#a3a7ae;--line:#34373c;
--pass:#4cc27a;--warn:#f0a93a;--fail:#ff7070;--skip:#a3a7ae;--shot:#3d4659;--shot2:#566380}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.5 system-ui,sans-serif}
main{max-width:1080px;margin:0 auto;padding:32px 20px 64px}
h1{font-size:24px;margin:0;overflow-wrap:anywhere}h2{font-size:18px;margin:36px 0 12px}
.top{display:flex;flex-wrap:wrap;gap:8px 16px;align-items:center}
.badge{font-weight:700;border:2px solid;border-radius:6px;padding:1px 10px;white-space:nowrap}
.small{font-size:13px;padding:0 7px;border-width:1px}
.PASS{color:var(--pass)}.WARN{color:var(--warn)}.FAIL{color:var(--fail)}.SKIP,.NOTE,.ERROR{color:var(--skip)}
.soft{color:var(--soft)}p{margin:8px 0}
.scroll{overflow-x:auto}table{border-collapse:collapse;width:100%;background:var(--card)}
th,td{text-align:left;vertical-align:top;padding:9px 12px;border-bottom:1px solid var(--line)}
th{font-size:13px;color:var(--soft)}td{overflow-wrap:anywhere}td.nowrap{white-space:nowrap}td ul{margin:0;padding-left:18px}a{color:inherit}
ol.fixes{background:var(--card);border:1px solid var(--line);border-radius:8px;padding:14px 16px 14px 40px;margin:0}
.fixes li{margin:6px 0}
.stills{display:grid;grid-template-columns:repeat(5,minmax(120px,1fr));gap:12px;overflow-x:auto}
.stills.wide{grid-template-columns:repeat(auto-fit,minmax(min(300px,100%),1fr))}
figure{margin:0}figcaption{font-size:13px;color:var(--soft);margin-top:4px}
.still{position:relative}.still img{display:block;width:100%}
.zone{position:absolute;border:2px solid;display:none}
#zones:checked~.stills .zone{display:block}
.key{display:inline-block;width:12px;height:12px;border:2px solid;margin:0 5px 0 14px;vertical-align:-1px}
.track{display:grid;grid-template-columns:110px 1fr;gap:10px;align-items:center;margin:8px 0;font-size:14px}
.bar{position:relative;height:26px;background:var(--card);border:1px solid var(--line)}
.bar span{position:absolute;top:0;bottom:0;min-width:2px}
.shot{background:var(--shot)}.shot:nth-child(even){background:var(--shot2)}
.silent{background:var(--fail)}.frozen{background:var(--warn)}.dark{background:var(--ink)}
.unscanned{background:repeating-linear-gradient(45deg,var(--line) 0 5px,transparent 5px 10px)}
.ends{display:flex;justify-content:space-between;font-size:13px;color:var(--soft)}
@media(max-width:600px){.track{grid-template-columns:1fr;gap:3px}}
"""
MAX_NOTES = 10  # silent or still stretches to list under the timeline
ZONE_LABELS = {"buttons": "like and share buttons", "caption": "title and caption", "top": "tabs and search",
               "controls": "player buttons and the play bar"}


def page(title, body):
    # The security line below makes browsers refuse to load anything from outside this file.
    return ("<!doctype html>\n<html lang=\"en\"><head><meta charset=\"utf-8\">"
            "<meta http-equiv=\"Content-Security-Policy\" content=\"default-src 'none'; img-src data:; "
            "style-src 'unsafe-inline'\">"
            "<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">"
            f"<title>{escape(title)}</title><style>{STYLE}</style></head>"
            f"<body><main>\n{body}\n</main></body></html>\n")


def badge(status, small=False):
    return f'<span class="badge {"small " if small else ""}{status}">{status}</span>'


def settings_line(report):
    changed = report["changed_settings"]
    if not changed:
        return ""
    text = ", ".join(f"{name.replace('_', '-')} = {'on' if value is True else value}"
                     for name, value in changed.items())
    return f"<p><strong>Changed settings:</strong> {escape(text)}</p>"


def block(kind, start, end, total, label):
    left, width = 100 * start / total, 100 * (end - start) / total
    return (f'<span class="{kind}" style="left:{left:.2f}%;width:{width:.2f}%" '
            f'title="{escape(label)}"></span>')


def timeline(report):
    data = {item["id"]: item["data"] for item in report["checks"]}
    status = {item["id"]: item["status"] for item in report["checks"]}
    scanned = data["duration"]["scanned_seconds"]
    start = data["duration"].get("picture_start", 0)
    scan_end = start + scanned
    total = max(data["duration"]["seconds"], scan_end)
    rest = why = ""
    if round(total - scan_end, 2) > 0.1:  # sound often runs a tiny bit longer than the picture
        rest = block("unscanned", scan_end, total, total, "not checked")
        why = (" The striped part was past the length limit, so it was not scanned." if data["duration"]["over_limit"]
               else " The striped part has no picture, so it was not checked.")
    edges = [0, *data["cut_pacing"]["cuts"], scanned]
    shots = "".join(block("shot", a + start, b + start, total, f"shot, {a + start:.2f}s to {b + start:.2f}s")
                    for a, b in zip(edges, edges[1:]))

    def row(name, kind, pairs, check_id):
        if status[check_id] == "SKIP":
            return f'<div class="track"><div>{name}</div><div class="soft">not measured</div></div>'
        offset = 0 if kind == "silent" else start
        marks = "".join(block(kind, a + offset, b + offset, total, f"{a + offset:.2f}s to {b + offset:.2f}s")
                        for a, b in pairs)
        return f'<div class="track"><div>{name}</div><div class="bar">{marks}{rest}</div></div>'

    notes = []
    for label, pairs in (("Silent", data["dead_air"].get("gaps", [])), ("Frozen", data["frozen_picture"]["stretches"]),
                         ("Black", data["black_scenes"]["stretches"]), ("Glitch", data["glitches"]["stretches"])):
        offset = 0 if label == "Silent" else start
        notes += [f"<li>{label}: {a + offset:.2f}s to {b + offset:.2f}s</li>" for a, b in pairs[:MAX_NOTES]]
        if len(pairs) > MAX_NOTES:
            notes.append(f"<li>{label}: {len(pairs) - MAX_NOTES} more, marked on the timeline</li>")
    return ("<h2>Timeline</h2>"
            f'<div class="track"><div>Shots</div><div class="bar">{shots}{rest}</div></div>'
            + row("Silent", "silent", data["dead_air"].get("gaps", []), "dead_air")
            + row("Frozen", "frozen", data["frozen_picture"]["stretches"], "frozen_picture")
            + "".join(row(name, "dark", data[check]["stretches"], check)
                      for name, check in (("Black", "black_scenes"), ("Glitch", "glitches")) if data[check]["stretches"])
            + f'<div class="track"><div></div><div class="ends"><span>0s</span><span>{total:.2f}s</span></div></div>'
            + (f"<ul>{''.join(notes)}</ul>" if notes else "")
            + '<p class="soft">Each colour change in the top row is an estimated cut.'
            + why + "</p>")


def stills_section(stills, platform, colors, shots=()):
    if not stills:
        return "<h2>Frames</h2><p>No frames could be saved.</p>"
    boxes = "".join(
        f'<div class="zone" style="left:{x:.2%};top:{y:.2%};width:{w:.2%};height:{h:.2%};border-color:{colors[name]};'
        f'background:color-mix(in srgb,{colors[name]} 30%,transparent)"></div>'
        for name, (x, y, w, h) in platform["zones"].items())
    keys = "".join(f'<span class="key" style="border-color:{colors[name]}"></span>{ZONE_LABELS[name]}'
                   for name in platform["zones"])
    wide = " wide" if platform["size"][0] > platform["size"][1] else ""

    def gallery(pictures):
        figures = "".join(
            f'<figure><div class="still"><img alt="Frame at {escape(name)}" '
            f'src="data:image/jpeg;base64,{base64.b64encode(image).decode()}">{boxes}</div>'
            f"<figcaption>{escape(name)}</figcaption></figure>" for name, image in pictures)
        return f'<div class="stills{wide}">{figures}</div>'

    return ('<h2>Frames and safe zones</h2><input type="checkbox" id="zones" checked>'
            f' <label for="zones">Show areas that {escape(platform["name"])} may cover</label>{keys}'
            '<p class="soft">Look for text or faces inside the boxes. Their positions are estimates.</p>'
            + gallery(stills)
            + ("<h2>Pictures from the shots</h2>" + gallery([(f"{at:.1f}s", image) for at, image in shots]) if shots else ""))


def video_page(report, stills, platform, colors, shots=()):
    checks = {item["id"]: item for item in report["checks"]}
    size, sound = checks["resolution"]["data"], checks["loudness"]["data"]
    facts = [f"{size['width']}x{size['height']}", f"{checks['duration']['data']['seconds']:.2f}s",
             f"sound {sound['lufs']:.1f} LUFS" if sound.get("lufs") is not None else "no sound measured",
             f"safe zones for {platform['name']}"]
    todo = sorted((i for i in report["checks"] if i["fix"]), key=lambda i: i["status"] != "FAIL")
    fixes = "".join(f"<li>{badge(i['status'], True)} <strong>{escape(i['name'])}:</strong> "
                    f"{escape(i['detail'])}. {escape(i['fix'])}</li>" for i in todo)
    rows = "".join(f"<tr><td class=\"nowrap\">{badge(i['status'], True)}</td><td>{escape(i['name'])}</td>"
                   f"<td>{escape(i['detail'])}</td></tr>" for i in report["checks"])
    return page(f"shorts-qa: {report['file']}", "\n".join([
        f"<div class=\"top\">{badge(report['result'])}<h1>{escape(report['file'])}</h1></div>",
        f"<p class=\"soft\">{escape(' · '.join(facts))}</p>", settings_line(report),
        "<h2>What to fix</h2>", f'<ol class="fixes">{fixes}</ol>' if fixes else
        "<p>No technical problems found.</p>",
        "<h2>Not checked, so please look and listen yourself</h2>",
        f"<ul>{''.join(f'<li>{escape(item)}</li>' for item in report['not_checked'])}</ul>",
        timeline(report), stills_section(stills, platform, colors, shots),
        "<h2>All checks</h2>",
        f'<div class="scroll"><table><tr><th>Status</th><th>Check</th><th>Result</th></tr>{rows}</table></div>',
        '<p class="soft">Made by shorts-qa on this computer. Most limits are project defaults, not platform rules.</p>']))


def batch_page(report, link_name, link_folder="."):
    """Build the folder scorecard, with links relative to the summary's folder."""
    counts = " ".join(f"{badge(status)} {report['counts'][status]}" for status in ("PASS", "WARN", "FAIL", "ERROR"))
    rows = []
    for row in report["videos"]:
        name = escape(row["file"])
        if link_name and link_folder is not None and row["result"] != "ERROR":
            folder = "" if link_folder == "." else link_folder
            href = quote(os.fsencode(join(folder, row["file"], link_name)))
            name = f'<a href="{href}">{name}</a>'
        issues = "".join(f"<li>{badge(i['status'], True)} <strong>{escape(i['name'])}:</strong> "
                         f"{escape(i['detail'])}. {escape(i['fix'])}</li>" for i in row["issues"])
        text = escape(row["error"]) if row["error"] else f"<ul>{issues}</ul>" if issues else "No issues found."
        rows.append(f"<tr><td>{row['rank']}</td><td class=\"nowrap\">{badge(row['result'], True)}</td>"
                    f"<td>{name}</td><td>{text}</td></tr>")
    top = "".join(f"<li><strong>{escape(t['name'])}:</strong> {t['FAIL']} FAIL, {t['WARN']} WARN</li>"
                  for t in report["top_issues"])
    return page("shorts-qa: folder report", "\n".join([
        f"<h1>Folder report: {len(report['videos'])} checked</h1><p>{counts}</p>", settings_line(report),
        "<h2>Most common issues</h2>", f"<ul>{top}</ul>" if top else "<p>No issues found.</p>",
        "<h2>Videos, most work first</h2>",
        '<div class="scroll"><table><tr><th>#</th><th>Result</th><th>Video</th><th>What was found</th></tr>'
        + "".join(rows) + "</table></div>"]))
