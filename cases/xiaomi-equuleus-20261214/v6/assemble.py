"""Offline Android v0 boot assembly for this documented equuleus case. No device I/O."""
from pathlib import Path
import argparse, gzip, hashlib, json, struct

def replace_modules(data, modules):
    for name, payload in modules:
        pos=0
        assert payload[:4]==b'\x7fELF' and b'vermagic=5.12.15-postmarketos-qcom-sdm845 ' in payload
        while data[pos:pos+6]==b'070701':
            size=int(data[pos+54:pos+62],16);namesz=int(data[pos+94:pos+102],16)
            path=data[pos+110:pos+109+namesz]
            start=(pos+110+namesz+3)&~3;end=(start+size+3)&~3
            if path.endswith(b'/'+name.encode()):
                data=data[:pos+54]+f'{len(payload):08x}'.encode()+data[pos+62:start]+payload+bytes(-len(payload)%4)+data[end:]
                data+=bytes(-len(data)%512)
                break
            pos=end
        else:raise ValueError('Module missing from baseline initramfs: '+name)
    return data

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--baseline',type=Path,required=True)
    p.add_argument('--dtb',type=Path,required=True)
    p.add_argument('--modules',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    a=p.parse_args()
    src=a.baseline.read_bytes();dt=a.dtb.read_bytes()
    if hashlib.sha256(src).hexdigest()!='70a8d4807c4182de10a0b268005669dbf4a5dcca750ee03a48318a6da97951d1':
        raise ValueError('The baseline must be the original v5 image of this case')
    assert src[:8]==b'ANDROID!' and len(src)>=4096
    ks,_,rs,_,ss,_,_,page,ver=struct.unpack_from('<9I',src,8)
    assert page==4096 and ss==0 and ver==0
    align=lambda n:(n+page-1)//page*page
    kernel=src[page:page+ks]
    assert dt[:4]==bytes.fromhex('d00dfeed') and b'Xiaomi Mi 8 Pro\0' in dt
    start=kernel.rfind(bytes.fromhex('d00dfeed'))
    assert start>=0 and start+struct.unpack_from('>I',kernel,start+4)[0]==len(kernel)
    assert b'Xiaomi Mi 8 Pro\0' in kernel[start:]
    cmd=src[64:576]+src[608:1632]
    assert b'mobile.model=equuleus' in cmd and b'init=/sbin/init' in cmd and b'systemd.mask=' not in cmd
    archive=gzip.decompress(src[page+align(ks):][:rs])
    archive=replace_modules(archive,[(n,(a.modules/n).read_bytes()) for n in ('qcom-camss.ko',)])
    rd=gzip.compress(archive,compresslevel=6,mtime=0)
    newkernel=kernel[:start]+dt
    head=bytearray(src[:page]);struct.pack_into('<I',head,8,len(newkernel));struct.pack_into('<I',head,16,len(rd))
    h=hashlib.sha1()
    for item in (newkernel,rd,b''):h.update(item);h.update(struct.pack('<I',len(item)))
    head[576:608]=h.digest().ljust(32,b'\0')
    image=bytes(head)+newkernel.ljust(align(len(newkernel)),b'\0')+rd.ljust(align(len(rd)),b'\0')
    assert len(image)<67108864
    with a.output.open('xb') as f:f.write(image)
    print(json.dumps({'bytes':len(image),'sha256':hashlib.sha256(image).hexdigest(),'phone_io':False}))
if __name__=='__main__':main()
