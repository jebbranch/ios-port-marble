import socket, plistlib, struct, sys
s=socket.socket(socket.AF_UNIX, socket.SOCK_STREAM); s.settimeout(5)
s.connect('/var/run/usbmuxd')
msg={'MessageType':'ListDevices','ClientVersionString':'1.0','ProgName':'probe','kLibUSBMuxVersion':3}
body=plistlib.dumps(msg, fmt=plistlib.FMT_XML)
s.sendall(struct.pack('<IIII', 16+len(body), 1, 8, 1)+body)
hdr=s.recv(16)
ln,ver,typ,tag=struct.unpack('<IIII', hdr)
data=b''
while len(data)<ln-16:
    c=s.recv(ln-16-len(data))
    if not c: break
    data+=c
d=plistlib.loads(data)
dl=d.get('DeviceList') or []
print('devices:',len(dl))
for x in dl:
    pr=x.get('Properties',{})
    print(' -',pr.get('SerialNumber'),'pid',pr.get('ProductID'),'id',pr.get('DeviceID'),pr.get('ConnectionType'))
