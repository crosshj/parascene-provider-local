"""Humanize: the small timing, loudness and phrasing differences of people playing together."""

import random
import re

FEELS = ("auto", "tight", "natural", "loose")
AMOUNT = {"tight": .12, "natural": .6, "loose": 1.0}
# "auto" follows the drum kit: machines stay near the grid, players don't.
KIT_AMOUNT = {
    "chip": 0, "dance": .12, "electronic": .2, "808": .25, "power": .5, "acoustic": .6, "studio": .6, "room": .6,
    "lofi": .85, "orchestral": .8, "jazz": 1, "brush": 1,
}
# Seconds at full amount: random spread, and how far behind the beat the part sits.
SPREAD = {"drums": .004, "bass": .006, "guitar": .008, "keys": .009, "pad": .012, "arp": .006, "lead": .012, "harmony": .012}
BEHIND = {"lead": .010, "harmony": .014, "keys": .004, "snare": .007}



def amount(song):
    """0 = exactly on the grid, 1 = as loose as it gets."""
    return AMOUNT.get(song.get("feel"), KIT_AMOUNT.get(song["sounds"]["kit"], .6))


# Genres that swing even when the plan forgot to say so. The first match counts.
SWING = ((r"lo[\s-]?fi|chill\s?hop", .35), (r"jazz|swing|blues|shuffle|boogie|ragtime|dixieland|big band|be-?bop", .65))
STRAIGHT = r"bossa|samba|latin|afro|cuban|fusion|straight|funk|modal|ballad|nu[\s-]jazz|acid jazz|smooth jazz|blues[\s-]rock"


def default_swing(genre, style=""):
    """Swing for a plan that has none. `style` is the user's own wording, which can ask for straight time."""
    if re.search(STRAIGHT, f"{genre} {style}", re.I):
        return 0
    return next((amount for words, amount in SWING if re.search(rf"\b(?:{words})\b", genre, re.I)), 0)


class Feel:
    def __init__(self, song, middle=77):
        self.amount = amount(song)
        self.rng = random.Random(f"feel:{song['seed']}")
        self.beats, self.middle = song["beats"], middle
        self.offsets, self.drift = {}, [0.0]

    def _drift(self, bar):
        """The whole band leans ahead and behind together, so parts never come apart."""
        while len(self.drift) <= bar:
            self.drift.append(max(-.008, min(.008, self.drift[-1] * .7 + self.rng.gauss(0, .003))))
        return self.drift[bar]

    def late(self, part, beat, voice=""):
        """Seconds after the grid. Notes of one part on one beat share it."""
        if not self.amount:
            return 0.0
        slot = (part, voice, round(float(beat), 3))
        if slot not in self.offsets:
            spread = SPREAD.get(part, .006)
            own = max(-2 * spread, min(2 * spread, self.rng.gauss(0, spread)))
            self.offsets[slot] = self.amount * (own + BEHIND.get(voice or part, 0) + self._drift(int(max(0, beat) // self.beats)))
        return self.offsets[slot]

    def push(self, part, beat, pitch=None):
        """How hard to play: about 1. Follows the beat, the phrase and the line, plus a little chance."""
        if not self.amount:
            return 1.0
        at = float(beat) % self.beats
        accent = .07 if at < .01 else .03 if abs(at - self.beats / 2) < .01 else 0 if at % 1 < .01 else -.06 if at % .5 < .01 else -.11
        if part == "drums":
            accent *= .6  # patterns have their own accents
        if part in ("lead", "harmony"):
            phrase = (float(beat) / self.beats % 4) / 4
            accent = accent * .6 + .10 * (1 - abs(2 * phrase - 1.1)) - .05
            if pitch is not None:
                accent += .012 * max(-8, min(8, pitch - self.middle))
        return max(.6, min(1.3, 1 + self.amount * (accent + self.rng.gauss(0, .05))))

    def spread(self, low, high):
        """A random time in seconds, for rolling the notes of a chord."""
        return self.amount * self.rng.uniform(low, high)

    def phrase(self, notes):
        """[(start, length, pitch)] -> [(how much of the length to hold, joined to the note before)]."""
        out = []
        for i, (start, length, pitch) in enumerate(notes):
            before = notes[i - 1] if i else None
            after = notes[i + 1] if i + 1 < len(notes) else None
            joined = bool(before and before[0] + before[1] == start and before[2] != pitch and abs(before[2] - pitch) <= 5)
            if not after or after[0] > start + length:
                hold = .94  # last note before a breath
            elif after[2] == pitch:
                hold = .82  # a repeated note has to be struck again
            elif abs(after[2] - pitch) <= 5:
                hold = 1.02 if length >= .5 else .96  # slurred into the next
            else:
                hold = .92
            if length <= .5:
                hold -= self.amount * self.rng.uniform(0, .14)
            out.append((.97 + (hold - .97) * min(1, self.amount * 1.6), joined))
        return out
