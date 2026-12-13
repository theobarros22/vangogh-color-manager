# Códigos de 8 bits por stop e cinza 18 % para S-Log3, S-Log2, DJI D-Log e Rec.709.
# Fórmulas: Sony (S-Log3 Technical Summary; S-Log2 Technical Paper 2012), DJI (X9 D-Log/D-Gamut White Paper).
# Uso: python docs/research/codigos_por_stop.py
import math
def slog3(x):
    return (420+math.log10((x+0.01)/0.19)*261.5)/1023 if x>=0.01125 else (x*(171.2102946929-95)/0.01125+95)/1023
def slog(x):  # S-Log full-range normalized, x = scene reflection / 0.9
    return 0.432699*math.log10(x+0.037584)+0.616596+0.03
def slog2(x):
    x=x/0.9; v=slog(x*155/219)
    return (v*876+64)/1023   # legal range 10-bit code/1023
def dlog(x):
    return 6.025*x+0.0929 if x<=0.0078 else math.log10(x*0.9892+0.0108)*0.256663+0.584555
def r709(x):
    return 1.099*x**0.45-0.099 if x>=0.018 else 4.5*x
def r709legal(x):  # assume clip at 1.0
    return (min(r709(x),1)*876+64)/1023
curves={'S-Log3':slog3,'S-Log2':slog2,'D-Log (X9 wp)':dlog,'Rec.709':r709legal}
print("gray18 10bit codes:",{k:round(f(0.18)*1023,1) for k,f in curves.items()})
for k,f in curves.items():
    row=[]
    for s in [-6,-4,-2,0,2,4,6]:
        x=0.18*2**s
        d=(f(x*2**0.5)-f(x*2**-0.5))*255  # 8-bit codes per stop around s
        row.append(f"{s:+d}:{d:5.1f}")
    print(f"{k:14s}"," ".join(row))
# stops above gray to code 1023 (10b)
for k,f in [('S-Log3',slog3),('D-Log',dlog)]:  # S-Log2: o sensor corta antes da curva
    lo,hi=0.18,1e4
    for _ in range(100):
        m=(lo*hi)**.5
        (lo,hi)=(m,hi) if f(m)<1.0 else (lo,m)
    print(k,"stops above gray to clip:",round(math.log2(lo/0.18),2))
