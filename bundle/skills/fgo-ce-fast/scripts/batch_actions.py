"""Compile one reviewed material page to Portal taps ending before submission."""
def bundle(points, *, reviewed_count, canvas=(720,332), open_confirmation=True):
    if canvas != (720,332):
        raise ValueError("reference layout mismatch")
    if not isinstance(points,(list,tuple)) or type(reviewed_count) is not int:
        raise ValueError("reviewed point list required")
    if len(points)!=reviewed_count or not 1<=reviewed_count<=20:
        raise ValueError("invalid reviewed count")
    used=set()
    steps=[]
    for p in points:
        if not isinstance(p,(list,tuple)) or len(p)!=2:
            raise ValueError("invalid point")
        x,y=p
        if type(x) is not int or type(y) is not int or not (103<=x<=519 and 85<=y<=320):
            raise ValueError("not a material grid position")
        if (x,y) in used:
            raise ValueError("duplicate slot")
        used.add((x,y))
        steps.append((x,y,.15))
    if open_confirmation:
        # These open the preview and confirmation sheet. Never press its Decide.
        steps.extend([(622,296,1.35),(631,296,.65)])
    return steps
