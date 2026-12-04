"""Single-owner local workspace lease. OS releases the lock on process death.
Not a network-filesystem or malicious-user security boundary. Never unlink lock file.
"""
from pathlib import Path
import os

class WorkspaceBusy(ValueError): pass

class WorkspaceLease:
    def __init__(self, root, mode):
        root=Path(root)
        self.fd=None
        f=open(root/'.nexus-owner.lock','a+b',buffering=0)
        try:
            if os.fstat(f.fileno()).st_size==0: f.write(b'\0')
            f.seek(0)
            try:
                if os.name=='nt':
                    import msvcrt
                    msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
                else:
                    import fcntl
                    fcntl.flock(f.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
            except OSError as exc: raise WorkspaceBusy('Workspace is already open. Close its other Nexus instance.') from exc
            self.fd=f
            marker=root/'.nexus-mode'
            if marker.exists():
                if marker.read_text(encoding='ascii').strip()!=mode:raise ValueError('Workspace mode mismatch; choose a separate workspace.')
            else:
                # Older fixture/native workspaces had no marker. Never mix their modes.
                if mode=='fixture' and (root/'studio.rl').exists():raise ValueError('Native workspace cannot be opened as fixture.')
                if mode=='relate' and (root/'history.sqlite').exists():raise ValueError('Fixture workspace cannot be opened as native.')
                with marker.open('x',encoding='ascii') as m:m.write(mode+'\n')
        except BaseException:
            f.close();self.fd=None;raise
    def close(self):
        if self.fd is not None:
            self.fd.close();self.fd=None
