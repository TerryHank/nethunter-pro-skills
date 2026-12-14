"""Generate the equuleus v6 DTB alongside the unchanged v5 release. Requires fdtput."""
from pathlib import Path
import hashlib,sys,subprocess
base=Path(__file__).resolve().parent.parent
old=(base/'board/equuleus-v5.dtb').read_bytes()
if hashlib.sha256(old).hexdigest()!='a3121066d9f6507c3840e27246f942007d09060b97fa5f799f7fa600cf25b9f1':
    raise ValueError("Unexpected DTB revision")
variant='both'
dt=Path(sys.argv[1])
with dt.open('xb') as output:output.write(old)
def put(node,key,*v):
    typ='s' if v and isinstance(v[0],str) else 'x'
    subprocess.run(['fdtput','-t',typ,dt,node,key,*[str(x) if typ=='s' else format(x,'x') for x in v]],check=True)
def add(path):
    subprocess.run(['fdtput','-c',dt,path],check=True)
    return path
def ph(n,p):
    put(n,'phandle',p);return p
def supply(name,ref,gpio,voltage,controller=0x68,vin=0xdd):
    r=add('/eq6-'+name)
    put(r,'compatible','regulator-fixed')
    put(r,'regulator-name',name)
    put(r,'regulator-min-microvolt',voltage);put(r,'regulator-max-microvolt',voltage)
    put(r,'gpio',controller,gpio,0);put(r,'enable-active-high')
    put(r,'startup-delay-us',1000)
    if vin:put(r,'vin-supply',vin)
    return ph(r,ref)
tl='/soc@0/pinctrl@3400000'
cci='/soc@0/cci@ac4a000'
ports='/soc@0/camss@acb3000/ports'
if variant in ('both','front'):
    put(cci,'pinctrl-0',0xbc,0xbd);put(cci,'pinctrl-1',0xbe,0xbf)
def sensor(which,bus,addr,link,reset,ana,dig,digctrl,model,lanes,rate):
    phbase=0x340+which*0x10
    n=add(cci+'/i2c-bus@%d/camera@%x'%(bus,addr))
    put(n,'compatible',model);put(n,'reg',addr)
    put(n,'orientation',0);put(n,'rotation',270)
    put(n,'clocks',0xbb,66+2*link);put(n,'clock-names','xclk');put(n,'clock-frequency',24000000)
    put(n,'reset-gpios',0x68,reset,1)
    mclk=add(tl+'/eq6-mclk'+str(link))
    put(mclk,'pins','gpio'+str(13+link));put(mclk,'function','cam_mclk')
    put(mclk,'bias-disable');put(mclk,'drive-strength',2)
    put(n,'pinctrl-names','default');put(n,'pinctrl-0',ph(mclk,phbase))
    put(n,'vif-supply',0x220)
    put(n,'vana-supply',supply('eq6-analog'+str(which),phbase+1,ana,2800000))
    put(n,'vdig-supply',supply('eq6-digital'+str(which),phbase+2,dig,1350000 if which==2 else 1500000,digctrl,0x221))
    port=add(ports+'/port@'+str(link));put(port,'reg',link)
    phy=add(port+'/endpoint');ep=add(add(n+'/port')+'/endpoint')
    put(ep,'remote-endpoint',ph(phy,phbase+3));put(phy,'remote-endpoint',ph(ep,phbase+4))
    put(ep,'clock-lanes',0);put(phy,'clock-lanes',7)
    put(ep,'data-lanes',*range(1,lanes+1));put(phy,'data-lanes',*range(lanes))
    put(ep,'link-frequencies',0,rate)
if variant in ('front','both'):sensor(2,1,0x2d,2,104,29,9,0xd4,'samsung,s5k3t1',4,382500000)
if variant in ('ir','both'):sensor(3,0,0x60,1,25,27,7,0x68,'ovti,ov9282',2,382000000)
print(hashlib.sha256(dt.read_bytes()).hexdigest())
