import struct, time, math
# live touch paint: touch events and the framebuffer are both in the panel's native frame
stride=int(open("/sys/class/graphics/fb0/stride").read()); h=720
fb=open("/dev/fb0","r+b"); fb.write(bytes(stride*h)); fb.flush()
ev=open("/dev/input/event1","rb"); u=v=None; down=False; t0=time.time(); n=0
cols=[(255,60,60),(60,255,60),(80,140,255),(255,230,0),(255,255,255)]
def dot(cu,cv,col,r=14):
    for dv in range(-r,r+1):
        dx=int(math.sqrt(r*r-dv*dv))
        y_n=cu                                  # native y
        for du in range(-dx,dx+1):
            x=cu+du; y=cv+dv
            if 0<=x<720 and 0<=y<720:
                fb.seek(y*stride+x*4); fb.write(bytes((col[2],col[1],col[0],255)))
while time.time()-t0<90:
    d=ev.read(24)
    _,_,typ,code,val=struct.unpack("llHHi",d)
    if typ==3 and code in (0,53): u=val
    elif typ==3 and code in (1,54): v=val
    elif typ==1 and code==330: down=bool(val); n+=down
    elif typ==0 and down and u is not None and v is not None:
        dot(u,v,cols[n%len(cols)]); fb.flush()
