"""Stage the pinned python-build-standalone install_only_stripped archives."""
import hashlib
from pathlib import Path
import subprocess
import sys
import urllib.request

BASE='https://github.com/astral-sh/python-build-standalone/releases/download/20261021/cpython-3.12.15%2B20261021-'
TARGETS={
    'pc-windows-msvc':('x86_64-pc-windows-msvc','aac5d331fc3307343f95928fdbea4583f0d53973d08c7e1d081884fbd229a0e1'),
    'unknown-linux-gnu':('x86_64-unknown-linux-gnu','6d7521138fd33afddc1ccd08abb007d9a2829e38117c2576f9efdc0ec73ce772')
}


def stage(key,directory):
    target,digest=TARGETS[key]
    archive=Path(__file__).resolve().parents[1]/'build'/('python-'+key+'.tar.gz')
    if not archive.is_file():
        urllib.request.urlretrieve(BASE+target+'-install_only_stripped.tar.gz',archive)
    if hashlib.sha256(archive.read_bytes()).hexdigest()!=digest:
        raise ValueError('Python SHA-256 mismatch: '+key)
    directory.mkdir(parents=True)
    subprocess.run(['tar','-xzf',str(archive),'-C',str(directory),'--strip-components=1'],check=True)
    (directory/'SOURCE.txt').write_text(BASE+target+'-install_only_stripped.tar.gz\nSHA256 '+digest+'\n')


if __name__=='__main__':
    stage(sys.argv[1],Path(sys.argv[2]))
