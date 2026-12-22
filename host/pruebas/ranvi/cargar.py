import numpy as np, math
from PIL import Image
import os
SRC=os.path.join(os.path.dirname(os.path.abspath(__file__)),'ranvi_lab_ref.jpg')
S=4
im=Image.open(SRC).convert('L').crop((268-15,503-15,452+15,723+15))
im=im.resize((im.width*S,im.height*S),Image.LANCZOS)
a=np.array(im).astype(np.float32)
H,W=a.shape
tinta=a<128
def etiquetar(m):
    lab=np.zeros(m.shape,np.int32); n=0
    ys,xs=np.nonzero(m)
    for y,x in zip(ys,xs):
        if lab[y,x]: continue
        n+=1; lab[y,x]=n; pila=[(y,x)]
        while pila:
            cy,cx=pila.pop()
            for dy in (-1,0,1):
                for dx in (-1,0,1):
                    yy,xx=cy+dy,cx+dx
                    if 0<=yy<m.shape[0] and 0<=xx<m.shape[1] and m[yy,xx] and not lab[yy,xx]:
                        lab[yy,xx]=n; pila.append((yy,xx))
    return lab,n
