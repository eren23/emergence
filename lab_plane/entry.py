"""Protect the adapter process before running a pod step."""
import ctypes
import sys

PR_SET_DUMPABLE = 4

if __name__ == '__main__':
    sys.path[:0] = ['/app', '/app/sdk/python']
    sys.path.append('/app/modules')  # The module of a MODULE:FUNCTION arrangement. It comes last, so it shadows no module of the lab.
    if ctypes.CDLL(None, use_errno=True).prctl(PR_SET_DUMPABLE, 0, 0, 0, 0) != 0:
        raise OSError(ctypes.get_errno(), 'PR_SET_DUMPABLE failed')
    from lab_plane.adapter import main

    main()
