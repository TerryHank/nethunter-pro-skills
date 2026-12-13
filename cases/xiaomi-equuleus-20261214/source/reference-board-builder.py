"""Incremental board fix for the verified equuleus image. Run under WSL."""
from pathlib import Path
import gzip, hashlib, json, re, struct, subprocess, tempfile

import argparse
p=argparse.ArgumentParser()
p.add_argument('--case',type=Path,required=True)
p.add_argument('--kernel-source',type=Path,required=True)
args=p.parse_args()
case=args.case
build=case/'build'
original=(build/'equuleus-board-v3.img').read_bytes()
sha=lambda d:hashlib.sha256(d).hexdigest()
assert sha(original)=='d7ee7067c640459b622e2d825dde2a508f136d2a6c385050f3021078b78210fb'
old=(build/'equuleus-board-v3.dtb').read_bytes()
ks,_,rs,_,ss,_,_,page,ver=struct.unpack_from('<9I',original,8)
assert page==4096 and not ss and not ver
alignment=lambda x:(x+page-1)//page*page
offset=page+alignment(ks)
ramdisk=original[offset:offset+rs]
def replace_module(ramdisk,filename):
    archive=gzip.decompress(ramdisk)
    module=(build/('board5' if filename=='fastrpc.ko' else 'board4')/filename).read_bytes()
    assert b'vermagic=5.12.15-postmarketos-qcom-sdm845 ' in module
    pos=0
    while archive[pos:pos+6]==b'070701':
        size=int(archive[pos+54:pos+62],16)
        namesz=int(archive[pos+94:pos+102],16)
        name=archive[pos+110:pos+109+namesz]
        start=(pos+110+namesz+3)&~3
        end=(start+size+3)&~3
        if name.endswith(b'/'+filename.encode()):
            assert archive[start:start+4]==b'\x7fELF'
            new=(archive[:pos+54]+f'{len(module):08x}'.encode()+archive[pos+62:start]+module+
                 bytes(-len(module)%4)+archive[end:])
            new+=bytes(-len(new)%512)
            assert new.count(b'/'+filename.encode()+b'\0')==1 and b'TRAILER!!!\0' in new[-4096:]
            return gzip.compress(new,compresslevel=6,mtime=0)
        pos=end
    raise ValueError('missing module: '+filename)
for mod in ('pmi8998-haptics.ko','fastrpc.ko','qcom-camss.ko'):
    ramdisk=replace_module(ramdisk,mod)
rs=len(ramdisk)
kern=original[page:page+ks]
assert kern.endswith(old)
scratch=tempfile.TemporaryDirectory()
dt=Path(scratch.name)/'board.dtb'
dt.write_bytes(old)
def get(node,key):
    return subprocess.check_output(['fdtget','-t','x',dt,node,key],text=True).strip()
def put(node,key,*values):
    strings=isinstance(values[0],str)
    subprocess.run(['fdtput','-t','s' if strings else 'x',dt,node,key,*[v if strings else f'{v:x}' for v in values]],check=True)
def add(node):
    subprocess.run(['fdtput','-c',dt,node],check=True)
    return node
def setref(node,ref):
    assert 'phandle' not in subprocess.check_output(['fdtget','-p',dt,node],text=True).splitlines()
    put(node,'phandle',ref)
    return ref
tlmm='/soc@0/pinctrl@3400000'
# Equuleus peripheral nodes, restricted to the board-v3 source DTB.
def flag(node,key):
    subprocess.run(['fdtput',dt,node,key],check=True)
def pin(parent,name,ref,pins,func,drive=2):
    node=add(parent+'/'+name)
    put(node,'pins',*pins)
    put(node,'function',func)
    if drive:put(node,'drive-strength',drive)
    return node,setref(node,ref)
hap='/soc@0/spmi@c440000/pmic@3/qcom,haptics@c000'
assert get(hap,'reg')=='c000 100'
put(hap,'qcom,wave-play-rate-us',4878)
put(hap,'qcom,vmax-mv',2552)
put(hap,'status','okay')
nq='/soc@0/geniqup@8c0000/i2c@88c000'
put(nq,'status','okay')
put(nq,'dmas',0x38,0,3,3,0x38,1,3,3)
put(nq,'dma-names','tx','rx')
n=add(nq+'/nfc@28')
put(n,'compatible','nxp,nxp-nci-i2c')
put(n,'reg',0x28)
put(n,'interrupts-extended',0x68,63,1)
put(n,'enable-gpios',0x68,128,0)
put(n,'firmware-gpios',0x68,88,0)
put(n,'clocks',0x1f,4)
put(n,'clock-names','ref_clk')
nirq,ref=pin(tlmm,'eq-nfc-irq',0x210,['gpio63'],'gpio')
flag(nirq,'bias-pull-up')
pmgpio='/soc@0/spmi@c440000/pmic@0/gpios@c000'
nclk,ref2=pin(pmgpio,'eq-nfc-clk',0x211,['gpio21'],'normal',0)
flag(nclk,'input-enable')
put(nclk,'power-source',1)
put(n,'pinctrl-names','default')
put(n,'pinctrl-0',ref,ref2)
# SDM845 upstream sensor-DSP transport uses a dynamically allocated pool.
pool=add('/reserved-memory/fastrpc')
put(pool,'compatible','shared-dma-pool')
put(pool,'alloc-ranges',0,0,0,0xffffffff)
put(pool,'alignment',0,0x400000)
put(pool,'size',0,0x1000000)
flag(pool,'reusable')
rpc='/remoteproc-slpi/glink-edge/fastrpc'
put(rpc,'memory-region',setref(pool,0x212))
put(rpc,'qcom,vmids',3,15,5,6)
flag(rpc,'qcom,non-secure-domain')
# Reference CAMSS layout from upstream v5.15, resolving this board's clock IDs.
cc='/soc@0/clock-controller@ad00000'
assert get(cc,'phandle')=='bb'
source=(case/'sources/camera-515/sdm845-515.dtsi').read_text()
layout=source.split('camss: camss@a00000 {',1)[1].split('status = "disabled";',1)[0]
headers=args.kernel_source/'include/dt-bindings/clock'
mapping={'&clock_camcc':0xbb,'&gcc':0x2e,'&apps_smmu':0x23,'GIC_SPI':0,'IRQ_TYPE_LEVEL_HIGH':4}
for header_name in ['qcom,camcc-sdm845.h','qcom,gcc-sdm845.h']:
    for key,value in re.findall(r'^#define\s+(\w+)\s+(\d+)\s*$',(headers/header_name).read_text(),re.M):
        mapping[key]=int(value)
cam=add('/soc@0/camss@acb3000')
for k in ['compatible','reg','reg-names','interrupts','interrupt-names','power-domains','clocks','clock-names','iommus']:
    v=re.search(r'^\s*'+re.escape(k)+r'\s*=\s*([^;]*);',layout,re.M).group(1)
    if '"' in v:
        put(cam,k,*re.findall('"([^"]+)"',v))
    else:
        nums=[mapping[a] if a in mapping else int(a,0) for group in re.findall('<([^>]+)>',v) for a in group.split()]
        put(cam,k,*nums)
for i in range(3):put(cam,'vdda-csi%d-supply'%i,0x79)
put(cam,'status','okay')
ports=add(cam+'/ports')
put(ports,'#address-cells',1)
put(ports,'#size-cells',0)
port=add(ports+'/port@0')
put(port,'reg',0)
endpoint=add(port+'/endpoint')
put(endpoint,'clock-lanes',7)
put(endpoint,'data-lanes',0,1,2,3)
epref=setref(endpoint,0x213)
cci='/soc@0/cci@ac4a000'
put(cci,'status','okay')
put(cci,'pinctrl-0',0xbc)
put(cci,'pinctrl-1',0xbe)
sensor=add(cci+'/i2c-bus@0/camera@1a')
put(sensor,'compatible','sony,imx363')
put(sensor,'reg',0x1a)
put(sensor,'clock-frequency',24000000)
put(sensor,'clocks',0xbb,66)
put(sensor,'clock-names','cam_clk')
put(sensor,'reset-gpios',0x68,80,1)
put(sensor,'rotation',90)
put(sensor,'orientation',1)
clock,clockref=pin(tlmm,'eq-cam-mclk0',0x214,['gpio13'],'cam_mclk')
flag(clock,'bias-disable')
reset,resetref=pin(tlmm,'eq-cam-reset',0x215,['gpio80'],'gpio')
flag(reset,'bias-disable')
put(sensor,'pinctrl-names','default')
put(sensor,'pinctrl-0',clockref,resetref)
ldo='/soc@0/rsc@179c0000/pm8998-rpmh-regulators/ldo22'
assert int(get(ldo,'regulator-min-microvolt'),16)==2864000
put(sensor,'vana-supply',setref(ldo,0x216))
for i,(name,controller,gpio,uv) in enumerate([('vif',0x68,75,2800000),('vdig',0x68,99,1350000),('rear-io',0x68,102,1800000),('rear-digital',0xd4,11,1350000),('rear-analog',0x68,40,2800000)]):
    regulator=add('/equuleus-cam-'+name)
    put(regulator,'compatible','regulator-fixed')
    put(regulator,'regulator-name','cam-'+name)
    put(regulator,'regulator-min-microvolt',uv)
    put(regulator,'regulator-max-microvolt',uv)
    put(regulator,'startup-delay-us',135)
    flag(regulator,'enable-active-high')
    put(regulator,'gpio',controller,gpio,0)
    put(sensor,name+'-supply',setref(regulator,0x220+i))
out_ep=add(add(sensor+'/port')+'/endpoint')
put(out_ep,'clock-lanes',0)
put(out_ep,'data-lanes',1,2,3,4)
put(out_ep,'link-frequencies',0,636000000)
put(out_ep,'remote-endpoint',epref)
put(endpoint,'remote-endpoint',setref(out_ep,0x217))
assert get(tlmm,'gpio-reserved-ranges')=='0 4 51 4'
subprocess.run(['dtc','-q','-q','-I','dtb','-O','dts','-o',build/'equuleus-board-v5.dts',dt],check=True)
newdt=dt.read_bytes()
(build/'equuleus-board-v5.dtb').write_bytes(newdt)
kernel=kern[:-len(old)]+newdt
header=bytearray(original[:page])
struct.pack_into('<I',header,8,len(kernel))
struct.pack_into('<I',header,16,len(ramdisk))
h=hashlib.sha1()
for payload in (kernel,ramdisk,b''):
    h.update(payload)
    h.update(struct.pack('<I',len(payload)))
header[576:608]=h.digest().ljust(32,b'\0')
img=bytes(header)+kernel.ljust(alignment(len(kernel)),b'\0')+ramdisk.ljust(alignment(rs),b'\0')
assert img[page:page+len(kern)-len(old)]==kern[:-len(old)] and img[page+alignment(len(kernel)):][:rs]==ramdisk
assert len(img)<67108864 and img[64:576]==original[64:576]
out=build/'equuleus-board-v5.img'
out.write_bytes(img)
info={'image':out.name,'sha256':sha(img),'dtb':sha(newdt),'bytes':len(img),'kernel_code_unchanged':True,'ramdisk_change':'equuleus camera, haptics, SDSP'}
(case/'logs/board-v5.json').write_text(json.dumps(info,indent=2))
print(info)
