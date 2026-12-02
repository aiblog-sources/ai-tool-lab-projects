#!/usr/bin/env python3
"""Copy a results file into results/ without anything about the machine it ran on.

Usage: python3 bench/scrub.py <scratch-folder> <in.jsonl> <out.jsonl>
The scratch folder becomes <scratch>; the user name, host name and home folder become placeholders.
"""
import getpass, socket, sys
from pathlib import Path

scratch, src, dst = Path(sys.argv[1]).resolve(), Path(sys.argv[2]), Path(sys.argv[3])
subs = [(str(scratch), "<scratch>"), (str(Path.home()), "<home>"), (getpass.getuser(), "<user>"),
        (socket.gethostname(), "<host>")]
text = src.read_text()
for a, b in subs:
    text = text.replace(a, b)
dst.write_text(text)
print(dst, "written")
