# SPDX-License-Identifier: Apache-2.0
"""Ensaio de interoperabilidade para Windows. Use somente uma distribuição confiável."""
import os, sys, subprocess, hashlib, json, tempfile
from pathlib import Path as P
B=P(sys.argv[1]).resolve()/'bin'
M=B/'melt.exe';F=B/'ffmpeg.exe'
tmp=tempfile.TemporaryDirectory(dir=P.cwd())
L=P(tmp.name)
os.chdir(L)
env=dict(os.environ,MLT_REPOSITORY=str(B.parent/'lib/mlt'),MLT_DATA=str(B.parent/'share/mlt'),MLT_PROFILES_PATH=str(B.parent/'share/mlt/profiles'),PATH=str(B)+';'+os.environ['PATH'],TMP=str(L),TEMP=str(L),MLT_NO_VDPAU='1')
def run(*args):
 p=subprocess.run(list(map(str,args)),env=env,capture_output=True,timeout=60,check=True)
 return (p.stdout+p.stderr).decode('utf8','replace').replace(str(L),'LAB')

import itertools,struct,zlib
def pngchunk(t,s):
 return struct.pack('>I',len(s))+t+s+struct.pack('>I',zlib.crc32(t+s))
W,H=256,144
pixels=bytes(v for y in range(H) for x in range(W) for v in ((x,x,x) if y<16 else (x,((y-16)*2),((x*13+y*7)%256))))
P('src.png').write_bytes(bytes.fromhex('89504e470d0a1a0a')+pngchunk(b'IHDR',struct.pack('>IIBBBBB',W,H,8,2,0,0,0))+pngchunk(b'IDAT',zlib.compress(b''.join(b'\x00'+pixels[i:i+3*W] for i in range(0,len(pixels),3*W))))+pngchunk(b'IEND',b''))
P('profile').write_text('description=Probe\nframe_rate_num=25\nframe_rate_den=1\nwidth=256\nheight=144\nprogressive=1\nsample_aspect_num=1\nsample_aspect_den=1\ndisplay_aspect_num=16\ndisplay_aspect_den=9\ncolorspace=709\n','ascii')
for key in ['id','cross']:
 P(key+'.cube').write_text('LUT_3D_SIZE 2\n'+''.join(f"{r if key=='id' else r*g} {g} {b}\n" for b,g,r in itertools.product(range(2),repeat=3)),'ascii')
# Mesmo oráculo sintético de piloto.py, aplicado a valores normalizados, sem conversão de gama.
def look(rgb):
 t=[2**(-.45)*.18**(-.12)*c**1.12 for c in rgb]
 y=sum(x*w for x,w in zip(t,(.2126,.7152,.0722)))
 return tuple(.78*x+.22*y for x in t)
with P('vg.cube').open('w',encoding='ascii',newline='\n') as s:
 s.write('LUT_3D_SIZE 33\n')
 for b,g,r in itertools.product(range(33),repeat=3):
  s.write('%.10f %.10f %.10f\n'%look((r/32,g/32,b/32)))
def melt(out,opts,extra=[]):
 return run(M,'-profile',L/'profile','avformat:src.png','in=0','out=0',*opts,'-consumer','avformat:'+out+'%02d.png','f=image2','vcodec=png','pix_fmt=rgb24','real_time=-1','threads=1',*extra)

def decode(name):
 return subprocess.check_output([F,'-v','error','-i',name,'-frames:v','1','-f','rawvideo','-pix_fmt','rgb24','-'],env=env,timeout=30)
def metric(a,b):
 assert len(a)==len(b)==W*H*3
 diff=[abs(x-y) for x,y in zip(a,b)]
 return dict(mae=round(sum(diff)/len(diff),5),peak=max(diff),changed=sum(any(diff[i:i+3]) for i in range(0,len(diff),3)),grey_peak=max(diff[:16*W*3]))
def test():
 data={}
 res={'sha256':{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in [M,F,P('src.png'),P('id.cube'),P('cross.cube'),P('vg.cube')]},'cases':{},'warnings':[]}
 assert pixels==decode('src.png')
 for case in ['none','id','nearest','trilinear','tetrahedral','pyramid','prism','vg33']:
  file='vg.cube' if case=='vg33' else 'id.cube' if case=='id' else 'cross.cube'
  interp='tetrahedral' if case in ('id','vg33') else case
  opts=[] if case=='none' else ['-filter','avfilter.lut3d','av.file='+file,'av.interp='+interp]
  vf=[] if case=='none' else ['-vf','lut3d=file='+file+':interp='+interp]
  run(F,'-v','error','-i','src.png',*vf,'-pix_fmt','rgb24','-frames:v','1','-update','1','ff.png','-y')
  data['ff']=decode('ff.png')
  row=res['cases'][case]={}
  row['direct_vs_source']=metric(data['ff'],pixels)
  for key,extra in [('default',[]),('rgba',['mlt_image_format=rgba']),('yuv422',['mlt_image_format=yuv422'])]:
   msg=melt(key,opts,extra)
   if 'libmltsox' in msg and not res['warnings']:res['warnings'].append('libmltsox')
   if msg.strip() and 'libmltsox' not in msg: print(msg[:300],file=sys.stderr)
   data[key]=decode(key+'01.png')
   P(key+'01.png').unlink()
   row[key+'_vs_ff']=metric(data[key],data['ff'])
   if case=='none':data[key+'ref']=data[key]
   row[key+'_vs_no_filter']=metric(data[key],data[key+'ref'])
  if case=='vg33':
   target=bytes(round(255*x) for i in range(0,len(pixels),3) for x in look([c/255 for c in pixels[i:i+3]]))
   res['vg33_vs_formula']={k:metric(data[k],target) for k in ('ff','default','rgba','yuv422')}
  if case=='trilinear':tri=data['ff']
  if case=='tetrahedral':res['tri_vs_tetra']=metric(tri,data['ff'])
 return res
try:
 print(json.dumps(test(),indent=2))
finally:
 os.chdir(L.parent)
 tmp.cleanup()
