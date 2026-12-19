# Builds the double-click app:  pip install pyinstaller pillow  then  pyinstaller desktop.spec
# flake8: noqa

import sys

NAME = "GUASFCU Investment Rec"

analysis = Analysis(
    ["desktop.py"],
    datas=[
        ("web_app/templates", "web_app/templates"),
        ("web_app/static", "web_app/static"),
        ("app/rec_template.xlsx", "app"),
        ("config/gl_accounts.example.json", "config"),  # the example only, never the real map
        ("sample_data/sample_report.pdf", "sample_data"),
        ("sample_data/gl_exports", "sample_data/gl_exports"),
    ],
    excludes=["pytest", "gunicorn"],
)
ICON = "web_app/static/icon.png"

if sys.platform == "win32":  # one .exe file, so there is nothing to unzip
    EXE(PYZ(analysis.pure), analysis.scripts, analysis.binaries, analysis.datas, name=NAME, console=False, icon=ICON)
else:
    exe = EXE(PYZ(analysis.pure), analysis.scripts, exclude_binaries=True, name=NAME, console=False, icon=ICON)
    folder = COLLECT(exe, analysis.binaries, analysis.datas, name=NAME)
    BUNDLE(folder, name=f"{NAME}.app", icon=ICON, bundle_identifier="org.guasfcu.investmentrec")
