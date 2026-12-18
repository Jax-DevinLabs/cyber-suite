# -*- coding: utf-8 -*-
"""_proto3d.py —— 验证3D投影渲染鲸鲨翻滚的可行性。临时原型。"""
import math
from PIL import Image, ImageDraw

def rot(p, ax, ay, az):
    x,y,z = p
    # 绕 Z (俯仰)
    x,y = x*math.cos(az)-y*math.sin(az), x*math.sin(az)+y*math.cos(az)
    # 绕 Y (偏航/翻滚主轴)
    x,z = x*math.cos(ay)+z*math.sin(ay), -x*math.sin(ay)+z*math.cos(ay)
    # 绕 X (滚转)
    y,z = y*math.cos(ax)-z*math.sin(ax), y*math.sin(ax)+z*math.cos(ax)
    return x,y,z

def proj(p, scale=1.0, depth=90):
    x,y,z = p
    f = depth/(depth+z+40) if depth+z+40>10 else 0.1
    return (120 + x*f*scale, 120 + y*f*scale, f)

# 鲸鲨骨架：沿 x 从头到尾的中心线，带一点自然 S 弯；每个骨架点带半径
spine = []
N = 26
for i in range(N):
    u = i/(N-1)                       # 0头 1尾
    x = (0.5-u)*76                    # 头在 +x
    y = math.sin(u*math.pi*1.6)*3.0   # 轻微 S 弯
    z = 0
    r = 6.5*math.sin(math.pi*min(1,u*1.05))**0.7 + 0.6  # 纺锤形，尾细
    if u>0.82: r = 2.2*(1-u)/0.18 + 0.4
    spine.append((x,y,z,r))

def render(ax, ay, az, path):
    im = Image.new("RGB",(240,240),(6,8,16)); d=ImageDraw.Draw(im)
    pts=[]
    for x,y,z,r in spine:
        X,Y,f = proj(rot((x,y,z),ax,ay,az))
        pts.append((X,Y,r*f))
    # 身体：沿骨架画多段，上缘亮下缘暗 —— 用每个截面法线方向的偏移简化
    for i in range(len(pts)-1):
        X0,Y0,R0 = pts[i]; X1,Y1,R1 = pts[i+1]
        # 体积：画粗线暗底 + 细线亮芯
        d.line([(X0,Y0),(X1,Y1)], fill=(20,90,115), width=max(2,int((R0+R1))))
        d.line([(X0,Y0-R0*0.35),(X1,Y1-R1*0.35)], fill=(120,240,255), width=2)
    # 尾鳍
    tx,ty,tr = pts[-1]
    d.line([(tx,ty),(tx-10,ty-7),(tx-6,ty),(tx-10,ty+7),(tx,ty)], fill=(90,220,255), width=2)
    # 眼
    hx,hy,hr = pts[2]
    d.ellipse((hx-2,hy-2,hx+2,hy+2), fill=(255,255,255))
    im.save(path)

# 翻滚序列：绕身体长轴(Y)转一整圈 + 俯仰(Z)摆动
for k in range(8):
    a = k*math.pi/4
    render(a*0.4, a, math.sin(a)*0.5, f"_proto3d_{k}.png")

# 拼图
out = Image.new("RGB",(4*240,2*240),(0,0,0))
for k in range(8):
    out.paste(Image.open(f"_proto3d_{k}.png"), ((k%4)*240,(k//4)*240))
out.save("docs/ref/bikini/_proto3d_montage.png")
print("saved")
