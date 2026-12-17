"""EXP-09: frozen geometry from the dev60 experiment; legacy direction is preserved."""
import statistics

def extent(b):
    xs,ys=zip(*b['points']); return min(xs),min(ys),max(xs),max(ys)


def columns_relaxed(boxes,sap):
    """Reorder only vertical fragments. Horizontal/mixed regions remain singleton.
    Do not delete, modify or merge text; no global fallback on a single ambiguous box.
    Complete-link center/overlap criterion limits merging adjacent columns.
    """
    orig,_=sap(boxes,'phai_sang_trai'); columns=[]
    for i,b in enumerate(orig):
        l,t,r,z=extent(b);w=r-l;h=z-t;cx=(l+r)/2
        item=(i,l,t,r,z,cx)
        if w<=0 or h<1.15*w or not b['doc']:
            columns.append({'vertical':False,'items':[item]});continue
        matches=[]
        for j,c in enumerate(columns):
            if not c['vertical']:continue
            compatible=True
            for _,al,at,ar,az,acx in c['items']:
                aw=ar-al;ah=az-at
                xo=max(0,min(r,ar)-max(l,al))/max(1e-8,min(w,aw))
                yo=max(0,min(z,az)-max(t,at))/max(1e-8,min(h,ah))
                if xo<.45 or abs(cx-acx)>.65*max(w,aw) or yo>.25:compatible=False;break
            if compatible:matches.append(j)
        if len(matches)==1:columns[matches[0]]['items'].append(item)
        else:columns.append({'vertical':True,'items':[item]})
    columns.sort(key=lambda c:-statistics.median(v[5] for v in c['items']))
    idx=[v[0] for c in columns for v in sorted(c['items'],key=lambda v:(v[2],v[4],v[0]))]
    assert sorted(idx)==list(range(len(orig)))
    return [orig[i] for i in idx],''.join(orig[i]['doc_text'] for i in idx),f'columns={len(columns)}; reordered={idx!=list(range(len(orig)))}'


def order_for_backend(boxes, huong, backend, sap):
    if getattr(backend, "ocr_profile", "baseline") == "exp09" and huong == "phai_sang_trai":
        return columns_relaxed(boxes, sap)
    ordered, text = sap(boxes, huong)
    return ordered, text, "original_order"
