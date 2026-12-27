"""The separate browser window that outreach.py controls (Playwright, your installed Chrome).

It is openly automated: no disguises, no faked timing. You sign in yourself. It stops
at any LinkedIn warning, sign-in or security page, and never tries to get past one.
"""
import os, re, sys
from contextlib import contextmanager
from pathlib import Path

SITE = os.environ.get("OUTREACH_SITE", "https://www.linkedin.com")
# Kept outside the repo, because it holds your LinkedIn sign-in.
PROFILE = Path(os.environ.get("OUTREACH_BROWSER", Path.home() / ".outreach-browser"))
WARNING = re.compile(r"unusual activity|suspicious activity|temporarily restricted|account (?:is|has been) restricted|"
                     r"security (?:check|verification)|weekly invitation limit|invitation limit|automated (?:tool|activity)", re.I)


class Stop(Exception):
    """End the whole run."""


class Skip(Exception):
    """Leave this person and go on to the next."""


@contextmanager
def window():
    from playwright.sync_api import Error, sync_playwright
    with sync_playwright() as pw:
        ctx = pw.chromium.launch_persistent_context(
            str(PROFILE), channel="chrome", headless=bool(os.environ.get("OUTREACH_HEADLESS")), no_viewport=True)
        try:
            page = ctx.pages[0] if ctx.pages else ctx.new_page()
            page.set_default_timeout(15000)
            yield page
        except Error as e:
            raise Stop("the page didn't respond as expected, so LinkedIn may have changed it. " + str(e).splitlines()[0])
        finally:
            ctx.close()


def check(page):
    if re.search(r"/(checkpoint|authwall|login|uas|signup)\b", page.url):
        raise Stop("LinkedIn is asking you to sign in or verify. Run: python outreach.py login")
    for box in page.locator("h1, h2, [role=dialog], [role=alert]").all_inner_texts():
        if m := WARNING.search(box):
            raise Stop(f'LinkedIn is showing a warning ("{m.group(0)}"). Read it yourself before doing anything else.')


def login():
    with window() as page:
        page.goto(SITE + "/login")
        print("Sign in to LinkedIn in the new window. The tool doesn't see or save your password.")
        input("Press Enter here once you can see your feed: ")
        page.goto(SITE + "/feed/")
        check(page)
        print("Signed in. The window remembers it for next time.")


def open_profile(page, url):
    """Open a profile and return its text once the lower sections have loaded."""
    page.goto(SITE + "/in/" + url.rstrip("/").rsplit("/", 1)[1] + "/")
    check(page)
    main = page.locator("main").first
    main.wait_for()
    for _ in range(12):
        page.mouse.wheel(0, 1500)
        page.wait_for_timeout(400)
        if re.search(r"^Education$", main.inner_text(), re.M):
            break
    check(page)
    return main.inner_text()


def connect(page, name, note):
    """Send one request with its note. Never sends without the note, or to a different name."""
    page.evaluate("window.scrollTo(0, 0)")
    label = re.compile(rf"^Invite {re.escape(name)}\b.* to connect$", re.I)
    main = page.locator("main").first
    if main.get_by_role("button", name=re.compile(rf"^Pending.*{re.escape(name)}", re.I)).count():
        raise Skip("a request is already pending")
    button = page.get_by_label(label).filter(visible=True)
    if not button.count():
        more = main.get_by_role("button", name=re.compile(r"^More( actions)?$", re.I))
        if more.count():
            more.first.click()
            page.wait_for_timeout(500)
    if not button.count():
        raise Skip("there's no Connect button with this person's name on it")
    button.first.click()
    box = page.get_by_role("dialog")
    box.first.wait_for()
    check(page)
    if box.get_by_label(re.compile("email", re.I)).count():
        raise Skip("LinkedIn wants their email address first")
    add = box.get_by_role("button", name=re.compile("^Add a note$", re.I))
    if not add.count():
        raise Skip("LinkedIn didn't offer a note, so nothing was sent")
    add.first.click()
    page.wait_for_timeout(500)
    text = page.get_by_role("dialog").get_by_role("textbox")
    if not text.count():
        raise Stop("LinkedIn wouldn't open the note box. You may have used up your personalized notes. Nothing was sent.")
    text.first.fill(note)
    if text.first.input_value() != note:
        raise Stop("LinkedIn cut the note short, so nothing was sent.")
    page.get_by_role("dialog").get_by_role("button", name=re.compile(r"^Send( invitation)?$", re.I)).first.click()


def confirmed(page, name):
    """True once the profile itself shows the request as pending."""
    page.wait_for_timeout(1500)
    check(page)
    page.reload()
    main = page.locator("main").first
    main.wait_for()
    pending = main.get_by_role("button", name=re.compile(rf"^Pending.*{re.escape(name)}", re.I))
    try:
        pending.first.wait_for(timeout=6000)
        return True
    except Exception:
        check(page)
        return False


def inbox(page):
    """Read the conversation list only. Opening a chat would mark it as read."""
    page.goto(SITE + "/messaging/")
    check(page)
    rows = page.locator("main li").filter(has=page.locator("h3"))
    try:
        rows.first.wait_for()
    except Exception:
        check(page)
        raise Stop("I couldn't find your conversation list. LinkedIn may have changed the page.")
    out = []
    for row in rows.all():
        name = " ".join(row.locator("h3").first.inner_text().split())
        text = " ".join(row.inner_text().split())
        out.append((name, text.replace(name, "", 1).strip()))
    return out
