"""Write notes.json for the Constitution (A0000001) and its Additional Articles (A0000002): the suspended or
disapplied articles of the Constitution, the annulled 1999 revision of the Additional Articles, and the Laws &
Regulations Database's history notes (沿革).

Run from the repository root with standard-library Python 3.9 or later:

    python tools/constitution/notes.py --src DIR            # write both notes.json files and README.md files
    python tools/constitution/notes.py --src DIR --commit   # ... and one commit

What it does:

1. Source. The Ministry of Justice's Laws & Regulations Database (law.moj.gov.tw): the full text of the Additional
   Articles (LawAll.aspx?pcode=A0000002) and the history page (LawHistory.aspx) of each text, saved in DIR.
   Markup is removed and whitespace collapsed; nothing else is changed.
2. History notes: the numbered entries of each history page (from "1." up to the page footer), one note each,
   verbatim.
3. Status, Constitution: every sentence of the current Additional Articles that says articles of the Constitution
   "停止適用" (cease to apply) or that it applies "不適用憲法…" (without applying) becomes one entry per sentence:
   provision = the articles as the sentence names them (e.g. "憲法第二十五條至第三十四條及第一百三十五條"),
   state "suspended", by = the Additional Article that says so, date = the promulgation date of the current
   Additional Articles (2005-06-10, from the history page), and the sentence itself as basis.
4. Status, Additional Articles: the 1999 revision (history entry 5) is "annulled" by Judicial Yuan Interpretation
   No. 499 of 24 March 2000, as the history note itself says.
5. --commit: one commit, author the Laws & Regulations Database, dated noon (+08:00) on the retrieval day;
   Kind: documentation. Committer Lexifina, dated now (never before HEAD's committer date).
"""
import argparse, html, json, os, re, subprocess, sys, time, urllib.request
from pathlib import Path

BASE = "https://law.moj.gov.tw/LawClass/"
TEXTS = {"A0000001": Path("constitution/1947/A0000001"), "A0000002": Path("constitution/1991/A0000002")}
RETRIEVED = "2026-12-10"
README = """# {title}: notes

- `notes.json`: {what}, from the Ministry of Justice's Laws & Regulations Database (<{url}>), retrieved {day}.
  Rebuilt by `tools/constitution/notes.py`.
"""


def page(src, name, url):
    p = Path(src) / name
    if not p.exists():
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        p.write_bytes(urllib.request.urlopen(req, timeout=60).read())
    b = p.read_bytes().decode("utf-8")
    b = re.sub(r"(?s)<(script|style)[^>]*>.*?</\1>", " ", b)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", b))).strip()


def history(src, pcode):
    url = BASE + "LawHistory.aspx?pcode=" + pcode
    t = page(src, "hist-%s.html" % pcode, url)
    t = t[t.index("請詳見沿革") + len("請詳見沿革"):t.index(":::", t.index("請詳見沿革"))].strip()
    parts = re.split(r"(?:(?<=\s)|^)(\d+)\.(?=中華民國)", t)
    entries = {int(parts[i]): parts[i + 1].strip() for i in range(1, len(parts) - 1, 2)}
    if sorted(entries) != list(range(1, len(entries) + 1)):
        sys.exit("history entries out of order for " + pcode)
    return url, entries


def suspensions(src):
    url = BASE + "LawAll.aspx?pcode=A0000002"
    t = page(src, "all-A0000002.html", url)
    t = t[t.index("為因應國家統一前之需要"):]
    out = []
    parts = re.split(r"第 (\d+) 條 ", t)
    for art, body in zip(parts[1::2], parts[2::2]):
        for m in re.finditer(r"[^。：；]*(?:停止適用|不適用憲法)[^。：；]*", body):
            s = m.group(0).strip()
            refs = re.findall(r"憲法((?:第[一二三四五六七八九十百零]+條(?:第[一二三四五六七八九十]+項)?[、及至]?)+)", s)
            out.append(dict(provision="憲法" + "、".join(r.rstrip("、及至") for r in refs) if refs else s, state="suspended",
                            by="中華民國憲法增修條文第 %s 條" % art, basis=s, source=url))
    if not out:
        sys.exit("no suspension found")
    return out


def build(src):
    url1, h1 = history(src, "A0000001")
    url2, h2 = history(src, "A0000002")
    if "九十四年六月十日" not in h2[max(h2)]:
        sys.exit("latest Additional Articles version is not the 2005 one")
    date = "2005-06-10"
    sus = suspensions(src)
    for s in sus:
        s["date"] = date
    if "第 499 號解釋" not in h2[5].replace("第499號", "第 499 號"):
        sys.exit("history entry 5 does not name Interpretation No. 499")
    files = {
        TEXTS["A0000001"]: (dict(status=sus, notes=[dict(provision="中華民國憲法", note="%d.%s" % (k, v), source=url1)
                                                    for k, v in sorted(h1.items())]),
                            "中華民國憲法", "the articles the Additional Articles suspend or disapply, and the history "
                            "note (沿革)", url1),
        TEXTS["A0000002"]: (dict(status=[dict(provision="中華民國憲法增修條文（民國八十八年九月十五日修正公布第 1、4、9、10 條）",
                                              state="annulled", by="司法院大法官釋字第 499 號解釋", date="2000-03-24",
                                              basis=h2[5], source=url2)],
                                 notes=[dict(provision="中華民國憲法增修條文", note="%d.%s" % (k, v), source=url2)
                                        for k, v in sorted(h2.items())]),
                            "中華民國憲法增修條文", "the annulled 1999 revision and the history notes (沿革)", url2),
    }
    return files


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", required=True)
    ap.add_argument("--commit", action="store_true")
    a = ap.parse_args()
    paths = []
    for folder, (data, title, what, url) in build(a.src).items():
        (folder / "notes.json").write_bytes((json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
        (folder / "README.md").write_bytes(README.format(title=title, what=what, url=url, day=RETRIEVED).encode("utf-8"))
        paths += [(folder / "notes.json").as_posix(), (folder / "README.md").as_posix()]
        print(folder.as_posix(), len(data["status"]), "status,", len(data["notes"]), "notes")
    if not a.commit:
        return
    head = int(subprocess.run(["git", "log", "-1", "--format=%ct"], capture_output=True, text=True).stdout)
    env = dict(os.environ, GIT_AUTHOR_NAME="Laws & Regulations Database of the Republic of China (Taiwan)",
               GIT_AUTHOR_EMAIL="law-moj-notes@moj.gov.tw.invalid", GIT_AUTHOR_DATE=RETRIEVED + "T12:00:00+08:00",
               GIT_COMMITTER_DATE="@%d +0000" % max(int(time.time()), head + 1))
    subprocess.run(["git", "add", "--sparse", "--"] + paths + ["tools/constitution/notes.py"], check=True)
    subprocess.run(["git", "-c", "user.name=Lexifina", "-c", "user.email=taiwan-law@lexifina.com", "commit", "-q",
                    "-m", "Constitution and Additional Articles: status and history notes\n\nArticles of the "
                    "Constitution suspended or disapplied by the Additional Articles, the 1999 revision annulled by "
                    "Interpretation No. 499, and the history notes (沿革) of both texts, from the Ministry of "
                    "Justice's Laws & Regulations Database.\n\nIn-force: %s\nSource: %sLawHistory.aspx?pcode=A0000002\n"
                    "Kind: documentation\n" % (RETRIEVED, BASE)], check=True, env=env)


if __name__ == "__main__":
    main()
