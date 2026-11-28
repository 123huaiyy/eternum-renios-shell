#!/usr/bin/env python

# This file is part of Ren'Py. The license below applies to Ren'Py only.
# Games and other projects that use Ren'Py may use a different license.
#
# Customized for Eternum iOS port: adds iOS NSDocumentDirectory/game searchpath
# support so external archive.rpa data packs can be placed via the iOS Files app.

from __future__ import print_function, absolute_import

import os
import sys
import warnings


def _ios_documents_dir():
    """Return the iOS app sandbox Documents directory path via pyobjus."""
    from pyobjus import autoclass # type: ignore
    from pyobjus.objc_py_types import enum # type: ignore

    NSSearchPathDirectory = enum("NSSearchPathDirectory", NSDocumentDirectory=9)
    NSSearchPathDomainMask = enum("NSSearchPathDomainMask", NSUserDomainMask=1)

    NSFileManager = autoclass('NSFileManager')
    manager = NSFileManager.defaultManager()
    url = manager.URLsForDirectory_inDomains_(
        NSSearchPathDirectory.NSDocumentDirectory,
        NSSearchPathDomainMask.NSUserDomainMask,
        ).lastObject()

    # url.path seems to change type based on iOS version, for some reason.
    try:
        rv = url.path().UTF8String()
    except Exception:
        rv = url.path.UTF8String()

    if isinstance(rv, bytes):
        rv = rv.decode("utf-8")

    return rv


def path_to_gamedir(basedir, name):
    """
    Returns the absolute path to the directory containing the game
    scripts and assets. (This becomes config.gamedir.)
    """

    candidates = [ name ]
    game_name = name

    while game_name:
        prefix = game_name[0]
        game_name = game_name[1:]

        if prefix == ' ' or prefix == '_':
            candidates.append(game_name)

    candidates.extend([ 'game', 'data', 'launcher/game' ])

    for i in candidates:
        if i == "renpy":
            continue

        gamedir = os.path.join(basedir, i)

        if os.path.isdir(gamedir):
            break
    else:
        gamedir = basedir

    return gamedir


def path_to_common(renpy_base):
    """
    Returns the absolute path to the Ren'Py common directory.
    """
    path = renpy_base + "/renpy/common"

    if os.path.isdir(path):
        return path
    return None


def path_to_saves(gamedir, save_directory=None): # type: (str, str|None) -> str
    """
    Returns absolute path to the directory where save files will be placed.
    """

    import renpy # @UnresolvedImport

    if save_directory is None:
        save_directory = renpy.config.save_directory
        save_directory = renpy.exports.fsencode(save_directory) # type: ignore

    def test_writable(d):
        try:
            fn = os.path.join(d, "test.txt")
            open(fn, "w").close()
            open(fn, "r").close()
            os.unlink(fn)
            return True
        except Exception:
            return False

    if renpy.android:
        paths = [
            os.path.join(os.environ["ANDROID_OLD_PUBLIC"], "game/saves"),
            os.path.join(os.environ["ANDROID_PRIVATE"], "saves"),
            os.path.join(os.environ["ANDROID_PUBLIC"], "saves"),
            ]

        for rv in paths:
            if os.path.isdir(rv) and test_writable(rv):
                break
        else:
            rv = paths[-1]

        print("Saving to", rv)
        return rv

    if renpy.ios:
        rv = _ios_documents_dir()
        print("Saving to", rv)
        return rv

    if not save_directory:
        return os.path.join(gamedir, "saves")

    if "RENPY_PATH_TO_SAVES" in os.environ:
        return os.environ["RENPY_PATH_TO_SAVES"] + "/" + save_directory

    path = renpy.config.renpy_base

    while True:
        if os.path.isdir(path + "/Ren'Py Data"):
            return path + "/Ren'Py Data/" + save_directory

        newpath = os.path.dirname(path)
        if path == newpath:
            break
        path = newpath

    if renpy.macintosh:
        rv = "~/Library/RenPy/" + save_directory
        return os.path.expanduser(rv)

    elif renpy.windows:
        if 'APPDATA' in os.environ:
            return os.environ['APPDATA'] + "/RenPy/" + save_directory
        else:
            rv = "~/RenPy/" + renpy.config.save_directory # type: ignore
            return os.path.expanduser(rv)

    else:
        rv = "~/.renpy/" + save_directory
        return os.path.expanduser(rv)


def path_to_renpy_base():
    """
    Returns the absolute path to the Ren'Py base directory.
    """

    renpy_base = os.path.dirname(os.path.abspath(__file__))
    renpy_base = os.path.abspath(renpy_base)

    return renpy_base


def path_to_logdir(basedir):
    """
    Returns the absolute path to the log directory.
    """

    import renpy # @UnresolvedImport

    if renpy.android:
        return os.environ['ANDROID_PUBLIC']

    return basedir


def predefined_searchpath(commondir):
    import renpy # @UnresolvedImport

    searchpath = [ renpy.config.gamedir ]

    if renpy.android:
        if "ANDROID_PUBLIC" in os.environ:
            android_game = os.path.join(os.environ["ANDROID_PUBLIC"], "game")

            if os.path.exists(android_game):
                searchpath.insert(0, android_game)

        packs = [
            "ANDROID_PACK_FF1", "ANDROID_PACK_FF2",
            "ANDROID_PACK_FF3", "ANDROID_PACK_FF4",
        ]

        for i in packs:
            if i not in os.environ:
                continue

            assets = os.environ[i]

            for i in [ "renpy/common", "game" ]:
                dn = os.path.join(assets, i)
                if os.path.isdir(dn):
                    searchpath.append(dn)

    elif renpy.ios:
        docs_dir = _ios_documents_dir()
        ios_game = os.path.join(docs_dir, "game")

        try:
            os.makedirs(ios_game, exist_ok=True)
        except Exception as e:
            print("iOS game dir creation warning:", e)

        # Support archive.rpa placed directly in Documents/ (Files app root)
        # by atomically moving it into Documents/game/ on APFS.
        if os.path.isdir(docs_dir):
            try:
                for fn in sorted(os.listdir(docs_dir)):
                    if fn.lower().endswith(".rpa"):
                        src = os.path.join(docs_dir, fn)
                        dst = os.path.join(ios_game, fn)
                        if os.path.isfile(src) and not os.path.exists(dst):
                            os.replace(src, dst)
            except Exception as e:
                print("iOS RPA relocate warning:", e)

        if os.path.isdir(ios_game):
            searchpath.insert(0, ios_game)

        try:
            if os.path.isdir(docs_dir) and any(fn.lower().endswith(".rpa") for fn in os.listdir(docs_dir)):
                searchpath.append(docs_dir)
        except Exception:
            pass

    else:
        if "RENPY_SEARCHPATH" in os.environ:
            searchpath.extend(os.environ["RENPY_SEARCHPATH"].split("::"))

    if commondir and os.path.isdir(commondir):
        searchpath.append(commondir)

    if renpy.android or renpy.ios:
        print("Mobile search paths:", " ".join(searchpath))

    return searchpath


##############################################################################


android = ("ANDROID_PRIVATE" in os.environ)


def main():

    renpy_base = path_to_renpy_base()

    sys.path.append(renpy_base)

    warnings.simplefilter("ignore", DeprecationWarning)

    try:
        import renpy.bootstrap
    except ImportError:
        print("Could not import renpy.bootstrap. Please ensure you decompressed Ren'Py", file=sys.stderr)
        print("correctly, preserving the directory structure.", file=sys.stderr)
        raise

    renpy.__main__ = sys.modules[__name__] # type: ignore

    renpy.bootstrap.bootstrap(renpy_base)


if __name__ == "__main__":
    main()
