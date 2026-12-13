from pathlib import Path
import fcntl,os,struct,time
candidates=[p for p in Path('/sys/class/input').glob('event*') if (p/'device/name').read_text().strip()=='pmi8998_haptics']
assert len(candidates)==1
fd=os.open('/dev/input/'+candidates[0].name,os.O_RDWR)
def irqs():
 rows=Path('/proc/interrupts').read_text().splitlines()
 return sum(sum(int(v) for v in l.split(':',1)[1].split()[:8]) for l in rows if 'haptics_play_irq' in l)
def regs():
 with open('/sys/kernel/debug/regmap/0-03/registers','rb',buffering=0) as f:
  return [os.pread(f.fileno(),9,9*n).decode(errors='replace').strip() for n in (0xc00a,0xc046,0xc051,0xc070)]
print('idle',regs())
before=irqs()
try:
 effect=bytearray(48);struct.pack_into('HhHHHHH',effect,0,80,-1,0,0,0,190,0)
 struct.pack_into('HH',effect,16,38000,0)
 fcntl.ioctl(fd,0x40304580,effect,True);eid=struct.unpack_from('h',effect,2)[0]
 for i in range(2):
  os.write(fd,struct.pack('llHHi',0,0,21,eid,1));time.sleep(.08);print("during",regs());time.sleep(.36);print("after",regs())
 print('effect id',eid,'two pulses, play IRQ delta',irqs()-before)
finally:os.close(fd)
