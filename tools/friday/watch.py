"""Wait for the organisers to publish the twist, then print it. HQ starts this before 16:15.

    .venv/bin/python -B tools/friday/watch.py [KIT_URL]

Checks every 5 seconds and stops at the first change to any branch or tag. It then prints the commit messages,
the changed files and the README's twist section, and saves that section to rule.txt for `drop.py`.
"""

import re
import sys
import time
from datetime import datetime
from pathlib import Path
from tempfile import mkdtemp

from drop import DESK, KIT, PIN, run

url = sys.argv[1] if len(sys.argv) > 1 else KIT
known = f"{PIN}\trefs/heads/main"
failed = 0
while True:
    code, refs = run("git", "ls-remote", "--heads", "--tags", url)
    if code == 0 and refs and refs != known:
        break
    failed = failed + 1 if code else 0
    if failed == 12:  # a minute without an answer
        sys.exit(f"CAN'T REACH {url}. Check the wifi or use the phone's hotspot, then start this again.\n{refs}")
    time.sleep(5)
print(f"NEW AT {datetime.now():%H:%M:%S}\n{refs}\n")
new = next((line.split("\t") for line in refs.splitlines() if line not in known), refs.split("\t"))
folder = Path(mkdtemp(prefix="twist-", dir=DESK / "evidence"))
kit = folder / "kit"
code, said = run("git", "clone", "-q", url, kit)
code, said = run("git", "-C", kit, "checkout", "-q", new[0]) if code == 0 else (code, said)
if code:
    sys.exit(f"It changed, but the download failed: {said}")
print(run("git", "-C", kit, "log", "--format=%h %an: %B", f"{PIN}..HEAD")[1])
print(run("git", "-C", kit, "diff", "--stat", PIN, "HEAD")[1], "\n")
readme = (kit / "README.md").read_text()
twist = re.search(r"^## The twist\n(.*?)(?=^## |^---|\Z)", readme, re.M | re.S)
text = twist[1].strip() if twist else readme
(folder / "rule.txt").write_text(text + "\n")
print(f"THE README SAYS:\n{text}\n\nSaved in {folder / 'rule.txt'}. Version to use: --ref {new[0]}")
