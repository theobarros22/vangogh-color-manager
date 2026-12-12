# SPDX-License-Identifier: Apache-2.0
"""Sonda de profundidade para Windows. Use somente uma distribuição confiável."""
import sys,os,tempfile,subprocess,json,struct,hashlib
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

def main():
 W,H=1024,64
 P('profile').write_text('description=Probe\nframe_rate_num=25\nframe_rate_den=1\nwidth=1024\nheight=64\nprogressive=1\nsample_aspect_num=1\nsample_aspect_den=1\ndisplay_aspect_num=16\ndisplay_aspect_den=1\ncolorspace=709\n','ascii')
 ramp=[min(940,max(64,x)) for x in range(W)]
 P('input.yuv').write_bytes(struct.pack('<1024H',*ramp)*H+struct.pack('<H',512)*W*H*2)
 run(F,'-v','error','-f','rawvideo','-pix_fmt','yuv444p10le','-s','1024x64','-r','25','-i','input.yuv','-color_range','tv','-colorspace','bt709','-c:v','ffv1','ref.mkv')
 P('id.cube').write_text('LUT_3D_SIZE 2\n'+''.join(f'{i%2} {i//2%2} {i//4}\n' for i in range(8)),'ascii')
 P('inv.cube').write_text('LUT_3D_SIZE 2\n'+''.join(f'{1-i%2} {1-i//2%2} {1-i//4}\n' for i in range(8)),'ascii')
 results={}
 for k in ['ref','default','yuv422','rgba','rgba64','yuv444p10']:
  for lut in ['', 'id', 'inv']:
   if k=='ref' and lut:continue
   name=k+('_'+lut if lut else '')+'.mkv'
   opt=['-filter','avfilter.lut3d','av.file='+lut+'.cube','av.interp=tetrahedral'] if lut else []
   fmt=[] if k=='default' else ['mlt_image_format='+k]
   if k!='ref':
    msg=run(M,'-profile',L/'profile','avformat:ref.mkv','in=0','out=0',*opt,'-consumer','avformat:'+name,'f=matroska','vcodec=ffv1','g=1','bf=0','coder=1','context=1','pix_fmt=yuv444p10le','an=1','real_time=-1','threads=1',*fmt)
    for line in msg.splitlines():
     if line.strip() and 'libmltsox' not in line:print(k,line[:160],file=sys.stderr)
   typ=run(B/'ffprobe.exe','-v','error','-select_streams','v:0','-show_entries','stream=pix_fmt,color_space,color_range,codec_name','-of','json',name)
   stream=json.loads(typ)['streams'][0]
   assert stream['pix_fmt']=='yuv444p10le'
   raw=subprocess.check_output([F,'-v','error','-i',name,'-frames:v','1','-f','rawvideo','-pix_fmt','yuv444p10le','-'],env=env,timeout=30)
   assert len(raw)==W*H*6
   y=struct.unpack('<1024H',raw[:2048])[64:941]
   dif=[abs(a-b) for a,b in zip(y,range(940,63,-1) if lut=='inv' else range(64,941))]
   assert lut!='inv' or y[0]>y[-1]
   results[name]=dict(stream=stream,levels=len(set(y)),peak=max(dif),mae=round(sum(dif)/len(dif),4),sha256=hashlib.sha256(raw).hexdigest())
 return results
try:
 print(json.dumps(main(),indent=2))
finally:
 os.chdir(L.parent)
 tmp.cleanup()
