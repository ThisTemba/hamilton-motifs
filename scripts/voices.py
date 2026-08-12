"""Which part of a lyric line is one voice, and which part is another.

ROLE: active, shared. Imported by align.py and check_alignment.py, so the
whole-song alignment and the thing that measures it agree on what a line asked
the aligner to place. Deliberately dependency-free — check_alignment.py is
imported by build_viz_data.py, which must not have to load torch.

realign_counterpoint.py deliberately does NOT use this — its per-voice streams
keep the parentheticals, and it says why inline.

Genius writes a second voice into the line itself: "If you stand for nothing
(What do you want, Burr?)" is two groups singing different words at the same
moment. Forced alignment is one sequential stream and must consume every word
in order, so it is forced to put the parenthetical *between* the words either
side of it. It cannot; those seconds are already spoken for. What it does
instead is squeeze both voices into the gap it has, which crushed the end of
"The Room Where It Happens" and dragged the motif windows off the phrase.

The star token does not save this. Stars absorb audio that no word claims; the
problem here is not unclaimed audio but misordered claims.

So the second voice is left out of the alignment target. Only the main voice
has to be placed in order, it spreads over the seconds it actually occupies,
and the stars cover what the other voice is singing over. The full line text is
untouched — this decides what gets *aligned*, never what gets shown.
"""

import re

PARENTHETICAL = re.compile(r"\([^)]*\)?")   # unclosed too: Genius has a few
ALNUM = re.compile(r"[A-Za-z0-9]")


def alignment_text(text: str) -> str:
    """The part of a line to align against: its main voice.

    A line that is *entirely* parenthetical is not an overlap — it is a solo
    second voice at that moment, the only thing sounding — so it keeps its
    words. 61 lines are like this, 47 of them in "Satisfied"; stripping them
    would leave nothing to align and they would lose their timing altogether.

    Known limitation, deliberately left: not every parenthetical is
    simultaneous. Some are call-and-response and genuinely sequential, and this
    does not try to tell the two apart. The cost of getting it wrong that way is
    small and one-sided — those words get no timing of their own and a star
    covers them — while the line still gets the span of its main text, which is
    the part a motif quotes.

    Anything measuring what the aligner was *asked* to do has to measure this,
    not the raw line. Counting the whole line reports articulation rates for
    words nobody was placing — "I (I wanna be in the room)" reads as 900
    characters per second — and flags regions that are fine.
    """
    stripped = PARENTHETICAL.sub(" ", text)
    return stripped if ALNUM.search(stripped) else text
