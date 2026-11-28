#!/usr/bin/env python3
"""
Post-process the Ren'Py generated Xcode project (renios) for Eternum iOS:
1. Inject custom base/main.py so iOS Documents/game/archive.rpa is loaded.
2. Enable iOS Files app sharing (UIFileSharingEnabled + LSSupportsOpeningDocumentsInPlace)
   and set display name, landscape orientations, and encryption flag in Info.plist.
3. Update Bundle ID, minimum iOS deployment target, and optional Team ID in project.pbxproj.
"""

from __future__ import annotations

import argparse
import os
import plistlib
import re
import glob


def patch_main_py(project_root: str, xcode_dir: str) -> None:
    src = os.path.join(project_root, "Eternum.py")
    dst = os.path.join(xcode_dir, "base", "main.py")
    if not os.path.isfile(src):
        raise FileNotFoundError(f"Missing custom entrypoint: {src}")
    if not os.path.isdir(os.path.dirname(dst)):
        raise FileNotFoundError(f"Missing Xcode base directory: {os.path.dirname(dst)}")

    with open(src, "r", encoding="utf-8") as f:
        lines = [line for line in f if not line.startswith("#!")]
    with open(dst, "w", encoding="utf-8", newline="\n") as f:
        f.writelines(lines)
    print(f"[patch_xcode] Updated {dst}")


def patch_info_plist(xcode_dir: str, display_name: str, version: str) -> None:
    candidates = [
        os.path.join(xcode_dir, "Info.plist"),
    ] + glob.glob(os.path.join(xcode_dir, "*", "Info.plist"))

    plist_path = next((p for p in candidates if os.path.isfile(p)), None)
    if not plist_path:
        raise FileNotFoundError(f"Could not locate Info.plist under {xcode_dir}")

    with open(plist_path, "rb") as f:
        plist = plistlib.load(f)

    plist["CFBundleDisplayName"] = display_name
    plist["CFBundleName"] = display_name
    plist["CFBundleShortVersionString"] = version
    plist["UIFileSharingEnabled"] = True
    plist["LSSupportsOpeningDocumentsInPlace"] = True
    plist["UIRequiresFullScreen"] = True
    plist["UIStatusBarHidden"] = True
    plist.pop("UIViewControllerBasedStatusBarAppearance", None)
    plist["ITSAppUsesNonExemptEncryption"] = False
    plist["UIApplicationSupportsIndirectInputEvents"] = True
    plist["UIApplicationSceneManifest"] = {
        "UIApplicationSupportsMultipleScenes": False,
        "UISceneConfigurations": {
            "UIWindowSceneSessionRoleApplication": [
                {
                    "UISceneConfigurationName": "SDLSceneConfiguration",
                    "UISceneDelegateClassName": "SDLUIKitSceneDelegate",
                },
            ],
        },
    }
    plist["UISupportedInterfaceOrientations"] = [
        "UIInterfaceOrientationLandscapeRight",
        "UIInterfaceOrientationLandscapeLeft",
    ]
    plist["UISupportedInterfaceOrientations~ipad"] = [
        "UIInterfaceOrientationLandscapeRight",
        "UIInterfaceOrientationLandscapeLeft",
    ]

    with open(plist_path, "wb") as f:
        plistlib.dump(plist, f)
    print(f"[patch_xcode] Patched {plist_path}")


def patch_pbxproj(xcode_dir: str, bundle_id: str, min_ios: str, team_id: str | None) -> None:
    pbx_matches = glob.glob(os.path.join(xcode_dir, "*.xcodeproj", "project.pbxproj"))
    if not pbx_matches:
        raise FileNotFoundError(f"Could not locate project.pbxproj under {xcode_dir}")

    pbx_path = pbx_matches[0]
    with open(pbx_path, "r", encoding="utf-8") as f:
        text = f.read()

    # Replace renios default bundle ID (e.g. com.domain.Eternum)
    text = re.sub(
        r'PRODUCT_BUNDLE_IDENTIFIER\s*=\s*"?[^";\n]+"?;',
        f'PRODUCT_BUNDLE_IDENTIFIER = "{bundle_id}";',
        text,
    )

    # Bump deployment target so modern Xcode (15/16) builds cleanly without legacy target errors
    def _bump_target(match: re.Match) -> str:
        cur = match.group(1)
        try:
            if tuple(int(x) for x in cur.split(".")) < tuple(int(x) for x in min_ios.split(".")):
                return f"IPHONEOS_DEPLOYMENT_TARGET = {min_ios};"
        except ValueError:
            pass
        return match.group(0)

    text = re.sub(r"IPHONEOS_DEPLOYMENT_TARGET\s*=\s*([0-9.]+)\s*;", _bump_target, text)

    if team_id:
        text = re.sub(
            r'DEVELOPMENT_TEAM\s*=\s*"?[^";\n]*"?;',
            f'DEVELOPMENT_TEAM = "{team_id}";',
            text,
        )
        text = text.replace("TEAMID", team_id)

    with open(pbx_path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    print(f"[patch_xcode] Patched {pbx_path} (bundle_id={bundle_id}, min_ios>={min_ios})")


def main() -> None:
    parser = argparse.ArgumentParser(description="Patch Ren'Py generated Xcode project for Eternum iOS")
    parser.add_argument("--project-root", required=True, help="Path to Eternum iOS project root")
    parser.add_argument("--xcode-dir", required=True, help="Path to generated Xcode project directory")
    parser.add_argument("--display-name", default="永恒世界", help="iOS Home Screen app name")
    parser.add_argument("--bundle-id", default="com.caribdis.eternum", help="iOS bundle identifier")
    parser.add_argument("--version", default="0.9.5", help="CFBundleShortVersionString")
    parser.add_argument("--min-ios", default="15.0", help="Minimum IPHONEOS_DEPLOYMENT_TARGET")
    parser.add_argument("--team-id", default=None, help="Optional Apple Developer Team ID")
    args = parser.parse_args()

    patch_main_py(args.project_root, args.xcode_dir)
    patch_info_plist(args.xcode_dir, args.display_name, args.version)
    patch_pbxproj(args.xcode_dir, args.bundle_id, args.min_ios, args.team_id)


if __name__ == "__main__":
    main()
