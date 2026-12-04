"""Deterministic filler text with canary words at exact character offsets.

A canary is an upper-case marker like CANARY-K7Q-02040 whose last digits are its start offset (in Python
characters, i.e. Unicode code points). Filler is plain sentences, so a cut point can be read off exactly.
"""
import random

WORDS = ("the server keeps notes about build steps and each note has a short title a date and a list of tags "
         "use the search tool before reading files when a question names a project or a person").split()
ALPHABETS = {"ascii": None, "accents": "çãéüñøß", "emoji": "🧪📦🔧"}

def canary(off, tag):
    return f"CANARY-{tag}-{off:05d}"

def generate(length, canaries=(), alphabet="ascii", tag="K7Q", seed=1, words=None, literal=None):
    """words: {offset: word} places plain words (for keyword search tests) instead of canaries."""
    if literal is not None:      # exact text, for edge cases (e.g. an emoji across the cut)
        return literal
    rnd = random.Random(seed)
    extra = ALPHABETS[alphabet]
    out, marks = [], {c: canary(c, tag) for c in canaries}
    marks.update({int(k): v for k, v in (words or {}).items()})
    n = 0
    while n < length:
        if n in marks:
            w = marks[n] + " "
        else:
            w = rnd.choice(WORDS)
            if extra and rnd.random() < 0.3:
                w = w + rnd.choice(extra)
            w += " "
            nxt = min([c for c in marks if c > n], default=None)
            if nxt is not None and n + len(w) > nxt:   # pad with spaces up to the canary's exact offset
                w = " " * (nxt - n)
        out.append(w); n += len(w)
    return "".join(out)[:length]
