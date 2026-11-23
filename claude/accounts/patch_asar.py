#!/usr/bin/env python3
"""Make an account app share the main app's chats.

Claude shows a chat under "No folder" only when its cwd is inside
<own profile>/scratch-workspaces. Main's no-folder chats live in
~/Library/Application Support/Claude/scratch-workspaces, so the other apps
listed them as separate folders. This patch points the copy's scratch folder
at main's, so all apps show the same "No folder" list.

With a second argument, the copy also keeps its Code-tab chat records in that
folder (the main app's claude-code-sessions/<account>/<org>). Claude 5.11+
refuses a symlinked chat folder (O_NOFOLLOW), so share.sh's symlinks no longer work.

With --api (the "Claude API" app, third-party mode), the copy also stops writing its
profile-origin marker: with a shared chat folder it would land in the main app's
account folder, where the main app's profile import reads it.

Usage: patch_asar.py "/Applications/Claude Account 2.app" [shared chat folder] [--api]   (then re-sign the app)
Patches Resources/app.asar, Info.plist ElectronAsarIntegrity and the integrity digest
embedded in Electron Framework (Electron 45+). Safe to re-run.
"""
import hashlib, json, plistlib, struct, sys

SCRATCH = (b'function UX(){return(0,n.join)(u.app.getPath("userData"),Waa)}',
           b'function UX(){return(0,n.join)(u.app.getPath("home"),"Library/Application Support/Claude",Waa)}')
STORE_OLD = (b'getStorageDir(){return!this.currentAccountId||!this.currentOrgId?null:'
             b'(0,Z.join)(this.userDataPath,this.baseDir,this.currentAccountId,this.currentOrgId)}')
STORE_MARK = b'this.baseDir==="claude-code-sessions"?'
ORIGIN = (b'function h(e){if(!t.GOt(e))return;let n={mode:t.$tt()?"hybrid":"local"',
          b'function h(e){return;if(!t.GOt(e))return;let n={mode:t.$tt()?"hybrid":"local"')


def store_patch(folder):
    new = STORE_OLD.replace(b'null:(0,Z.join)', b'null:' + STORE_MARK + json.dumps(folder).encode() + b':(0,Z.join)')
    return STORE_OLD, new, STORE_MARK


def walk(node):
    for entry in node["files"].values():
        if "files" in entry:
            yield from walk(entry)
        else:
            yield entry


def main(app, shared=None, api=None):
    patch(app, *SCRATCH, SCRATCH[1])
    if shared:
        patch(app, *store_patch(shared))
    if api == "--api":
        patch(app, *ORIGIN, ORIGIN[1])


def patch(app, OLD, NEW, done):
    asar = f"{app}/Contents/Resources/app.asar"
    raw = open(asar, "rb").read()
    _, pickle_size, _, header_len = struct.unpack("<4I", raw[:16])
    header = json.loads(raw[16:16 + header_len])
    data = raw[8 + pickle_size:]

    target = None
    for entry in walk(header):
        if "unpacked" in entry or not entry.get("size"):
            continue
        start = int(entry["offset"])
        content = data[start:start + entry["size"]]
        if done in content:
            print("already patched:", OLD[:40].decode()); return
        if OLD in content:
            if target or content.count(OLD) != 1:
                sys.exit("patch target not unique; app version changed, update patch_asar.py")
            target = (entry, start, content)
    if not target:
        sys.exit("patch target not found; app version changed, update patch_asar.py")

    entry, start, content = target
    patched = content.replace(OLD, NEW)
    delta = len(patched) - len(content)
    for other in walk(header):
        if "unpacked" not in other and "offset" in other and int(other["offset"]) > start:
            other["offset"] = str(int(other["offset"]) + delta)
    entry["size"] = len(patched)
    block = entry["integrity"]["blockSize"]
    entry["integrity"]["hash"] = hashlib.sha256(patched).hexdigest()
    entry["integrity"]["blocks"] = [hashlib.sha256(patched[i:i + block]).hexdigest()
                                    for i in range(0, len(patched), block)]
    data = data[:start] + patched + data[start + len(content):]

    header_bytes = json.dumps(header, separators=(",", ":")).encode()
    padded = header_bytes + b"\0" * (-len(header_bytes) % 4)
    pickle = struct.pack("<2I", 4 + len(padded), len(header_bytes)) + padded
    with open(asar, "wb") as out:
        out.write(struct.pack("<2I", 4, len(pickle)) + pickle + data)

    plist_path = f"{app}/Contents/Info.plist"
    with open(plist_path, "rb") as f:
        plist = plistlib.load(f)
    plist["ElectronAsarIntegrity"]["Resources/app.asar"]["hash"] = hashlib.sha256(header_bytes).hexdigest()
    with open(plist_path, "wb") as f:
        plistlib.dump(plist, f)
    update_framework_digest(app, plist["ElectronAsarIntegrity"])
    print("patched", asar)


SENTINEL = b"AGbevlPCksUGKNL8TSn7wGmJEuJsXb2A"


def update_framework_digest(app, integrity):
    # Electron 45+ embeds a SHA-256 of the ElectronAsarIntegrity dict in the framework
    # (section __asar_integrity: sentinel[32] used[1] version[1] digest[32]); keep it in sync.
    framework = f"{app}/Contents/Frameworks/Electron Framework.framework/Electron Framework"
    with open(framework, "r+b") as f:
        data = f.read()
        if data.count(SENTINEL) != 1:
            sys.exit("integrity slot not found once in Electron Framework; update patch_asar.py")
        at = data.find(SENTINEL)
        if data[at + 32] == 0:
            return  # validation off in this build
        digest = hashlib.sha256()
        for key in sorted(integrity):  # ASCII keys: same order as Electron's NSLiteralSearch sort
            for part in (key, integrity[key]["algorithm"], integrity[key]["hash"]):
                digest.update(part.encode())
        f.seek(at + 34)
        f.write(digest.digest())


if __name__ == "__main__":
    main(*sys.argv[1:4])
