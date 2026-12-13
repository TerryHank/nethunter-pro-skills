from gi.repository import Gio,GLib
import time,json,sys
b=Gio.bus_get_sync(Gio.BusType.SYSTEM,None)
d='net.hadess.SensorProxy'
p='/net/hadess/SensorProxy'
def call(m):return b.call_sync(d,p,d,m,None,None,Gio.DBusCallFlags.NONE,7000,None)
claimed=[]
for kind in ('Accelerometer','Light','Proximity'):
 try:call('Claim'+kind);claimed.append(kind)
 except Exception as e:print(kind,str(e)[:125],file=sys.stderr)
a=time.monotonic();rows=[];screens=[]
session=Gio.bus_get_sync(Gio.BusType.SESSION,None)
try:
 while time.monotonic()-a<45:
  v=b.call_sync(d,p,'org.freedesktop.DBus.Properties','GetAll',GLib.Variant('(s)',(d,)),None,Gio.DBusCallFlags.NONE,3000,None).unpack()[0]
  t=round(time.monotonic()-a,2)
  row=[v.get(k) for k in ['AccelerometerOrientation','AccelerometerTilt','LightLevel','ProximityNear']]
  if not rows or rows[-1][1:]!=row:rows.append([t]+row)
  try:
   display=session.call_sync('org.gnome.Mutter.DisplayConfig','/org/gnome/Mutter/DisplayConfig','org.gnome.Mutter.DisplayConfig','GetCurrentState',None,None,Gio.DBusCallFlags.NONE,2000,None).unpack()[2]
   view=[(x[2],x[3]) for x in display]
   if not screens or screens[-1][1]!=view:screens.append([t,view])
  except Exception:pass
  time.sleep(.32)
finally:
 for kind in claimed:call('Release'+kind)
print(json.dumps(dict(claimed=claimed,readings=rows,display=screens)))
