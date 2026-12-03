"""Small symmetric matrix operations; condition diagnostic is for squared-range geometry."""
import math

def inverse2(a,b,c,max_condition=1e5):
    trace=a+c; delta=math.hypot(a-c,2*b)
    hi=(trace+delta)/2; lo=(trace-delta)/2
    if lo<=1e-12 or hi/lo>max_condition: raise ValueError('singular or poorly conditioned geometry')
    det=a*c-b*b
    return (c/det,-b/det,a/det),hi/lo

def matvec(matrix,x,y):
    a,b,c=matrix
    return a*x+b*y,b*x+c*y

def geometry(anchors,max_condition=1e5):
    x0,y0,_=anchors[0]
    rows=[(2*(x-x0),2*(y-y0)) for x,y,z in anchors[1:]]
    inv,condition=inverse2(sum(x*x for x,y in rows),sum(x*y for x,y in rows),sum(y*y for x,y in rows),max_condition)
    return rows,inv,condition
