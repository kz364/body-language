"""Independent one-way packets. Each complete lateral stroke carries one codeword."""
from functools import reduce
import argparse
import json
import operator
from pathlib import Path
import tempfile

from timing_code import ALPHABET

WIDTH = 15
PARITY = 15
DATA = (3, 5, 6, 7, 9, 10, 11, 12, 13, 14)


def encode(index, value):
    """Shortened extended Hamming (15,10). The high four bits identify the slot."""
    if not 0 <= index < 16 or not 0 <= value < 64:
        raise ValueError("invalid packet")
    bits = [0] * 16
    for k, pos in enumerate(DATA):
        bits[pos] = ((index << 6 | value) >> k) & 1
    for parity in (1, 2, 4, 8):
        bits[parity] = sum(bits[p] for p in DATA if p & parity) % 2
    bits[15] = sum(bits) % 2
    return "".join("SL"[v] for v in bits[1:])


def decode(symbols):
    """Correct one substitution. Reject two, malformed packets and lost alignment."""
    if len(symbols) != WIDTH or set(symbols) - set("SL"):
        return None
    bits = [0] + [int(s == "L") for s in symbols]
    syndrome = reduce(operator.xor, (i for i in range(1, 15) if bits[i]), 0)
    if sum(bits) % 2:
        if syndrome == 15:
            return None
        bits[syndrome or 15] ^= 1
    elif syndrome:
        return None
    n = sum(bits[p] << k for k, p in enumerate(DATA))
    return n >> 6, n & 63


def packets(message):
    if not 1 <= len(message) <= 14 or any(c not in ALPHABET for c in message):
        raise ValueError("packet mode accepts 1–14 letters, digits or spaces")
    values = [ALPHABET.index(c) + 1 for c in message]
    return [encode(i, v) for i, v in enumerate(values)] + [
        encode(PARITY, reduce(operator.xor, values)), encode(len(values), 0)]


class Receiver:
    """Use a fresh receiver per transmission, retaining it across recording breaks."""
    def __init__(self):
        self.slots = {}
        self.rejected = self.corrected = 0
        self.conflict = False

    def feed(self, symbols):
        packet = decode(symbols)
        if packet is None:
            self.rejected += 1
            return
        index, value = packet
        if index != PARITY and (value > len(ALPHABET) or (index == 0 and value == 0)):
            self.rejected += 1
            return
        if index in self.slots and self.slots[index] != value:
            self.conflict = True
        self.slots[index] = value
        self.corrected += int(encode(index, value) != symbols)

    def read(self):
        data = self.slots.copy()
        parity = data.pop(PARITY, None)
        stops = [i for i,v in data.items() if v == 0]
        end = stops[0] if stops else max(data, default=-1) + 1
        conflict = self.conflict or len(stops) > 1 or any(i > end for i in data)
        missing = [i for i in range(end) if i not in data]
        recovered = None
        if stops and not conflict and parity is not None and len(missing) == 1:
            value = reduce(operator.xor, data.values(), parity)
            if 1 <= value <= len(ALPHABET):
                recovered = missing[0]
                data[recovered] = value
        valid = (not conflict and bool(stops) and parity is not None and
                 all(i in data for i in range(end)) and reduce(operator.xor, data.values(), 0) == parity)
        text = "".join(ALPHABET[data[i]-1] if data.get(i) else "?" for i in range(end))
        return dict(text=text, complete=valid, stop=bool(stops), recovered=recovered,
                    corrected=self.corrected, rejected=self.rejected, conflict=conflict)


class Transmission:
    """Sender-only checkpoint. Never persist arm positions or resume motion automatically."""
    def __init__(self, path, message):
        self.path = Path(path)
        self.message = message.upper()
        self.words = packets(self.message)
        self.sent = 0
        if self.path.exists():
            record = json.loads(self.path.read_text())
            if record["version"] != 1 or record["message"] != self.message:
                raise ValueError("different transmission, use a new checkpoint")
            self.sent = record["sent"]
            if type(self.sent) is not int or not 0 <= self.sent <= len(self.words):
                raise ValueError("invalid checkpoint")

    def save(self, sent):
        if sent not in (self.sent, self.sent + 1) or sent > len(self.words):
            raise ValueError("unexpected packet index")
        with tempfile.NamedTemporaryFile("w", dir=self.path.parent, delete=False) as f:
            json.dump(dict(version=1, message=self.message, sent=sent), f)
        Path(f.name).replace(self.path)
        self.sent = sent


def carrier(points):
    """Subdivide an existing straight lateral stroke without changing its shape."""
    x, start = points[0]
    end = points[-1][1]
    if abs(end-start) < 63.5 or any(abs(p[0]-x) > 1e-8 for p in points):
        return None
    if any((b[1]-a[1])*(end-start) < 0 for a,b in zip(points, points[1:])):
        return None
    return [(x, start+(end-start)*i/(WIDTH+1)) for i in range(WIDTH+2)]


if __name__ == "__main__":
    from phone_frame_replay import trains, track

    parser = argparse.ArgumentParser(description="Read only phone tracks for one packet transmission")
    parser.add_argument("tracks", nargs="+", type=Path)
    args = parser.parse_args()
    receiver = Receiver()
    for path in args.tracks:
        for train in trains(track(path), require_lifts=True):
            receiver.feed("".join(event[3] for event in train))
    print(json.dumps(receiver.read()))
