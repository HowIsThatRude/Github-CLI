# LinkedIn outreach CLI

A small command-line tool for personal, one-at-a-time LinkedIn outreach. It keeps your contact list, saves the background you need for a good note, checks each note before it goes out, and can send the requests you approve.

It is not a mass-sending bot. You name each person, read each note and confirm before anything is sent.

> **Read this first.** LinkedIn's [User Agreement](https://www.linkedin.com/legal/user-agreement) bans unauthorized automation, and accounts that use it can be restricted or closed. The commands marked "automated" below are that kind of automation. The tool does not hide what it is, and it stops when it sees a LinkedIn warning, sign-in page or security check. The by-hand commands never control LinkedIn. Use the automated ones at your own risk.

**Status:** the automated commands are tested on fake local pages, not yet on the live site. LinkedIn's page layout may need small fixes in `browser.py`. Built and tested on Windows; the macOS and Linux clipboard support is untested.

## Install

You need Python 3.10 or later. The automated commands also need Google Chrome and Playwright:

```
pip install -r requirements.txt
```

## Use it by hand

```
python outreach.py add "Full Name" "Company" "https://www.linkedin.com/in/their-link"
python outreach.py capture "Full Name"
python outreach.py note "Full Name" "Your note"
python outreach.py next
```

`capture` opens their profile and saves the About, Experience and Education sections from the page you copy. `next` opens each queued profile with the note on your clipboard. You paste it and press Send.

## Use the automated commands

```
python outreach.py login
python outreach.py profile "Full Name"
python outreach.py send "Full Name"
python outreach.py inbox
```

- `login` opens a separate Chrome window. You type your own password there; the tool doesn't read or save it.
- `profile` saves someone's background for you.
- `send` shows the notes, waits for you to type `send`, then checks each profile before connecting. It never sends without the note.
- `inbox` lists recent conversations without opening them.

## Write notes worth reading

Pick each person for a reason, mention one real thing about them, and ask something only they could answer. If the note would still make sense sent to someone else, rewrite it. The tool holds back a note that is empty, too long, uses a word you've blocked or is nearly the same as an earlier one.

Keep the numbers low. If few people accept, improve who you pick and what you write before sending more. If LinkedIn warns you, stop.

## Settings

Copy `settings.example.json` to `settings.json` and edit it. Every setting is optional.

| Setting | What it does |
|---|---|
| `note_limit` | Longest note allowed. Default 200 |
| `blocked_words` | Holds back notes that contain these words |
| `contact_personally` | Schools whose alumni you'd rather contact yourself |
| `require_current_company` | Skips people whose company isn't their top Experience entry. Default true |

## All commands

| Command | What it does |
|---|---|
| `import FILE` | Loads people from a CSV. See `sample.csv` |
| `add`, `note`, `queue` | Adds someone, writes their note, or puts them back in the queue |
| `capture`, `next`, `messages` | By-hand versions |
| `login`, `profile`, `send`, `inbox` | Automated versions |
| `accepted`, `replied`, `dead`, `personal` | Updates someone's status |
| `todo` | Lists who needs an answer |
| `status`, `safety` | Shows counts, acceptance rate and pending requests |

## Your data

Your contacts are in `people.csv`, saved backgrounds are in `profiles/`, and your sign-in is in `.outreach-browser` in your home folder. Git ignores the first two and the third is outside the repo. They hold other people's details and your session, so don't share them.

## Tests

```
python tests.py
```

These use fake pages on your own computer and never contact LinkedIn.

## License

MIT
