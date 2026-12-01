"""Catalog fields for psxrecomp ports from D:/AI/psxrecomp-scan.json. Import fields(id) or run to print one."""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SCAN = json.load(open("D:/AI/psxrecomp-scan.json", encoding="utf-8"))
SCRIPT = open(os.path.join(HERE, "psxrecomp-setup.cmd"), encoding="utf-8").read()
SPLIT = open(os.path.join(HERE, "psxrecomp-split-cue.py"), encoding="utf-8").read()
# Ports built on a psxrecomp that hashes a CHD file as it is, so it never matches; they get BIN/CUE split by track.
# Ports whose game.toml turns OpenBIOS off though their release lists only OpenBIOS: the retail BIOS they need.
RETAIL_ONLY = {"pro-pinball-timeshock-recomp": "SCPH5552"}
CHD_BLIND = {"dominorecomp", "pro-pinball-timeshock-recomp", "ktdir", "batrecomp", "umjamlamrecomp"}
PACK = {"id": "retroporting-cmake-clang", "name": "RetroPorting compiler pack 1.0.14",
        "url": "https://github.com/RetroPortingToolKit/RetroPorting-Toolchains/releases/download/v1.0.14/cmake-clang-v1-windows-x64.zip",
        "sha256": "28da9742385e7ff875b3d9311e8ed89dbdc84f27b6ecba2bc0d0acc11f6d2b4d", "sizeBytes": 209497009}
LABELS = {"SCPH1001": "SCPH-1001 (USA)", "SCPH5500": "SCPH-5500 (Japan)", "SCPH5501": "SCPH-5501 (USA)",
          "SCPH5552": "SCPH-5552 (Europe)", "SCPH7000": "SCPH-7000 (Japan)"}


def fields(port_id):
    s = SCAN[port_id]
    stems = [RETAIL_ONLY[port_id]] if port_id in RETAIL_ONLY else [b["stem"] for b in s["bios"] if b["stem"].upper().startswith("SCPH")]
    known = {b["stem"]: b for p in SCAN.values() for b in p["bios"]}
    bios = [{"label": LABELS.get(st, st), "sha256": known[st]["sha256"], "sizeBytes": known[st]["size"], "file": f"bios/{st}.BIN"}
            for st in stems]
    build = s["buildDir"] or "build-release"
    blind = port_id in CHD_BLIND
    return {
        "sourceTypes": [".chd", ".cue"] if blind else [".chd", ".cue", ".m3u"],
        **({"sourceFile": "disc/game.cue"} if blind else {}),
        "keepSourceCopy": True,
        "bios": bios,
        "tools": [PACK],
        "defaultFiles": [{"path": "recompbox-setup.cmd", "content": SCRIPT}, {"path": "recompbox-split-cue.py", "content": SPLIT}],
        "setup": {"run": "recompbox-setup.cmd", "args": ["{source}", "{bios}", "{tool:" + PACK["id"] + "}", s["marker"], s["exe"], build],
                  "creates": f"{build}/{s['exe']}.exe", "wrongCopyCode": 10},
        "executable": f"{build}/{s['exe']}.exe",
        # OpenBIOS-only titles ship the BIOS they run on, so the game gets none.
        "launchArgs": ["--no-launcher", "--bios", "{bios}"] if bios else ["--no-launcher"],
        "keep": [f"{build}/memcards", f"{build}/saves", f"{build}/settings.toml", f"{build}/input.ini", f"{build}/keybinds.ini"],
    }


if __name__ == "__main__":
    print(json.dumps(fields(sys.argv[1]), indent=1)[:3000])
