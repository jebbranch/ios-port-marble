import socket, plistlib, struct, sys

def mux_connect(dev_id, port):
    s=socket.socket(socket.AF_UNIX, socket.SOCK_STREAM); s.settimeout(8)
    s.connect('/var/run/usbmuxd')
    req={'MessageType':'Connect','ClientVersionString':'1','ProgName':'probe',
         'kLibUSBMuxVersion':3,'DeviceID':dev_id,'PortNumber':port,'MessageType':'Connect'}
    body=plistlib.dumps(req, fmt=plistlib.FMT_XML)
    s.sendall(struct.pack('<IIII',16+len(body),1,8,1)+body)
    hdr=s.recv(16)
    if len(hdr)<16: return None,'short hdr'
    ln,ver,typ,tag=struct.unpack('<IIII',hdr)
    data=b''
    while len(data)<ln-16:
        c=s.recv(ln-16-len(data))
        if not c: break
        data+=c
    try:
        r=plistlib.loads(data)
    except Exception as e:
        return None,'parse %s %r'%(e,data[:80])
    if r.get('MessageType')=='Result' and r.get('Number')==0:
        return s,None
    return None,'result %r'%r

def lockdown(s, req):
    body=plistlib.dumps(req, fmt=plistlib.FMT_XML)
    s.sendall(struct.pack('>I',len(body))+body)
    hdr=b''
    while len(hdr)<4:
        c=s.recv(4-len(hdr))
        if not c: return None
        hdr+=c
    n=struct.unpack('>I',hdr)[0]
    data=b''
    while len(data)<n:
        c=s.recv(n-len(data))
        if not c: break
        data+=c
    return plistlib.loads(data)

# find our Network device
import subprocess
s=socket.socket(socket.AF_UNIX, socket.SOCK_STREAM); s.settimeout(6); s.connect('/var/run/usbmuxd')
body=plistlib.dumps({'MessageType':'ListDevices','ClientVersionString':'1','ProgName':'p','kLibUSBMuxVersion':3})
s.sendall(struct.pack('<IIII',16+len(body),1,8,1)+body)
hdr=s.recv(16); ln,_,_,_=struct.unpack('<IIII',hdr); d=b''
while len(d)<ln-16: d+=s.recv(ln-16-len(d))
devs=plistlib.loads(d).get('DeviceList',[])
net=[x['Properties'] for x in devs if x['Properties'].get('ConnectionType')=='Network']
if not net: print('no Network device'); sys.exit()
dev=net[0]
print('device', dev.get('SerialNumber'), 'id', dev.get('DeviceID'))
sock,err=mux_connect(dev['SerialNumber'],62078)
if err: print('connect failed:',err); sys.exit()
print('connected to lockdownd')
r=lockdown(sock,{'Label':'probe','Request':'QueryType'})
print('QueryType ->', r)
r2=lockdown(sock,{'Label':'probe','Request':'GetValue','Key':'ProductVersion'})
print('ProductVersion ->', r2)
