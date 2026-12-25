"""Portable source bundle, without personal files, credentials or model caches."""
from pathlib import Path
from zipfile import ZipFile,ZIP_DEFLATED

root=Path(__file__).resolve().parents[1]
files=[root/name for name in ("README.md","LICENSE","NOTICE.md","requirements.txt",
                             "setup.bat","start.bat","start.ps1")]
for group in ("src/blendvoice/**/*.py","src/freefall/**/*.py","helper/*.py","skills/**/*.md",
              "scripts/install_*.py","tests/test_blendvoice.py","tests/test_scene_builder.py"):
    files.extend(root.glob(group))
dest=root/"dist/BlendVoice-Windows-Setup.zip"
dest.parent.mkdir(exist_ok=True)
with ZipFile(dest,"w",ZIP_DEFLATED) as bundle:
    for file in sorted(set(files)):
        if file.is_file():
            bundle.write(file,Path("BlendVoice")/file.relative_to(root))
with ZipFile(dest) as bundle:
    assert bundle.testzip() is None
    print(dest,len(bundle.namelist()),"files")
