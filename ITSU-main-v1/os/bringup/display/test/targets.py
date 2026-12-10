import math
w=h=720; stride=int(open("/sys/class/graphics/fb0/stride").read())
# viewer (u,v) -> native fb (x,y): x = 719 - v, y = u   (panel mounted right-side-up)
tg=[((360,90),(255,0,0)),((630,360),(0,255,0)),((360,630),(0,90,255)),((90,360),(255,230,0)),((360,360),(255,255,255))]
nat=[((719-v,u),c) for (u,v),c in tg]
buf=bytearray(stride*h)
for y in range(h):
    for (tx,ty),(r,g,b) in nat:
        dy=y-ty
        if abs(dy)<=45:
            dx=int(math.sqrt(45*45-dy*dy))
            for x in range(max(0,tx-dx),min(w,tx+dx+1)):
                o=y*stride+x*4; buf[o:o+4]=bytes((b,g,r,255))
open("/dev/fb0","wb").write(buf)
