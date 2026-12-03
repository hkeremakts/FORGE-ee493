from .nonlinear_least_squares import solve as nonlinear

def solve(anchors,ranges,height,initial,variances,**kwargs):
    return nonlinear(anchors,ranges,height,initial,variances=variances,robust=True,**kwargs)
