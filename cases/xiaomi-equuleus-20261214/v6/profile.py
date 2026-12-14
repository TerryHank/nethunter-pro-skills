"""Convert only sensor settings from the owner's camera modules into local driver data."""
from pathlib import Path
import struct,hashlib
def tables(blob):
    assert blob[:20]==b'QTI Chromatix Header'
    offset=struct.unpack_from('<I',blob,176)[0]
    assert 196<offset<=len(blob) and (offset-196)%64==0
    rows={}
    for pos in range(196,offset,64):
        key,name=struct.unpack_from('<I32s',blob,pos)
        start,size=struct.unpack_from('<II',blob,pos+56)
        assert start+size<=len(blob)-offset and key not in rows
        rows[key]=(name.rstrip(b'\0'),blob[offset+start:offset+start+size])
    return rows
def profile(sensor,blob):
    t=tables(blob)
    i2c,reg,part,width,init,mode={'ov9282':(0xc0,0x300a,0x9281,1,455,17),'s5k3t1':(0x5a,0,0x3141,2,521,260)}[sensor]
    info=struct.unpack_from('<11I',t[1][1])
    assert (info[5],info[8],info[9])==(i2c,reg,part)
    assert t[info[4]][1].rstrip(b'\0')==sensor.encode()
    out=bytearray()
    for index in [init,mode]:
        label,settings=t[index]
        assert label==b'regSetting' and len(settings)%40==0
        for _,_,address,n,j,aw,dw,op,count,k in struct.iter_unpack('<10I',settings):
            assert (n,aw,dw,op,count)==(1,2,width,0,1)
            assert t[j][0]==b'registerData' and t[k][0]==b'delayUs'
            value,=struct.unpack('<I',t[j][1]);delay,=struct.unpack('<I',t[k][1])
            assert address!=0x100 and address<65536 and value<1<<(8*width) and delay<=10000
            out+=struct.pack('>HHH',address,value,delay)
    assert len(out)==6*(138 if sensor=='ov9282' else 662)
    # The vendor tail switches to a synchronized exposure sequence. Native
    # capture uses free-running, ambient-light frames with no IR emitter.
    if sensor=='ov9282':
        entries=list(struct.iter_unpack('>HHH',out))
        assert entries[112][:2]==(0x3006,0x0c)
        out=out[:112*6]
    return b'EQS1'+struct.pack('>HH',part,len(out)//6)+out
if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser()
    p.add_argument('input',type=Path)
    p.add_argument('output',type=Path)
    a=p.parse_args()
    a.output.mkdir(parents=True,exist_ok=True)
    for sensor in ('ov9282','s5k3t1'):
        data=profile(sensor,(a.input/(sensor+'.bin')).read_bytes())
        (a.output/(sensor+'.eqs')).write_bytes(data)
        print(sensor,len(data),hashlib.sha256(data).hexdigest())
