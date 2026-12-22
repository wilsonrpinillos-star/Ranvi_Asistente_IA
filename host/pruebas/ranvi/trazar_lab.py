# Vectoriza la segunda referencia de Ranvi («Ranvi Lab»: cabello negro, gafas, sin barba)
import json, sys
from cargar import *
lab,n=etiquetar(tinta)
comp={}
for i in range(1,n+1):
    ys,xs=np.where(lab==i); comp[i]=(len(xs),xs.min(),xs.max(),ys.min(),ys.max(),xs.mean(),ys.mean())
principal=max(comp,key=lambda i:comp[i][0])
peq=[i for i in comp if i!=principal and comp[i][0]>=200]
def en(i,x0,x1,y0,y1): c=comp[i]; return x0<=c[5]<=x1 and y0<=c[6]<=y1
ceja_i=[i for i in peq if en(i,300,480,370,460)][0]
pup=sorted([i for i in peq if comp[i][0]<2500 and (en(i,380,460,490,580) or en(i,600,670,470,550))],key=lambda i:comp[i][5])
boca_i=[i for i in peq if en(i,380,650,700,820)][0]
assert len(pup)==2
# la ceja derecha está pegada al mechón: se corta
yy,xx=np.mgrid[0:H,0:W]
corte=(lab==principal)&(xx>=548)&(xx<=650)&(yy>=352)&(yy<=402)
quitar=(lab==principal)&(xx>=548)&(xx<=647)&(yy>=352)&(yy<=402)
ceja_d=corte
estatica=((lab==principal)&~quitar)
for i in peq:
    if i not in (ceja_i,boca_i)+tuple(pup) if False else i not in [ceja_i,boca_i]+pup: estatica|=(lab==i)
LADO=(comp[principal][4]-comp[principal][3])*1.045
CX=(comp[principal][1]+comp[principal][2])/2; CY=(comp[principal][3]+comp[principal][4])/2
nx=lambda x:(x-CX)/LADO+0.5
ny=lambda y:(y-CY)/LADO+0.5
exec(open('helpers.py').read())
def dilatar(m,r):
    f=m.copy()
    for _ in range(r):
        g=np.pad(f,1); f=sum(g[dy:dy+H,dx:dx+W] for dy in (0,1,2) for dx in (0,1,2))>0
    return f
def erosionar(m,r): return ~dilatar(~m,r)
tot=estatica|ceja_d|(lab==ceja_i)|(lab==boca_i)
R=14
cerrada=dilatar(tot,R)
fondo,nf=etiquetar(~cerrada)
# el fondo exterior es la componente que toca el borde
ext=set(np.unique(np.concatenate([fondo[0],fondo[-1],fondo[:,0],fondo[:,-1]])))-{0}
exterior=np.isin(fondo,list(ext))
sil_m=erosionar(~exterior,R)|tot
sil_l=lazos_norm(sil_m,tol=0.9,minimo=2000)
silueta=max(sil_l,key=lambda l:abs(area(l)))
tinta_l=lazos_norm(estatica,tol=0.6)
cejas=[lazos_norm(lab==ceja_i,tol=0.5),lazos_norm(ceja_d,tol=0.5)]
cc=[(nx(comp[ceja_i][5]),ny(comp[ceja_i][6])), (nx(xx[ceja_d].mean()),ny(yy[ceja_d].mean()))]
boca=lazos_norm(lab==boca_i,tol=0.5)
cubre=lazos_norm(dilatar(lab==boca_i,22),tol=1.0,minimo=500)
bc=(nx(comp[boca_i][5]),ny(comp[boca_i][6]))
bx0,bx1=nx(comp[boca_i][1]),nx(comp[boca_i][2])
def cajap(i):
    c=comp[i]; return dict(cx=nx((c[1]+c[2])/2+.5),cy=ny((c[3]+c[4])/2+.5),rx=(c[2]-c[1]+1)/2/LADO,ry=(c[4]-c[3]+1)/2/LADO)
pupilas=[cajap(i) for i in pup]
grosor=17.0/LADO
d=dict(silueta=silueta,tinta=tinta_l,cejas=cejas,cejasCentro=cc,boca=boca,cubre=cubre,bocaCentro=bc,bocaAncho=(bx1-bx0),pupilas=pupilas,grosor=grosor)
def lt(ls): return "|".join(" ".join("%g,%g"%(round(x,4),round(y,4)) for x,y in l) for l in ls)
sw=["// GENERADO por host/pruebas/ranvi/trazar_lab.py a partir de ranvi_lab.png. No editar a mano.",
"// Trazos de «Ranvi Lab» (cabello negro y gafas) en un cuadrado unidad (x, y de 0 a 1; y hacia abajo). Lazos separados por «|».",
"import CoreGraphics","","enum RanviLabTrazos {",
'    static let silueta = "%s"'%lt([silueta]),'    static let tinta = "%s"'%lt(tinta_l),
'    static let bocaLinea = "%s"'%lt(boca),'    static let bocaCubre = "%s"'%lt(cubre),
'    static let cejas = ["%s", "%s"]'%(lt(cejas[0]),lt(cejas[1])),
"    static let cejasCentro: [CGPoint] = [%s]"%", ".join("CGPoint(x: %g, y: %g)"%(round(a,4),round(b,4)) for a,b in cc),
"    static let bocaCentro = CGPoint(x: %g, y: %g)"%(round(bc[0],4),round(bc[1],4)),
"    static let bocaAncho: CGFloat = %g"%round(bx1-bx0,4),
"    static let pupilas: [CGRect] = [%s]"%", ".join("CGRect(x: %g, y: %g, width: %g, height: %g)"%(p['cx']-p['rx'],p['cy']-p['ry'],2*p['rx'],2*p['ry']) for p in pupilas),
"    static let grosor: CGFloat = %g"%round(grosor,4),"}"]
open('RanviLabTrazos.swift','w').write("\n".join(sw)+"\n")
def d_svg(ls):
    out=[]
    for l in ls:
        pts=[(x*100,y*100) for x,y in l]
        m=lambda p,q:((p[0]+q[0])/2,(p[1]+q[1])/2)
        a0=m(pts[-1],pts[0]); s="M%.2f %.2f"%a0
        for i,p in enumerate(pts):
            q=m(p,pts[(i+1)%len(pts)]); s+="Q%.2f %.2f %.2f %.2f"%(p[0],p[1],q[0],q[1])
        out.append(s+"Z")
    return "".join(out)
js=dict(silueta=d_svg([silueta]),tinta=d_svg(tinta_l),cejas=[d_svg(c) for c in cejas],cejasCentro=[[a*100,b*100] for a,b in cc],
 bocaLinea=d_svg(boca),bocaCubre=d_svg(cubre),bocaCentro=[bc[0]*100,bc[1]*100],bocaAncho=(bx1-bx0)*100,
 pupilas=[{k:v*100 for k,v in p.items()} for p in pupilas],grosor=grosor*100)
open('RT_lab.json','w').write(json.dumps(js,separators=(',',':')))
# vista de comprobación
import base64
svg='<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100" width="600" height="600"><rect width="100" height="100" fill="#222"/><path d="%s" fill="#fff" stroke="#EDEAE4" stroke-width="1.2"/><path d="%s" fill="#0B0B0B" fill-rule="evenodd"/><path d="%s" fill="#0B0B0B"/>%s%s</svg>'%(js['silueta'],js['tinta'],js['bocaLinea'],"".join('<path d="%s" fill="#0B0B0B"/>'%c for c in js['cejas']),"".join('<ellipse cx="%s" cy="%s" rx="%s" ry="%s"/>'%(p['cx'],p['cy'],p['rx'],p['ry']) for p in js['pupilas']))
open('prueba.svg','w').write(svg)
print("silueta",len(silueta),"tinta lazos",len(tinta_l),[len(l) for l in tinta_l],"pup",pupilas,"bc",bc)
