"""Install a verified batch in a disposable clean checkout, never the user's working tree."""
import json
import os
from pathlib import Path
import subprocess
import sys
from feed import REGIONS, validate
from source import check
from sync import MANIFEST, ROOT, digest


def batch(folder):
    manifest=json.loads((folder/MANIFEST).read_text())
    files=[MANIFEST]
    docs={}
    for r in REGIONS:
        date=manifest['regions'][r]['validFrom']
        import datetime
        check(datetime.date.fromisoformat(date).isoformat()==date,'Bad date')
        name=f'flyer-{r}-current.json'
        dated=f'flyer-{r}-{date}.json'
        check((folder/name).read_bytes()==(folder/dated).read_bytes(),'Dated copy differs')
        docs[r]=json.loads((folder/name).read_text())
        validate(docs[r],r)
        files.extend([name,dated])
    check(digest(docs)==manifest['feeds'],'Staging digest mismatch')
    return files


if __name__=='__main__':
    folder=Path(sys.argv[1])
    files=batch(folder)
    check(os.environ.get('GITHUB_ACTIONS')=='true' and os.environ.get('GITHUB_REF')=='refs/heads/main',
          'Publication requires a main workflow checkout')
    check(not subprocess.check_output(['git','status','--porcelain'],cwd=ROOT),'Checkout changed')
    for name in files:
        dest=ROOT/name
        temp=dest.with_suffix('.tmp')
        with temp.open('xb') as stream:
            stream.write((folder/name).read_bytes())
        os.replace(temp,dest)
    subprocess.run(['git','add','--',*files],cwd=ROOT,check=True)
