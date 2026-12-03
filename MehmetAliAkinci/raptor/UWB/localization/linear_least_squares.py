from .geometry_analysis import geometry,matvec

def prepare(anchors,tag_height,max_condition=1e5):
    rows,inv,condition=geometry(anchors,max_condition)
    x0,y0,z0=anchors[0]
    offsets=[x*x+y*y-x0*x0-y0*y0+(z-tag_height)**2-(z0-tag_height)**2 for x,y,z in anchors[1:]]
    projection=[matvec(inv,*row) for row in rows]
    return offsets,projection,condition

def evaluate(prepared,ranges):
    offsets,projection,_=prepared
    rhs=[ranges[0]**2-r*r+offset for r,offset in zip(ranges[1:],offsets)]
    return tuple(sum(p[axis]*b for p,b in zip(projection,rhs)) for axis in (0,1))

def solve(anchors,ranges,tag_height=0,max_condition=1e5):
    return evaluate(prepare(anchors,tag_height,max_condition),ranges)
