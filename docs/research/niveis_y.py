# Mede a luma de dois quadros (abaixo de 16, acima de 235, no teto, percentis).
# Uso: python docs/research/niveis_y.py clipe.MP4 8|10   (bits do arquivo; quadros 4K)
import subprocess,sys,numpy as np
f,bits=sys.argv[1],int(sys.argv[2])
w,h=3840,2160
fmt='gray10le' if bits==10 else 'gray'
for t in ['1','2']:
    raw=subprocess.run(['ffmpeg','-v','error','-ss',t,'-i',f,'-frames:v','1','-vf','extractplanes=y','-f','rawvideo','-pix_fmt',fmt,'-'],capture_output=True).stdout
    y=np.frombuffer(raw,np.uint16 if bits==10 else np.uint8).astype(float)
    sc=4 if bits==10 else 1
    lo,hi,top=16*sc,235*sc,(255*sc if bits==8 else 1019)
    u=len(np.unique(y))
    print(f"{f} t={t}s: <16:{(y<lo).mean()*100:.2f}%  >235:{(y>hi).mean()*100:.2f}%  no topo(>= {top}):{(y>=top).mean()*100:.2f}%  níveis Y distintos:{u}  p1={np.percentile(y,1)/sc:.0f} p50={np.percentile(y,50)/sc:.0f} p99={np.percentile(y,99)/sc:.0f} (escala 8 bits)")
