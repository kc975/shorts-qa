"""Check a whole folder of videos, or compare two versions of the same video."""
import sys
from pathlib import Path

VIDEO_TYPES = {".mp4", ".mov", ".m4v", ".mkv", ".webm", ".avi"}
STATUSES = ("FAIL", "ERROR", "WARN", "PASS")  # most work first
GROWN = 0.5  # a stretch problem that lasts this many seconds longer than before got worse
SEVERITY = {"PASS": 0, "NOTE": 0, "WARN": 1, "FAIL": 2}


def find_videos(folder):
    """List videos directly inside `folder`, ignoring hidden files."""
    return sorted((p for p in Path(folder).iterdir()
                   if p.is_file() and p.suffix.lower() in VIDEO_TYPES and not p.name.startswith(".")),
                  key=lambda p: p.name)


def batch(videos, check_one):
    """Check every video. `check_one` returns a report, or a dictionary with an "error"."""
    rows = []
    for count, video in enumerate(videos, 1):
        print(f"Checking {count} of {len(videos)}: {video.name}", file=sys.stderr)
        report = check_one(video)
        issues = [{key: item[key] for key in ("id", "name", "status", "detail", "fix")}
                  for item in report.get("checks", []) if item["status"] in ("FAIL", "WARN")]
        issues.sort(key=lambda item: item["status"] != "FAIL")
        rows.append({"file": video.name, "result": report["result"],
                     "fails": sum(i["status"] == "FAIL" for i in issues),
                     "warns": sum(i["status"] == "WARN" for i in issues),
                     "error": report.get("error"), "issues": issues})
    rows.sort(key=lambda r: (STATUSES.index(r["result"]), -r["fails"], -r["warns"], r["file"]))
    for rank, row in enumerate(rows, 1):
        row["rank"] = rank

    tally = {}
    for issue in (issue for row in rows for issue in row["issues"]):
        entry = tally.setdefault(issue["id"], {"id": issue["id"], "name": issue["name"], "FAIL": 0, "WARN": 0})
        entry[issue["status"]] += 1
    top = sorted(tally.values(), key=lambda t: (-t["FAIL"] - t["WARN"], -t["FAIL"], t["name"]))
    counts = {status: sum(r["result"] == status for r in rows) for status in STATUSES}
    return {"mode": "batch", "result": next(s for s in STATUSES if counts[s]),
            "counts": counts, "top_issues": top, "videos": rows}


def issue_names(row):
    return row["error"] or ", ".join(f"{i['name']} ({i['status']})" for i in row["issues"]) or "none"


def counted(entry):
    return ", ".join(f"{entry[s]} {s}" for s in ("FAIL", "WARN") if entry[s])


def print_batch(report):
    total = sum(report["counts"].values())
    print(f"shorts-qa batch: {total} video{'' if total == 1 else 's'}, most work first")
    wide = max(len("File"), *(len(row["file"]) for row in report["videos"]))
    print(f"{'#':>3}  {'Result':<6}  {'FAILs':>5}  {'WARNs':>5}  {'File':<{wide}}  Issues")
    for row in report["videos"]:
        print(f"{row['rank']:>3}  {row['result']:<6}  {row['fails']:>5}  {row['warns']:>5}  "
              f"{row['file']:<{wide}}  {issue_names(row)}")
    print("Totals: " + ", ".join(f"{report['counts'][s]} {s}" for s in reversed(STATUSES)))
    if report["top_issues"]:
        print("Most common issues:")
        for entry in report["top_issues"]:
            print(f"  {entry['name']}: {counted(entry)}")
    print("Not checked: text behind app buttons, and how the sound feels. Look at each video's pictures and listen once.")
    print(f"RESULT: {report['result']}")


def measurements(report):
    """Pull out the numbers worth comparing. None means it was not measured."""
    data = {item["id"]: item["data"] for item in report["checks"]}
    gaps, frozen = data["dead_air"].get("gaps"), data["frozen_picture"]["stretches"]

    def total(pairs):
        return None if pairs is None else round(sum(end - start for start, end in pairs), 2)

    covered = data["black_bars"].get("covered")
    return {
        "Duration (s)": data["duration"]["seconds"],
        "Loudness (LUFS)": data["loudness"].get("lufs"),
        "Average loudness (dB)": data["loudness"].get("mean_db"),
        "Peak loudness (dB)": data["loudness"].get("peak_db"),
        "Silent gaps": None if gaps is None else len(gaps),
        "Silent time (s)": total(gaps),
        "Cuts": len(data["cut_pacing"]["cuts"]),
        "Average shot (s)": data["cut_pacing"]["average_shot_seconds"],
        "Frozen time (s)": total(frozen),
        "Black time (s)": total(data.get("black_scenes", {}).get("stretches")),
        "Dark edges (% of picture)": None if covered is None else round(covered * 100),
    }


def bad_time(check):
    """Add up the silent, still or black seconds in one check."""
    return sum(end - start for start, end in check["data"].get("gaps") or check["data"].get("stretches") or [])


def diff(old, new):
    """Compare two reports of the same video. If the old one could not be checked, say so and keep the new results."""
    unread = old.get("error")
    if unread:
        old = {**old, "checks": [{**item, "status": "SKIP", "detail": "not checked", "data": {}} for item in new["checks"]]}
    groups = {"fixed": [], "remains": [], "regressions": [], "not_comparable": []}
    for before, after in zip(old["checks"], new["checks"]):
        was, now = before["status"], after["status"]
        if {was, now} <= {"PASS", "NOTE"} or was == now == "SKIP" or unread and now in ("PASS", "NOTE"):
            continue
        if "SKIP" in (was, now):  # A check that did not run can never count as fixed.
            group = "not_comparable"
        elif SEVERITY[now] > SEVERITY[was] or was == now and bad_time(after) - bad_time(before) > GROWN:
            group = "regressions"
        else:
            group = "remains" if SEVERITY[now] else "fixed"
        groups[group].append({"id": after["id"], "name": after["name"], "old_status": was, "new_status": now,
                              "old_detail": before["detail"], "new_detail": after["detail"], "fix": after["fix"]})
    second = measurements(new)
    first = dict.fromkeys(second) if unread else measurements(old)
    changes = [{"name": name, "old": first[name], "new": second[name],
                "change": None if None in (first[name], second[name]) else round(second[name] - first[name], 2)}
               for name in first]
    return {"mode": "diff", "result": new["result"],
            "old": {"file": old["file"], "result": old["result"], "error": unread},
            "new": {"file": new["file"], "result": new["result"]}, **groups, "measurements": changes}


def print_diff(report):
    print(f"shorts-qa diff: {report['old']['file']} ({report['old']['result']}) "
          f"-> {report['new']['file']} ({report['new']['result']})")
    if report["old"]["error"]:
        print(f"The old video could not be checked, so these are only the new one's results. {report['old']['error']}")
    for key, title in (("fixed", "Fixed"), ("remains", "Still there"), ("regressions", "New or worse"),
                       ("not_comparable", "Could not compare")):
        print(f"{title}: {len(report[key]) or 'none'}")
        for item in report[key]:
            print(f"  {item['name']}: {item['old_status']} -> {item['new_status']} ({item['new_detail']})")
            if item["fix"]:
                print(f"    Fix: {item['fix']}")

    def show(value):
        return "not measured" if value is None else f"{value:g}"

    print("Measurements (old -> new):")
    for item in report["measurements"]:
        change = "" if not item["change"] else f" ({item['change']:+g})"
        print(f"  {item['name']}: {show(item['old'])} -> {show(item['new'])}{change}")
    print(f"RESULT (new video): {report['result']}")
