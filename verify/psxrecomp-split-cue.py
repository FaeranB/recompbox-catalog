"""RecompBox: split a one-file BIN/CUE (what chdman makes from a CHD) into one BIN per track, as Redump lays a disc out.

Older psxrecomp ports check the disc by the digest of the first BINARY file in the cue, which Redump dumps keep as the
data track alone. A track starts at its INDEX 00 (its pregap) when it has one, else at INDEX 01, so the pregap stays
with the track it belongs to. Cues that already name several files, or hold tracks that aren't 2352-byte sectors, are
left alone. The merged BIN is removed once every track is written.

Usage: python recompbox-split-cue.py <disc.cue>
"""
import os
import re
import sys

SECTOR = 2352


def frames(msf):
    m, s, f = (int(x) for x in msf.split(":"))
    return (m * 60 + s) * 75 + f


def msf(n):
    return f"{n // 4500:02d}:{n // 75 % 60:02d}:{n % 75:02d}"


def main(cue):
    folder = os.path.dirname(os.path.abspath(cue))
    lines = open(cue, encoding="utf-8", errors="replace").read().splitlines()
    files = [l for l in lines if l.strip().upper().startswith("FILE ")]
    if len(files) != 1:
        return 0
    name = re.search(r'FILE\s+"([^"]+)"', files[0]) or re.search(r"FILE\s+(\S+)", files[0])
    merged = os.path.join(folder, name.group(1))
    tracks = []
    for line in lines:
        t = line.strip().split()
        if not t:
            continue
        if t[0].upper() == "TRACK":
            if t[2].upper() not in ("MODE2/2352", "MODE1/2352", "AUDIO"):
                return 0
            tracks.append({"number": int(t[1]), "type": t[2], "indexes": [], "extra": []})
        elif t[0].upper() == "INDEX" and tracks:
            tracks[-1]["indexes"].append((int(t[1]), frames(t[2])))
        elif tracks and t[0].upper() != "FILE":
            tracks[-1]["extra"].append(line.strip())
    if len(tracks) < 2 or any(not tr["indexes"] for tr in tracks):
        return 0
    total = os.path.getsize(merged) // SECTOR
    starts = [min(i for _, i in tr["indexes"]) for tr in tracks] + [total]
    stem = os.path.splitext(os.path.basename(cue))[0]
    out = []
    with open(merged, "rb") as source:
        for k, tr in enumerate(tracks):
            part = f"{stem} (Track {tr['number']:02d}).bin"
            source.seek(starts[k] * SECTOR)
            remaining = (starts[k + 1] - starts[k]) * SECTOR
            with open(os.path.join(folder, part), "wb") as target:
                while remaining > 0:
                    chunk = source.read(min(remaining, 1 << 22))
                    if not chunk:
                        raise SystemExit(f"{os.path.basename(merged)} ends early")
                    target.write(chunk)
                    remaining -= len(chunk)
            out.append(f'FILE "{part}" BINARY')
            out.append(f"  TRACK {tr['number']:02d} {tr['type']}")
            out += ["    " + e for e in tr["extra"]]
            out += [f"    INDEX {n:02d} {msf(i - starts[k])}" for n, i in tr["indexes"]]
    with open(cue, "w", encoding="utf-8", newline="\r\n") as f:
        f.write("\n".join(out) + "\n")
    os.remove(merged)
    print(f"split {os.path.basename(cue)} into {len(tracks)} tracks")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
