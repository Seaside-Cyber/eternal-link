"""Build public ZIPs from a clean release checkout."""
import argparse,datetime,hashlib,json,subprocess,zipfile
from pathlib import Path
p = argparse.ArgumentParser()
selection = p.add_mutually_exclusive_group(required=True)
selection.add_argument('--native', type=Path, help='Build both ZIPs with the matching native build')
selection.add_argument('--posix-only', action='store_true', help='Build only the Synchronet and Mystic POSIX ZIP')
p.add_argument('--output', type=Path, required=True)
a = p.parse_args()
root = Path(__file__).resolve().parents[1]
native, out = a.native, a.output
out.mkdir(parents=True, exist_ok=True)
version=(root/'VERSION').read_text().strip();revision=subprocess.check_output(['git','-C',str(root),'rev-parse','HEAD'],text=True).strip()
if subprocess.check_output(['git','-C',str(root),'status','--porcelain','--untracked-files=no'],text=True).strip():raise SystemExit('Refuse dirty tracked release source')
platforms = ('synchronet-door',)
if native is not None:
 build = json.loads((native/'native-build.json').read_text())
 assert build['projectCommit'] == revision and build['clientVersion'] == version
 platforms += ('majorbbs-v10',)
source={str(f.relative_to(root)):hashlib.sha256(f.read_bytes()).hexdigest() for folder in ('hub','doors','adapters','companion') for f in (root/folder).rglob('*') if f.is_file() and f.suffix in {'.py','.cs','.c','.h','.ps1','.vcxproj','.def','.MDF'} and '__pycache__' not in f.parts}
import sys
sys.path.insert(0,str(root/'doors/stdio'));from client_version import VERSION,BUILD
assert VERSION==version
assets=[]
for platform in platforms:
 files={}
 for name in ('README.md','CHANGELOG.md','LICENSE','THIRD-PARTY-NOTICES.md'):files[name]=(root/name).read_bytes()
 for f in (root/'docs').glob('*.md'):files['docs/'+f.name]=f.read_bytes()
 files['UPGRADE-ROLLBACK.md']=(root/'docs/UPGRADE-ROLLBACK.md').read_bytes()
 if platform=='synchronet-door':
  for f in (root/'doors/stdio').glob('*.py'):files['door/'+f.name]=f.read_bytes()
  files['start-mystic.example.sh']=(root/'packaging/door/start-mystic.example.sh').read_bytes();files['board.example.json']=(root/'packaging/door/board.example.json').read_bytes();files['INSTALL.md']=(root/'docs/INSTALL-DOOR.md').read_bytes()
  label='Synchronet / Mystic POSIX chat door';client_build=BUILD
 else:
  for name in ('ELINK.dll','ELINK.MDF','EternalLinkCompanion.exe'):files[name]=(native/name).read_bytes()
  for name in ('Install-EternalLink.ps1','companion.example.json'):files[name]=(root/'packaging/majorbbs'/name).read_bytes()
  files['New-Connection.ps1']=(root/'companion/New-Connection.ps1').read_bytes();files['INSTALL.md']=(root/'docs/INSTALL-MAJORBBS.md').read_bytes()
  label='Native MajorBBS v10 Win32 chat module';client_build=build['clientBuild']
 files['FILE_ID.DIZ']=('\r\n'.join(['ETERNAL LINK v'+version,label,'Cross-BBS rooms, PMs and ANSI profiles.','Unique hub-issued link key required.','MIT source; matching Eternal Link hub.','Seaside Cyber - eternalbbs.com','']) ).encode('ascii')
 artifacts={n:hashlib.sha256(data).hexdigest() for n,data in files.items()}
 files['BUILD-MANIFEST.json']=(json.dumps(dict(version=version,build=client_build,sourceRevision=revision,platform=platform,hubCompatibility=version,protocol='newline JSON hello + line/UI events; additive capabilities',sdkRevision=build['sdkCommit'] if platform=='majorbbs-v10' else None,artifacts=artifacts,sourceSha256=source),indent=2)+'\n').encode()
 target=out/('eternal-link-'+version+'-'+platform+'.zip')
 with zipfile.ZipFile(target,'w',zipfile.ZIP_DEFLATED,compresslevel=9) as z:
  for name,data in sorted(files.items()):
   info=zipfile.ZipInfo(name,(2026,11,28,0,0,0));info.compress_type=zipfile.ZIP_DEFLATED;info.external_attr=0o644<<16;z.writestr(info,data)
 assets.append(target)
(out/'SHA256SUMS').write_text(''.join(hashlib.sha256(f.read_bytes()).hexdigest()+'  '+f.name+'\n' for f in assets))
print((out/'SHA256SUMS').read_text(),end='')
