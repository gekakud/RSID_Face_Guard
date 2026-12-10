w=h=720; stride=int(open("/sys/class/graphics/fb0/stride").read())
def px(r,g,b): return bytes((b,g,r,255))
out=bytearray()
for y in range(h):
    row=bytearray()
    for x in range(w):
        # quadrant tints (dim)
        c=(110,0,0) if (y<360 and x<360) else (0,100,0) if y<360 else (0,0,130) if x<360 else (70,70,70)
        if x%60<3 or y%60<3: c=(200,200,200)                     # grid
        if abs(x-360)<4 or abs(y-360)<4: c=(255,255,255)        # center cross
        if 40<=y<=140 and abs(x-360) <= (y-40)//2: c=(255,220,0)  # up-arrow at top center
        if (170<=x<190 and 170<=y<290) or (170<=x<250 and 270<=y<290): c=(0,255,255)  # "L" top-left
        row+=px(*c)
    row+=bytes(stride-len(row)); out+=row
open("/dev/fb0","wb").write(out)
