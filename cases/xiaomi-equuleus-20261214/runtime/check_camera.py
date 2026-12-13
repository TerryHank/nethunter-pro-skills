import os,subprocess as sp,time,hashlib
os.environ.update(LANG='C',LC_ALL='C',LANGUAGE='C')
w,h=4032,3024
def run(args):
 p=sp.run(args,text=True,capture_output=True,timeout=7)
 if p.returncode:print('setup error',p.returncode,p.stdout[:240],p.stderr[:160]);raise SystemExit(1)
for name in ['imx363 16-001a','msm_csiphy0','msm_csid0','msm_vfe0_rdi0']:
 run(['media-ctl','-d','/dev/media0','-V',f'"{name}":0 [fmt:SRGGB10_1X10/{w}x{h} field:none]'])
run(['v4l2-ctl','-d','/dev/video0',f'--set-fmt-video=width={w},height={h},pixelformat=pRAA'])
p=sp.run(['timeout','-k','2','9','v4l2-ctl','-d','/dev/video0','--stream-mmap=4','--stream-count=3','--stream-to=-'],capture_output=True,timeout=16)
print('capture',p.returncode,'bytes',len(p.stdout),'single frame',w*h*5//4,'progress',p.stderr.decode(errors='replace')[:180])
if len(p.stdout)>2048:
 print('byte variation',len(set(p.stdout[::1499])))
 size=len(p.stdout)//3
 print('distinct frame count',len(set(hashlib.sha256(p.stdout[i*size:(i+1)*size]).digest() for i in range(3))))
else:print(p.stdout.decode(errors='replace')[:198])
