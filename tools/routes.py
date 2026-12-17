"""Marked trails: OpenStreetMap route relations (hiking, MTB, bicycle, 4x4) with name, colour, length and line."""
import json, math, os, re, collections
import osmium, shapely
from shapely import STRtree, LineString, MultiLineString
import net
KIND = {'hiking': 'h', 'foot': 'h', 'walking': 'h', 'mtb': 'm', 'bicycle': 'b', 'horse': 'e', '4wd': 'c', 'offroad': 'c', 'motor_vehicle': 'c', 'motorcar': 'c', 'atv': 'c'}
HEX = {'red', 'blue', 'green', 'black', 'orange', 'purple', 'white', 'yellow', 'brown'}
HE = {'red': 'אדום', 'blue': 'כחול', 'green': 'ירוק', 'black': 'שחור', 'orange': 'כתום', 'purple': 'סגול', 'white': 'לבן', 'yellow': 'צהוב', 'brown': 'חום'}
SIDE = re.compile(r'alternat|excursion|approach|connection|link|detour|shortcut', re.I)
REL = {}; CH = {}; of = collections.defaultdict(list); geom = {}; meta = {}
class Pre(osmium.SimpleHandler):
    def relation(self, r):
        t = dict(r.tags)
        if t.get('type') not in ('route', 'superroute'): return
        CH[r.id] = [(m.type, m.ref, m.role) for m in r.members]
        if t.get('route') in KIND and t.get('state') not in ('proposed', 'abandoned') and t.get('abandoned') != 'yes': REL[r.id] = t
def ways_of(i, deep=0, seen=None):
    seen = seen if seen is not None else set(); o = []
    for ty, ref, role in CH.get(i, ()):
        if ty == 'w': o.append((ref, bool(SIDE.search(role or ''))))
        elif ty == 'r' and deep < 4 and ref not in seen: seen.add(ref); o += ways_of(ref, deep + 1, seen)
    return o
def colour(t):
    s = t.get('osmc:symbol', '').split(':')
    for c in (t.get('colour', '').lower(), s[0]):
        if c in HEX: return c
    return ''
def prepare(src):
    Pre().apply_file(src)
    for i in REL:
        for w, _ in ways_of(i):
            if i not in of[w]: of[w].append(i)
def add(wid, t, pts):
    geom[wid] = pts; k = net.kind(t) if 'highway' in t else None; s = t.get('surface', '')
    hard = bool(net.HARD.match(s)) if s else t.get('highway') not in ('track', 'path', 'bridleway')
    meta[wid] = (not hard, k is not None)
def extra(wid, tags):
    """what the planner needs to know about a way that is part of a marked trail"""
    R = of.get(wid)
    if not R: return {}
    k = {KIND[REL[i]['route']] for i in R}; o = {'mk': ('h' if k & {'h', 'c'} else '') + ('b' if k & {'m', 'b'} else ''), 'rel': R[:6]}
    if 'colour' not in tags and 'osmc:symbol' not in tags:
        c = next((colour(REL[i]) for i in sorted(R, key=lambda i: KIND[REL[i]['route']] != 'h') if colour(REL[i])), '')
        if c: o['colour'] = c
    return o
D = net.dist
def stitch(W):
    """ways in relation order -> as few continuous lines as possible; small gaps (a road crossing) are closed"""
    rest = [list(w) for w in W]; parts = []
    while rest:
        c = rest.pop(0)
        if rest and c[-1] not in (rest[0][0], rest[0][-1]) and c[0] in (rest[0][0], rest[0][-1]): c.reverse()
        for turn in (0, 1):
            while True:
                i = next((i for i, w in enumerate(rest) if w[0] == c[-1] or w[-1] == c[-1]), None)
                if i is None: break
                w = rest.pop(i); c += (w if w[0] == c[-1] else w[::-1])[1:]
            c.reverse()
        parts.append(c)
    while len(parts) > 1:
        b = min(((D(p[x], q[y]), i, j, x, y) for i, p in enumerate(parts) for j, q in enumerate(parts) if j > i for x in (0, -1) for y in (0, -1)), default=None) if len(parts) < 150 else None
        if not b or b[0] > 80: break
        _, i, j, x, y = b; q = parts.pop(j); p = parts[i]
        parts[i] = (p if x else p[::-1]) + (q[::-1] if y else q) if x else (q if y else q[::-1]) + p
    ln = lambda p: sum(map(D, p, p[1:]))
    return sorted(parts, key=ln, reverse=True)
def write(OUT, towns):
    J = lambda n: json.load(open(f'{OUT}/{n}.json')); Z = []
    for t, R in J('zones'): Z.append((8, net.poly(R)))
    for z, R in J('ab'): Z.append((2 if z == 'A' else 4, net.poly(R)))
    for f in J('barrier'): Z.append((1, LineString([(y, x) for x, y in net.un(f)])))
    Z = [z for z in Z if z[1] is not None and not z[1].is_empty]; T = STRtree([z[1] for z in Z]) if Z else None
    L = []; rep = collections.Counter()
    for i, t in REL.items():
        seen = set(); ids = []
        for w, side in ways_of(i):
            if w in geom and w not in seen: seen.add(w); ids.append((w, side))
        rep['trail relations'] += 1
        if not ids: rep['trails without a line here'] += 1; continue
        main = [w for w, s in ids if not s] or [w for w, s in ids]
        ln = {w: sum(map(D, geom[w], geom[w][1:])) for w in main}; tot = sum(ln.values()); k = KIND[t['route']]
        dirt = sum(v for w, v in ln.items() if meta[w][0]) / tot if tot else 0; car = sum(v for w, v in ln.items() if meta[w][1]) / tot if tot else 0
        if tot < 300 or (k in 'bm' and dirt < .35) or dirt < .1: rep['trails skipped (short or paved)'] += 1; continue
        P = [p for n, p in enumerate(stitch([geom[w] for w in main])) if n == 0 or sum(map(D, p, p[1:])) > 250]
        fl = 0
        if T:
            g = MultiLineString([LineString([(y, x) for x, y in p]) for p in P])
            for j in T.query(g, predicate='intersects'): fl |= Z[j][0]
        s = P[0][0]; c = colour(t)
        near = min(((y - s[0] / 1e6) ** 2 + ((x - s[1] / 1e6) * .85) ** 2, n) for n, y, x, p in towns) if towns else (9, '')
        near = near[1] if near[0] < .14 ** 2 else ''
        n = (t.get('name:he') or t.get('name') or '').strip(); own = bool(n)
        if not n: n = {'h': 'שביל', 'c': 'מסלול רכב', 'e': 'מסלול רכיבה', 'm': 'סינגל', 'b': 'מסלול אופניים'}[k] + (' ' + HE[c] if c and k == 'h' else '') + (f' {t["ref"]}' if t.get('ref') else '') + (' ליד ' + near if near else '')
        q = [x for p in P for x in p]; a = [x[0] for x in q]; b = [x[1] for x in q]
        G = [net.flat([(round(x), round(y)) for y, x in LineString([(y, x) for x, y in p]).simplify(35).coords]) for p in P]
        e5 = lambda v: round(v / 10)
        L.append(([i, n, k, c, near, round(tot), round(dirt * 100), round(car * 100), fl, e5(s[0]), e5(s[1]), [e5(min(a)), e5(min(b)), e5(max(a)), e5(max(b))], (t.get('operator') or '')[:40], len(P), int(own)], G))
        rep['trails ' + k] += 1; rep['marked trail km'] += tot / 1000
        if car >= .9: rep['trails open to vehicles'] += 1
    L.sort(key=lambda x: (x[0][9] // 15000, x[0][10] // 15000, x[0][0])); os.makedirs(OUT + '/m', exist_ok=True); S = 40
    dump = lambda n, o: json.dump(o, open(f'{OUT}/{n}.json', 'w'), ensure_ascii=False, separators=(',', ':'))
    dump('routes', {'s': S, 'r': [x[0] for x in L]})
    for i in range(0, len(L), S): dump(f'm/{i // S}', [x[1] for x in L[i:i + S]])
    rep['marked trail km'] = round(rep['marked trail km']); return dict(rep), [x[0] for x in L]
