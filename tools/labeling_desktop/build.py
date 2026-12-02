"""Build the console-free Windows executable from an isolated build environment."""
from pathlib import Path
import subprocess
import sys
import argparse
import os

ROOT=Path(__file__).resolve().parents[2]
parser=argparse.ArgumentParser();parser.add_argument('--distpath',type=Path,default=ROOT);args=parser.parse_args()
build_command=[sys.executable,'-m','PyInstaller','--noconfirm','--clean','--onefile','--windowed',
    '--name','LabelingStudio','--distpath',str(args.distpath.resolve()),'--workpath',str(ROOT/'tmp/desktop-pyinstaller'),
    '--specpath',str(ROOT/'tmp'),'--exclude-module','PySide6.QtWebEngineCore','--exclude-module','PySide6.QtWebEngineWidgets',
    '--add-data',str(ROOT/'tools/labeling_desktop/licenses')+';licenses',
    '--exclude-module','PySide6.QtPdf','--exclude-module','PySide6.QtQml',
    '--paths',str(ROOT/'tools/labeling_desktop')]
# Conda keeps Python's SSL/stdlib DLLs outside DLLs/. Include them so the
# executable does not depend on the build machine's PATH (notably for HTTPS).
runtime_bin=Path(sys.base_prefix)/'Library/bin'
build_env=os.environ.copy()
if runtime_bin.is_dir():
    build_env['PATH']=str(runtime_bin)+os.pathsep+build_env.get('PATH','')
    for name in ('libssl-3-x64.dll','libcrypto-3-x64.dll','libexpat.dll','liblzma.dll','libbz2.dll','ffi-8.dll'):
        library=runtime_bin/name
        if library.is_file():build_command+=['--add-binary',str(library)+';.']
subprocess.run(build_command+[str(ROOT/'tools/labeling_desktop/app.py')],cwd=ROOT,env=build_env,check=True)
