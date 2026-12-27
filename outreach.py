"""LinkedIn outreach helper: keeps the list, checks the notes and sends approved requests.

`login`, `profile`, `send` and `inbox` drive a separate browser window (browser.py).
`capture`, `next` and `messages` are the by-hand versions and never touch LinkedIn.
Run `python outreach.py -h` for the commands.
"""
import argparse, csv, datetime, difflib, json, os, re, subprocess, sys, webbrowser
from pathlib import Path

HERE = Path(__file__).resolve().parent
DB = Path(os.environ.get("OUTREACH_DB", HERE / "people.csv"))
FIELDS = ["name", "company", "url", "status", "note", "sent_on", "updated_on", "log"]
STATUSES = ["queued", "sent", "accepted", "replied", "held", "dead", "personal"]
SETTINGS = {
    "note_limit": 200,             # free accounts; paid accounts get 300
    "blocked_words": [],           # notes containing these are held back
    "contact_personally": [],      # schools whose alumni you'd rather contact yourself
    "require_current_company": True,
}
_file = Path(os.environ.get("OUTREACH_SETTINGS", HERE / "settings.json"))
if _file.exists():
    SETTINGS.update(json.loads(_file.read_text(encoding="utf-8")))
LIMIT = SETTINGS["note_limit"]


def school_match(text):
    return next((s for s in SETTINGS["contact_personally"] if s.lower() in text.lower()), None)
URL = re.compile(r"https?://(?:www\.)?linkedin\.com/in/[^\s/|)>?]+", re.I)


def today():
    return datetime.date.today().isoformat()


def load():
    if not DB.exists():
        return []
    with open(DB, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def save(people):
    tmp = DB.with_suffix(".tmp")
    with open(tmp, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, FIELDS)
        w.writeheader()
        w.writerows(people)
    os.replace(tmp, DB)


def slug(url):
    m = URL.search(url or "")
    return m.group(0).rsplit("/", 1)[1].lower() if m else ""


def find_same(people, name, url):
    for p in people:
        if (slug(url) and slug(url) == slug(p["url"])) or p["name"].lower() == name.lower():
            return p


def pick(people, text):
    hits = [p for p in people if text.lower() in p["name"].lower()]
    exact = [p for p in hits if p["name"].lower() == text.lower()]
    hits = exact or hits
    if len(hits) != 1:
        sys.exit(f"{len(hits)} people match '{text}'" + "".join(f"\n  {p['name']}, {p['company']}" for p in hits))
    return hits[0]


def mark(p, status, text=""):
    p["status"], p["updated_on"] = status, today()
    if status == "sent":
        p["sent_on"] = today()
    if text:
        p["log"] = (p["log"] + " | " if p["log"] else "") + f"{today()}: {text}"


def template_match(people, p, note):
    """An earlier note that is nearly the same once names are taken out."""
    def bare(q, text):
        for word in (q["company"], q["name"], q["name"].split()[0]):
            text = re.sub(re.escape(word), "", text, flags=re.I) if word else text
        return text.lower()
    for q in people:
        if q is p:
            break  # only people ahead of this one, so two alike don't block each other
        if q["note"] and difflib.SequenceMatcher(None, bare(p, note), bare(q, q["note"])).ratio() > 0.85:
            return q


def problems(people, p, note):
    out = []
    if not note:
        return ["there is no note yet"]
    if len(note) > LIMIT:
        out.append(f"the note is {len(note)} characters; the limit is {LIMIT}")
    for word in SETTINGS["blocked_words"]:
        if word.lower() in note.lower():
            out.append(f"the note mentions {word}")
    q = template_match(people, p, note)
    if q:
        out.append(f"the note is nearly the same as {q['name']}'s; write something specific to this person")
    return out


def days_ago(iso):
    try:
        return (datetime.date.today() - datetime.date.fromisoformat(iso)).days
    except ValueError:
        return 9999


def cmd_safety(a):
    people = load()
    sent = [p for p in people if p["sent_on"]]
    yes = [p for p in sent if p["status"] in ("accepted", "replied")]
    waiting = [p for p in sent if p["status"] == "sent"]
    print(f"Sent today: {sum(days_ago(p['sent_on']) == 0 for p in sent)}")
    print(f"Sent in the last 7 days: {sum(days_ago(p['sent_on']) < 7 for p in sent)}")
    print(f"Accepted: {len(yes)} of {len(sent)}" + (f" ({100 * len(yes) // len(sent)}%)" if sent else ""))
    print(f"Still pending: {len(waiting)}, {sum(days_ago(p['sent_on']) >= 21 for p in waiting)} of them for 3 weeks or more")


def copy(text):
    if sys.platform == "win32":
        subprocess.run("clip", input=text.encode("utf-16-le"), shell=True, check=True)
        return
    tool = ["pbcopy"] if sys.platform == "darwin" else ["xclip", "-selection", "clipboard"]
    try:
        subprocess.run(tool, input=text.encode(), check=True)
    except FileNotFoundError:
        print(f"({tool[0]} isn't installed, so copy the note above by hand)")


def paste():
    if sys.platform == "win32":
        tool = ["powershell", "-NoProfile", "-Command", "[Console]::OutputEncoding=[Text.Encoding]::UTF8; Get-Clipboard -Raw"]
    else:
        tool = ["pbpaste"] if sys.platform == "darwin" else ["xclip", "-selection", "clipboard", "-o"]
    try:
        return subprocess.run(tool, capture_output=True, check=True).stdout.decode("utf-8", "replace")
    except FileNotFoundError:
        sys.exit(f"{tool[0]} isn't installed, so the clipboard can't be read.")


HEADINGS = {"about", "experience", "education", "activity", "featured", "services", "skills", "licenses & certifications",
            "projects", "volunteering", "publications", "patents", "honors & awards", "courses", "languages",
            "organizations", "recommendations", "interests", "causes", "test scores", "people also viewed",
            "more profiles for you", "people you may know", "explore premium profiles"}


def sections(text):
    """Split copied profile text by heading, dropping the doubled lines LinkedIn copies."""
    out, now, last = {}, None, None
    for line in text.splitlines():
        line = line.strip()
        half = len(line) // 2
        if half and len(line) % 2 == 0 and line[:half] == line[half:]:
            line = line[:half]
        if not line or line == last:
            continue
        last = line
        if line.lower() in HEADINGS:
            now = line.lower()
            out.setdefault(now, [])
        elif now:
            out[now].append(line)
    return out


def profile_path(p):
    return DB.parent / "profiles" / (re.sub(r"[^\w-]", "_", slug(p["url"]) or p["name"].lower()) + ".txt")


def cmd_capture(a):
    p = pick(load(), a.name)
    if p["url"]:
        webbrowser.open(p["url"])
    print(f"{p['name']}'s profile is open. Scroll to the bottom so it all loads, click a blank")
    print("spot on the page, then press Ctrl+A and Ctrl+C.")
    try:
        input("Press Enter here once it's copied: ")
    except EOFError:
        sys.exit("Cancelled.")
    save_profile(p, paste())


def save_profile(p, text):
    if p["name"].split()[0].lower() not in text.lower():
        sys.exit(f"The page text doesn't mention {p['name'].split()[0]}, so nothing was saved.")
    got = sections(text)
    if not got.get("experience"):
        sys.exit("I couldn't find an Experience section, so nothing was saved.")
    keep = [f"{h.title()}\n" + "\n".join(got[h]) for h in ("about", "experience", "education") if got.get(h)]
    path = profile_path(p)
    path.parent.mkdir(exist_ok=True)
    path.write_text(f"{p['name']}, {p['company']}\nCopied {today()}\n\n" + "\n\n".join(keep) + "\n", encoding="utf-8")
    print(f"\nSaved to {path}\n\nTop of Experience:")
    for line in got["experience"][:4]:
        print("  " + line)
    if p["company"].split("(")[0].strip().lower() not in " ".join(got["experience"][:4]).lower():
        print(f"  Check this: {p['company']} isn't in the top entry.")
    if SETTINGS["contact_personally"] and not got.get("education"):
        print("  Check this: no Education section, so your schools can't be ruled out.")
    elif school := school_match(" ".join(got.get("education") or [])):
        print(f"  {school} is under Education. Contact them personally.")


def blockers(p, text):
    """Reasons from the profile not to contact someone, as (status, reason)."""
    got = sections(text)
    top = " ".join((got.get("experience") or [])[:4]).lower()
    if school := school_match(" ".join(got.get("education") or [])):
        return "personal", f"went to {school}, so contact them personally"
    if SETTINGS["contact_personally"] and not got.get("education"):
        return "held", "no Education section, so your schools can't be ruled out"
    if SETTINGS["require_current_company"] and p["company"].split("(")[0].strip().lower() not in top:
        return "held", f"{p['company']} isn't the top entry in Experience"


def cmd_login(a):
    import browser
    try:
        browser.login()
    except browser.Stop as e:
        sys.exit(f"Stopped: {e}")


def cmd_profile(a):
    import browser
    p = pick(load(), a.name)
    if not slug(p["url"]):
        sys.exit(f"There's no LinkedIn link on file for {p['name']}.")
    try:
        with browser.window() as page:
            text = browser.open_profile(page, p["url"])
    except browser.Stop as e:
        sys.exit(f"Stopped: {e}")
    save_profile(p, text)


def cmd_send(a):
    """Send to the people named, once you have read their notes and typed send."""
    import browser
    people = load()
    batch = []
    for name in a.names:
        p = pick(people, name)
        bad = problems(people, p, p["note"])
        if p["status"] != "queued" or p["sent_on"]:
            bad.insert(0, f"they're marked {p['status']}, not queued")
        if not slug(p["url"]):
            bad.append("there's no LinkedIn link on file")
        if bad:
            sys.exit(f"Nothing was sent. {p['name']}: " + "; ".join(bad))
        if p not in batch:
            batch.append(p)
    for p in batch:
        print(f"\n{p['name']}, {p['company']}\n  {p['note']}")
    if input(f"\nType send to send these {len(batch)}: ").strip().lower() != "send":
        sys.exit("Nothing was sent.")
    done = 0
    try:
        with browser.window() as page:
            for p in batch:
                try:
                    why = blockers(p, browser.open_profile(page, p["url"]))
                    if why:
                        mark(p, *why)
                        save(people)
                        print(f"Skipped {p['name']}: {why[1]}")
                        continue
                    browser.connect(page, p["name"], p["note"])
                except browser.Skip as e:
                    mark(p, "held", str(e))
                    save(people)
                    print(f"Skipped {p['name']}: {e}")
                    continue
                # Record it before checking, so a crash can't lead to a second request.
                mark(p, "sent", "sent by the tool")
                save(people)
                if not browser.confirmed(page, p["name"]):
                    mark(p, "sent", "not confirmed: check the profile shows Pending")
                    save(people)
                    raise browser.Stop(f"I clicked Send for {p['name']} but couldn't confirm it went. Check their profile.")
                done += 1
                print(f"Sent to {p['name']}.")
    except browser.Stop as e:
        sys.exit(f"Stopped after {done} confirmed: {e}")
    print(f"\n{done} of {len(batch)} sent.")


def cmd_inbox(a):
    import browser
    try:
        with browser.window() as page:
            chats = browser.inbox(page)
    except browser.Stop as e:
        sys.exit(f"Stopped: {e}")
    people = load()
    for name, text in chats:
        p = next((p for p in people if p["name"].lower() == name.lower()), None)
        print(f"{name}{' [' + p['status'] + ']' if p else ''}: {text}")
    print("\nNothing was opened, marked as read or logged.")


def cmd_import(a):
    """Load people from a CSV with name, company and url columns, plus optional status, sent_on and note."""
    people, added = load(), 0
    with open(a.file, encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            row = {(k or "").strip().lower(): (v or "").strip() for k, v in row.items() if isinstance(v, str)}
            if not row.get("name") or find_same(people, row["name"], row.get("url", "")):
                continue
            status = row.get("status", "").lower() or "held"
            if status not in STATUSES:
                sys.exit(f"{row['name']} has the status '{status}'. Use one of: {', '.join(STATUSES)}. Nothing was imported.")
            p = {k: row.get(k, "") for k in FIELDS}
            p.update(status=status, updated_on=today())
            people.append(p)
            added += 1
    save(people)
    print(f"Imported {added} people.")


def cmd_add(a):
    people = load()
    if not slug(a.url):
        sys.exit("That isn't a linkedin.com/in/... link.")
    old = find_same(people, a.name, a.url)
    if old:
        sys.exit(f"Already on file: {old['name']}, {old['company']} ({old['status']}).")
    p = dict.fromkeys(FIELDS, "")
    p.update(name=a.name, company=a.company, url=URL.search(a.url).group(0), status="queued", note=a.note, updated_on=today())
    people.append(p)
    save(people)
    print(f"Queued {a.name}.")
    for x in problems(people, p, a.note):
        print("  Fix before sending:", x)


def cmd_note(a):
    people = load()
    p = pick(people, a.name)
    p["note"], p["updated_on"] = a.note, today()
    save(people)
    print(f"Saved {p['name']}'s note ({len(a.note)} characters).")
    for x in problems(people, p, a.note):
        print("  Fix before sending:", x)


def cmd_next(a):
    people = load()
    queue = [p for p in people if p["status"] == "queued"]
    if not queue:
        print("Nobody is queued. Add someone with: python outreach.py add")
    for p in queue:
        bad = problems(people, p, p["note"])
        if bad:
            print(f"\nSkipping {p['name']}: " + "; ".join(bad))
            continue
        print(f"\n{p['name']}, {p['company']}\n{p['url']}\n\n  {p['note']}\n  ({len(p['note'])} characters)\n")
        copy(p["note"])
        webbrowser.open(p["url"])
        print("The profile is open and the note is on your clipboard. Check that:")
        print(f"  - {p['company']} is the top, current entry in Experience")
        for school in SETTINGS["contact_personally"]:
            print(f"  - {school} isn't under Education")
        try:
            ans = input("[s]ent, [d]ead lead, [p]ersonal, [l]ater, [q]uit: ").strip().lower()[:1]
        except EOFError:
            break
        if ans == "q":
            break
        if ans in "sdp" and ans:
            mark(p, {"s": "sent", "d": "dead", "p": "personal"}[ans])
            save(people)


def cmd_messages(a):
    webbrowser.open("https://www.linkedin.com/messaging/")
    print("Your LinkedIn inbox is open. Log what you see with:")
    print('  python outreach.py accepted "Name"')
    print('  python outreach.py replied "Name" "what they said"')
    cmd_todo(a)


def cmd_mark(a):
    people = load()
    p = pick(people, a.name)
    mark(p, a.cmd, a.text)
    save(people)
    print(f"{p['name']}: {a.cmd}")


def cmd_queue(a):
    people = load()
    p = pick(people, a.name)
    if p["sent_on"]:
        sys.exit(f"{p['name']} was already sent a request on {p['sent_on']}.")
    mark(p, "queued", f"requeued, was {p['status']}")
    save(people)
    print(f"Queued {p['name']}.")


def cmd_todo(a):
    people = load()
    for status, title in (("replied", "Replied, answer or book a time"), ("accepted", "Accepted, thank them and suggest times")):
        rows = [p for p in people if p["status"] == status]
        if rows:
            print(f"\n{title}:")
            for p in rows:
                print(f"  {p['name']}, {p['company']}  {p['log']}")


def cmd_status(a):
    people = load()
    for s in STATUSES:
        print(f"  {s:<9}{sum(p['status'] == s for p in people)}")
    print(f"  sent today: {sum(p['sent_on'] == today() for p in people)}")


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description="LinkedIn outreach helper.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    def cmd(name, fn, help, *args):
        s = sub.add_parser(name, help=help)
        for x in args:
            s.add_argument(x, **({"nargs": "?", "default": ""} if x in ("text",) else {}))
        s.set_defaults(fn=fn)
        return s
    cmd("import", cmd_import, "load people from a CSV file", "file")
    cmd("add", cmd_add, "queue someone", "name", "company", "url").add_argument("--note", default="")
    cmd("note", cmd_note, "write or replace someone's note", "name", "note")
    cmd("capture", cmd_capture, "save someone's Experience from the profile you copy", "name")
    cmd("next", cmd_next, "work through the queue: opens each profile and copies the note")
    cmd("messages", cmd_messages, "open your LinkedIn inbox and list who needs an answer")
    cmd("login", cmd_login, "sign in to LinkedIn in the tool's own browser window")
    cmd("profile", cmd_profile, "open someone's profile and save their Experience", "name")
    cmd("send", cmd_send, "show the notes, then send to the people you name once you confirm").add_argument("names", nargs="+")
    cmd("inbox", cmd_inbox, "list your recent conversations without opening them")
    cmd("safety", cmd_safety, "show how much you've sent and how many accepted")
    cmd("queue", cmd_queue, "put someone on file back in the queue", "name")
    for s in ("accepted", "replied", "dead", "personal"):
        cmd(s, cmd_mark, f"mark someone as {s}", "name", "text")
    cmd("todo", cmd_todo, "list who needs an answer")
    cmd("status", cmd_status, "count people by status")
    a = ap.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
