import socket,struct,os,errno
from pathlib import Path
s=socket.socket(socket.AF_NETLINK,socket.SOCK_RAW,16)
s.bind((0,0));s.settimeout(12)
def attr(k,p):
 return struct.pack('HH',4+len(p),k)+p+b'\0'*(-len(p)%4)
def attrs(buf):
 d={};o=0
 while o+4<=len(buf):
  n,k=struct.unpack_from('HH',buf,o)
  if n<4:break
  d[k]=buf[o+4:o+n];o+=(n+3)&~3
 return d
def query(family,cmd,payload=b'',ack=False):
 req=struct.pack('BBH',cmd,1,0)+payload
 s.send(struct.pack('IHHII',len(req)+16,family,5 if ack else 1,cmd,0)+req)
 x=s.recv(8192)
 if struct.unpack_from('H',x,4)[0]==2:
  val=struct.unpack_from('i',x,16)[0]
  if val:raise OSError(-val,os.strerror(-val))
  return {}
 return attrs(x[20:])
fam=struct.unpack('H',query(16,3,attr(2,b'nfc\0'))[1])[0]
idx=attr(1,struct.pack('I',0))
def state():
 v=query(fam,1,idx)
 print('controller',v[2].rstrip(b'\0').decode(),'powered',int(v[12][0]),'protocol mask',int.from_bytes(v[3],'little'))
 return bool(v[12][0])
if not state():
 query(fam,2,idx,True)
 try:assert state()
 finally:query(fam,3,idx,True)
 print('initial state restored');state()
