"""Bounded damped Gauss-Newton; weights are inverse range variance."""
import math
import time
from .geometry_analysis import inverse2,matvec

def solve(anchors,ranges,height,initial,variances=None,robust=False,max_iterations=15,time_budget_ms=5):
    start=time.perf_counter(); x,y=initial
    variances=variances or [1.]*len(ranges)
    converged=False
    def cost(px,py):
        total=0
        for a,r,v in zip(anchors,ranges,variances):
            e=(math.sqrt((px-a[0])**2+(py-a[1])**2+(height-a[2])**2)-r)/math.sqrt(v)
            total+=e*e if not robust or abs(e)<=1.5 else 3*abs(e)-2.25
        return total
    for iteration in range(max_iterations):
        if (time.perf_counter()-start)*1000>time_budget_ms: break
        a=b=c=gx=gy=0.
        for (ax,ay,az),r,v in zip(anchors,ranges,variances):
            d=max(1e-9,math.sqrt((x-ax)**2+(y-ay)**2+(height-az)**2))
            jx,jy=(x-ax)/d,(y-ay)/d; residual=d-r
            weight=1/v
            if robust: weight*=min(1.,1.5*math.sqrt(v)/max(abs(residual),1e-12))
            a+=weight*jx*jx; b+=weight*jx*jy; c+=weight*jy*jy
            gx+=weight*jx*residual; gy+=weight*jy*residual
        inv,_=inverse2(a+1e-8,b,c+1e-8,1e10)
        dx,dy=matvec(inv,gx,gy)
        if math.hypot(dx,dy)<1e-7: converged=True; break
        before=cost(x,y); step=1.
        for _ in range(10):
            if cost(x-step*dx,y-step*dy)<=before: break
            step*=.5
        else: break
        x-=step*dx; y-=step*dy
    return (x,y),converged,iteration+1
