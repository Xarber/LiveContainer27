"""Configure the archived copy only. Do not edit the source or user's settings."""
from pathlib import Path
import plistlib
import sys


def configure(host):
    plist = host / "Info.plist"
    info = plistlib.loads(plist.read_bytes())
    info["ALTAppGroups"] = ["group.com.SideStore.SideStore"]
    schemes = info.setdefault("CFBundleURLTypes", [])
    for name, value in (("sidestoreurlscheme", "sidestore"),
                        ("sidestorebackupurlscheme", "sidestore-com.kdt.livecontainer")):
        if not any(value in entry.get("CFBundleURLSchemes", []) for entry in schemes):
            schemes.append(dict(CFBundleURLName="com.kdt.livecontainer." + name, CFBundleURLSchemes=[value]))
    for key in ("INIntentsSupported", "NSUserActivityTypes"):
        info[key] = list(dict.fromkeys(info.get(key, []) + ["RefreshAllIntent", "ViewAppIntent"]))
    plist.write_bytes(plistlib.dumps(info, fmt=plistlib.FMT_BINARY, sort_keys=False))
    root = host / "Settings.bundle/Root.plist"
    settings = plistlib.loads(root.read_bytes())
    entries = settings["PreferenceSpecifiers"]
    toggle = dict(Key="LCOpenSideStore", Type="PSToggleSwitchSpecifier", Title="Open SideStore", DefaultValue=False)
    entries[:] = [row for row in entries if row.get("Key") != toggle["Key"]] + [toggle]
    root.write_bytes(plistlib.dumps(settings, fmt=plistlib.FMT_BINARY, sort_keys=False))


if __name__ == "__main__":
    configure(Path(sys.argv[1]))
