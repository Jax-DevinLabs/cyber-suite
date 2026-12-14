import sys
sys.path.insert(0, '/')
buf = None
try:
    import core.display as D
    buf = D.MIRROR
except Exception as e:
    print('ERR', repr(e))
if buf is None:
    print('NO_SNAPSHOT')
else:
    f = open('/frame_snap.bin', 'wb')
    f.write(bytes(buf[:240*240*2]))
    f.close()
    print('SNAP_OK')
