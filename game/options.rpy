# Minimal placeholder options.rpy for clean Ren'Py 8.3.4 iOS runtime shell build.
define config.name = "Eternum"
define build.name = "Eternum"
define config.version = "0.9.5"
define config.save_directory = "Eternum-1610153667"

init python:
    build.classify('build/**', None)
    build.classify('dist/**', None)
    build.classify('scripts/**', None)
    build.classify('.github/**', None)
    build.classify('.git/**', None)
    build.classify('README.md', None)
    build.classify('ios-icon.png', None)
