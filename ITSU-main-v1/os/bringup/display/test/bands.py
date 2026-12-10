import sys
w=h=720; stride=int(open("/sys/class/graphics/fb0/stride").read())
mode=sys.argv[1]
cols=[(150,0,0),(0,130,0),(0,0,170)]
def px(r,g,b): return bytes((b,g,r,255))
rows=[]
if mode=="h":
    for y in range(h):
        c=cols[min(2,y*3//h)]
        line=bytearray(px(*c)*w)
        if y<8: line=bytearray(px(255,255,255)*w)            # white line at very top
        rows.append(line+bytes(stride-w*4))
else:
    line=bytearray()
    for x in range(w):
        c=cols[min(2,x*3//w)]
        if x<8: c=(255,255,255)                               # white line at very left
        line+=px(*c)
    rows=[line+bytes(stride-w*4)]*h
open("/dev/fb0","wb").write(b"".join(rows))
