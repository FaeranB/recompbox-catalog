"""Arcade ports and cartridge ports whose with/without-ROM check couldn't tell: try recipes and screenshot every run.

usage: python -I batch_shots.py arcade|leftovers [port ids...]
Arcade: the player's MAME romset zip is the whole source (sourceTypes .zip, no ROM hash). Recipes: a zip name the exe
mentions, roms/<set>.zip, <set>.zip beside the exe, --rom <copy>, <copy>. Leftovers: the cartridge recipes again.
Every recipe that installs is run with and without the copy; both runs are screenshot to D:/AI/shot-check/.
Nothing is marked ok here: results list each try, and passes are decided by looking at the screenshots.
Results: D:/AI/arcade-results.json or D:/AI/leftover-results.json (resumable).
"""
import ctypes
import ctypes.wintypes as wt
import fnmatch
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import time
import zipfile

MODE = sys.argv[1]
only = set(sys.argv[2:])
CATALOG = "D:/AI/recompbox-picktest-catalog.json"
TRIAL = "D:/AI/recompbox-trial-catalog.json"
RESULTS = f"D:/AI/{'arcade' if MODE == 'arcade' else 'leftover'}-results.json"
SHOTS = "D:/AI/shot-check"
SHOT_AT = int(os.environ.get("SHOT_AT", "20"))
PLUGIN = r"D:\Source\LaunchBox-Windows-AI5\Tools\SM64EnhancedWindowsBuilder"
CARTS = {"Super Nintendo Entertainment System": [".sfc", ".smc"], "Nintendo Entertainment System": [".nes"],
         "Nintendo Game Boy Advance": [".gba"], "Nintendo Game Boy": [".gb"], "Nintendo Game Boy Color": [".gbc", ".gb"],
         "Sega Genesis": [".md", ".gen", ".bin", ".smd"], "Sega 32X": [".32x"], "Sega Master System": [".sms"],
         "Nintendo Virtual Boy": [".vb"]}

user32 = ctypes.windll.user32
EnumProc = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)


def image_path(pid):
    h = ctypes.windll.kernel32.OpenProcess(0x1000, False, pid)
    if not h:
        return ""
    buf, size = ctypes.create_unicode_buffer(1024), wt.DWORD(1024)
    ok = ctypes.windll.kernel32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size))
    ctypes.windll.kernel32.CloseHandle(h)
    return buf.value if ok else ""


def windows(pid):
    found, paths = [], {}

    def mine(owner):
        if owner == pid:
            return True
        if isinstance(pid, str):
            if owner not in paths:
                paths[owner] = image_path(owner).lower().startswith(pid.lower())
            return paths[owner]
        return False

    def cb(hwnd, _):
        owner = wt.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
        r = wt.RECT()
        if mine(owner.value) and user32.IsWindowVisible(hwnd) and user32.GetWindowRect(hwnd, ctypes.byref(r)):
            name = ctypes.create_unicode_buffer(64)
            user32.GetClassNameW(hwnd, name, 64)
            found.append(((r.right - r.left) * (r.bottom - r.top), hwnd, name.value))
        return True

    user32.EnumWindows(EnumProc(cb), 0)
    return sorted(found, reverse=True)


def snapshot(hwnd, path):
    ps = (f"Add-Type -TypeDefinition 'using System; using System.Runtime.InteropServices; using System.Drawing; public static class S {{ "
          f"[DllImport(\"user32.dll\")] static extern bool GetWindowRect(IntPtr h, out R r); [DllImport(\"user32.dll\")] static extern bool PrintWindow(IntPtr h, IntPtr d, uint f); "
          f"public struct R {{ public int L, T, Ri, B; }} public static void Grab(IntPtr h, string p) {{ R r; GetWindowRect(h, out r); var b = new Bitmap(Math.Max(1, r.Ri - r.L), Math.Max(1, r.B - r.T)); "
          f"using (var g = Graphics.FromImage(b)) {{ var dc = g.GetHdc(); PrintWindow(h, dc, 2); g.ReleaseHdc(dc); }} b.Save(p); }} }}' -ReferencedAssemblies System.Drawing; "
          f"[S]::Grab([IntPtr]{hwnd}, '{path}')")
    subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, timeout=300)


def run(exe, args, shot):
    p = subprocess.Popen(f'"{exe}" {args}', cwd=os.path.dirname(exe))
    time.sleep(SHOT_AT)
    folder = os.path.dirname(os.path.abspath(exe)).split(os.sep + "picktest" + os.sep)[0] + os.sep + "picktest" + os.sep
    wins = windows(folder)
    running = p.poll() is None or bool(wins)
    if wins:
        snapshot(wins[0][1], shot)
    subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True)
    subprocess.run(["powershell", "-NoProfile", "-Command", f"Get-Process | Where-Object {{ $_.Path -like '{folder}*' }} | Stop-Process -Force"],
                   capture_output=True, timeout=120)
    time.sleep(2)
    return running, any(w[2] == "#32770" for w in wins)


def differs(a, b):
    from PIL import Image, ImageChops
    if not (os.path.exists(a) and os.path.exists(b)):
        return os.path.exists(a)
    x, y = Image.open(a).convert("L"), Image.open(b).convert("L")
    if x.size != y.size:
        return True
    hist = ImageChops.difference(x, y).histogram()
    return sum(hist[24:]) > 0.05 * x.size[0] * x.size[1]


def owned_ports():
    rows = {}
    for line in open("D:/AI/owned-ports.txt", encoding="utf-8"):
        m = re.match(r"(\S+) \((\d+), (\w+)\): (.*?) / (.*?) -> \w+ \| (.*)", line.strip())
        if m and m.group(3) == "Untested":
            rows.setdefault(m.group(1), (m.group(4), m.group(6)))
    return rows


def release_zip(port):
    repo = port["repositoryUrl"].replace("https://github.com/", "").strip("/")
    r = subprocess.run(["gh", "api", f"repos/{repo}/releases/tags/{port['releases'][0]['version']}"], capture_output=True, text=True, encoding="utf-8")
    if r.returncode != 0:
        return None
    pattern = port["assets"][0]["pattern"]
    asset = next((a for a in json.loads(r.stdout).get("assets", []) if fnmatch.fnmatch(a["name"], pattern)), None)
    if not asset or not asset["name"].lower().endswith(".zip") or asset["size"] > 400 * 1024 * 1024:
        return None
    return zipfile.ZipFile(io.BytesIO(subprocess.run(["curl", "-sL", asset["browser_download_url"]], capture_output=True, timeout=600).stdout))


def exe_strings(z):
    exes = sorted((i for i in z.infolist() if i.filename.lower().endswith(".exe")), key=lambda i: -i.file_size)
    if not exes:
        return [], ""
    names = [i.filename for i in z.infolist() if not i.is_dir()]
    top = {n.split("/")[0] for n in names}
    exe = exes[0].filename
    if len(top) == 1 and "/" in exe:
        exe = exe.split("/", 1)[1]
    return [s.decode() for s in re.findall(rb"[ -~]{3,160}", z.read(exes[0]))], os.path.dirname(exe)


def arcade_recipes(z, rom):
    strings, exe_dir = exe_strings(z)
    setname = os.path.basename(rom)
    prefix = exe_dir + "/" if exe_dir else ""
    out, seen = [], set()

    def add(name, fields, source=rom):
        key = json.dumps(fields, sort_keys=True)
        if key not in seen:
            seen.add(key)
            out.append((name, dict(fields, sourceTypes=[".zip"]), source))

    for s in strings:
        for m in re.finditer(r"([A-Za-z0-9_\-./]+\.zip)\b", s):
            n = m.group(1).lstrip("./")
            if 4 < len(n) < 60 and "%" not in n:
                sibling = os.path.join(os.path.dirname(rom), os.path.basename(n))
                add("named:" + n, {"sourceFile": prefix + n}, sibling if os.path.exists(sibling) else rom)
    add("roms-folder", {"sourceFile": prefix + "roms/" + setname})
    add("beside-exe", {"sourceFile": prefix + setname})
    if any(re.search(r"(^|\s)--rom([\s=]|$)", s) for s in strings):
        parent = os.path.join(os.path.dirname(rom), os.path.splitext(setname)[0][:-1] + ".zip")
        if os.path.exists(parent):
            out.insert(0, ("romflag-parent", {"launchArgs": ["--rom", "{source}"], "sourceTypes": [".zip"]}, parent))
        add("romflag", {"launchArgs": ["--rom", "{source}"]})
    add("plain", {"launchArgs": ["{source}"]})
    return out[:5]


def cart_recipes(z, exts, rom):
    strings, _ = exe_strings(z)
    if rom.lower().endswith(".zip"):
        with zipfile.ZipFile(rom) as zr:
            entry = max(zr.infolist(), key=lambda e: e.file_size)
            name, raw = entry.filename, zr.read(entry)
    else:
        name, raw = os.path.basename(rom), open(rom, "rb").read()
    if name.lower().endswith((".sfc", ".smc")) and len(raw) % 1024 == 512:
        raw = raw[512:]
    roms = [{"label": "US", "sha1": hashlib.sha1(raw).hexdigest(), "sizeBytes": len(raw)}]
    names = []
    for s in strings:
        for m in re.finditer(r"([A-Za-z0-9_\-.]+(" + "|".join(re.escape(e) for e in exts) + r"))\b", s):
            n = m.group(1).lstrip("./")
            if n and n.lower() not in (e.lstrip(".") for e in exts) and not n.startswith(".") and n not in names and len(n) < 40:
                names.append(n)
    out = [("named:" + n, {"roms": roms, "romFile": n}, rom) for n in names[:3]]
    if any("--rom" in s for s in strings):
        out.append(("romflag", {"roms": roms, "romFile": "rom" + exts[0], "launchArgs": ["--rom", "{rom}"]}, rom))
    out.append(("plain", {"roms": roms, "romFile": "rom" + exts[0], "launchArgs": ["{rom}"]}, rom))
    return out


def install(port_id, rom, target):
    env = dict(os.environ, RECOMPBOX_PICK=port_id, RECOMPBOX_PICK_SOURCE=rom, RECOMPBOX_PICK_CATALOG=TRIAL, RECOMPBOX_PICK_DIR=target)
    r = subprocess.run(["dotnet", "test", r"tests\SM64EnhancedWindowsBuilder.Tests", "-c", "Release", "--no-build", "--filter",
                        "InstallsPickFromGameCopyWhenAsked"], cwd=PLUGIN, env=env, capture_output=True, text=True, encoding="utf-8",
                       errors="replace", timeout=900)
    if "Passed!" in r.stdout:
        return None
    i = r.stdout.find("Error Message:")
    return r.stdout[i + 14:i + 220].strip().replace("\n", " ") if i >= 0 else "install failed"


def main_exe(target):
    exes = sorted((os.path.join(dp, f) for dp, _, fs in os.walk(target) for f in fs if f.lower().endswith(".exe")), key=lambda p: -os.path.getsize(p))
    return exes[0] if exes else None


if MODE == "arcade":
    todo = {k: v for k, v in owned_ports().items() if v[0] == "Arcade"}
else:
    carts = json.load(open("D:/AI/cart-results.json", encoding="utf-8"))
    todo = {k: v for k, v in owned_ports().items() if k in carts and not carts[k]["ok"]
            and all("withRom=True withoutRom=True" in p for p in carts[k]["why"].split(" ; "))}
results = json.load(open(RESULTS, encoding="utf-8")) if os.path.exists(RESULTS) else {}
base = json.load(open(CATALOG, encoding="utf-8"))
ports = {p["id"]: p for p in base["ports"]}
os.makedirs(SHOTS, exist_ok=True)
for port_id, (platform, rom) in todo.items():
    if port_id in results or (only and port_id not in only) or port_id not in ports or not ports[port_id].get("releases"):
        continue
    port = ports[port_id]
    try:
        z = release_zip(port)
        recipes = None if z is None else arcade_recipes(z, rom) if MODE == "arcade" else cart_recipes(z, CARTS[platform], rom)
    except Exception as e:  # noqa: BLE001 - record and continue
        results[port_id] = {"ok": False, "why": f"error {e}", "tries": []}
        continue
    if recipes is None:
        results[port_id] = {"ok": False, "why": "no zip release", "tries": []}
        print(port_id, "FAIL no zip release", flush=True)
        continue
    tries = []
    for recipe, fields, source in recipes:
        trial_port = dict(port, **fields)
        json.dump(dict(base, ports=[trial_port if p["id"] == port_id else p for p in base["ports"]]), open(TRIAL, "w", encoding="utf-8"))
        target = os.path.join(r"D:\AI\picktest", "trial-" + port_id)
        shutil.rmtree(target, ignore_errors=True)
        tag = re.sub(r"[^A-Za-z0-9_.-]", "_", recipe)
        entry = {"recipe": recipe, "fields": fields, "source": source}
        try:
            why = install(port_id, source, target)
            if why is None:
                exe = main_exe(target)
                marker = json.load(open(os.path.join(target, "recompbox-port.json"), encoding="utf-8"))
                args = marker.get("arguments", "")
                rel = os.path.relpath(exe, target).replace("\\", "/")
                if "/" in rel:
                    fields["executable"] = rel
                shot_with, shot_without = (os.path.join(SHOTS, f"{port_id}-{tag}-{w}.png") for w in ("with", "without"))
                copy = os.path.join(target, (fields.get("romFile") or fields.get("sourceFile") or "disc/" + os.path.basename(source)).replace("/", os.sep))
                aside = os.path.join(target, "..", "aside-" + port_id)
                shutil.move(copy, aside)
                without_run, without_box = run(exe, args, shot_without)
                shutil.move(aside, copy)
                with_run, with_box = run(exe, args, shot_with)
                entry.update({"with": with_run and not with_box, "without": without_run and not without_box,
                              "shots": [p for p in (shot_with, shot_without) if os.path.exists(p)]})
                entry["differs"] = entry["with"] and differs(shot_with, shot_without)
                why = f"with={entry['with']} without={entry['without']} differs={entry['differs']}"
        except subprocess.TimeoutExpired:
            why = "timed out"
        except OSError as e:
            why = f"error {e}"
        entry["why"] = why
        shutil.rmtree(target, ignore_errors=True)
        tries.append(entry)
        print(port_id, recipe, why, flush=True)
        if entry.get("differs"):
            break
    results[port_id] = {"ok": False, "why": " ; ".join(f"{t['recipe']}: {t['why']}" for t in tries), "tries": tries}
    json.dump(results, open(RESULTS, "w", encoding="utf-8"), indent=1)
print("done", len(results))
