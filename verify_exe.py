from pathlib import Path
import subprocess
import hashlib
import sys

def verify():
    exe=Path(__file__).resolve().parent/'dist'/'CleanDesk.exe'
    result=exe.with_name('SHA256.txt')
    result.unlink(missing_ok=True)
    subprocess.run([str(exe),'--self-test'],check=True,timeout=90)
    result.write_text(hashlib.sha256(exe.read_bytes()).hexdigest()+'  CleanDesk.exe\n',encoding='ascii')
    print('EXE self-test passed.')

if __name__=='__main__':
    try:
        verify()
    except Exception as error:
        sys.exit(f'EXE verification failed: {error}')
