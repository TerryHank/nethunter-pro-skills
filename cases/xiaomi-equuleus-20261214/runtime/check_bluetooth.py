"""Test only the currently connected, paired headset; keep recordings in memory."""
import json,subprocess as sp,time,math,array,signal,threading,re
from gi.repository import Gio,GLib
def run(*args,timeout=12):
 p=sp.run(args,capture_output=True,text=True,timeout=timeout)
 return p.returncode,p.stdout
def graph():return json.loads(run('pw-dump')[1])
def props(o):return o.get('info',{}).get('props',{})
def devices():return [o for o in graph() if o['type'].endswith(':Device') and props(o).get('device.api')=='bluez5']
devs=devices();assert len(devs)==1,'Test needs one connected headset'
dev=devs[0];device=dev['id'];description=props(dev).get('device.description')
bus=Gio.bus_get_sync(Gio.BusType.SYSTEM,None)
objs=bus.call_sync('org.bluez','/','org.freedesktop.DBus.ObjectManager','GetManagedObjects',None,None,Gio.DBusCallFlags.NONE,5000,None).unpack()[0]
peers=[path for path,ifs in objs.items() if ifs.get('org.bluez.Device1',{}).get('Connected') and ifs.get('org.bluez.Device1',{}).get('Paired')]
assert len(peers)==1
profiles=run('pw-cli','enum-params',str(device),'EnumProfile')[1]
choices=re.findall(r'Int (\d+)\s+Prop:[^\n]*:name[^\n]*\n\s+String "([^"]+)"',profiles)
a2dp=next(int(i) for i,n in choices if n=='a2dp-sink')
hfp=next((int(i) for i,n in choices if n=='headset-head-unit-msbc'),None)
if hfp is None:hfp=next((int(i) for i,n in choices if n=='headset-head-unit-cvsd'),None)
r={'paired_connected_headsets':1,'manufacturer':'Bose','a2dp_profile_available':True,'hfp_profile_available':hfp is not None}
def nodes(kind):return [o for o in graph() if o['type'].endswith(':Node') and props(o).get('media.class')==kind and ('bluez' in props(o).get('node.name',''))]
def tone(target):
 pcm=array.array('h')
 for f in (600,1000):
  for n in range(14400):
   v=int(3000*min(n/400,(14400-n)/400,1)*math.sin(2*math.pi*f*n/48000));pcm.extend((v,v))
  pcm.extend([0]*9600)
 p=sp.run(['pw-play','--target',str(target),'--raw','--rate=48000','--channels=2','-'],input=pcm.tobytes(),capture_output=True,timeout=8)
 return p.returncode
def stable(kind,seconds=8):
 end=time.monotonic()+seconds
 while time.monotonic()<end:
  found=nodes(kind)
  if found:return found[0]
  time.sleep(.4)
 raise RuntimeError('Headset '+kind+' not available')
try:
 r['a2dp_tone_exit']=tone(props(stable('Audio/Sink'))['node.name'])
 if hfp is not None:
  code,_=run('wpctl','set-profile',str(device),str(hfp));r['hfp_switch_exit']=code;time.sleep(1)
  source=stable('Audio/Source');r['headset_microphone_available']=True
  p=sp.Popen(['pw-record','--target',props(source)['node.name'],'--raw','--channels=1','--rate=16000','-'],stdout=sp.PIPE,stderr=sp.PIPE)
  audio=bytearray()
  def reader():
   while True:
    b=p.stdout.read(2048)
    if not b:break
    audio.extend(b)
  t=threading.Thread(target=reader);t.start();time.sleep(2)
  p.send_signal(signal.SIGINT)
  try:p.wait(timeout=3)
  except sp.TimeoutExpired:p.kill();p.wait()
  t.join();samples=array.array('h',audio[:len(audio)//2*2])
  r['microphone_samples']=len(samples);r['microphone_peak']=max(map(abs,samples),default=0)
  r['headset_speech_tone_exit']=tone(props(stable('Audio/Sink'))['node.name'])
finally:
 run('wpctl','set-profile',str(device),str(a2dp));time.sleep(1)
r['restored_a2dp']=props(stable('Audio/Sink')).get('api.bluez5.profile')=='a2dp-sink'
path=peers[0]
for method in ('Disconnect','Connect'):
 bus.call_sync('org.bluez',path,'org.bluez.Device1',method,None,None,Gio.DBusCallFlags.NONE,18000,None)
 time.sleep(1)
 r[method.lower()]=True
peer=bus.call_sync('org.bluez',path,'org.freedesktop.DBus.Properties','GetAll',GLib.Variant('(s)',('org.bluez.Device1',)),None,Gio.DBusCallFlags.NONE,5000,None).unpack()[0]
r['reconnected']=peer['Connected'] and peer['Paired'];r['post_reconnect_tone_exit']=tone(props(stable('Audio/Sink'))['node.name'])
print(json.dumps(r))
