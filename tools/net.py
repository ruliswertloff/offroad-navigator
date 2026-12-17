"""Country-wide network for long vehicle routes: junctions and the dirt roads / roads between them, made from the tiles in data/."""
import json, math, os, re, collections, functools, glob, sys
import shapely
from shapely import STRtree, LineString, Polygon
HARD = re.compile(r'^(asphalt|paved|concrete|paving_stones|sett|cobblestone|bricks|metal|chipseal|tartan)')
NO = re.compile(r'^(no|private|military|forestry|agricultural|customers|permit)$')
no = lambda v: bool(NO.match(v or ''))
def un(f):
    a = b = 0; o = []
    for i in range(0, len(f), 2): a += f[i]; b += f[i + 1]; o.append((a, b))
    return o
def flat(p):
    o = []; a = b = 0
    for x, y in p: o += [x - a, y - b]; a, b = x, y
    return o
def dist(p, q): return math.hypot((p[0] - q[0]) * .11132, (p[1] - q[1]) * .11132 * math.cos(math.radians(p[0] / 1e6)))
def grade(t):
    """how rough a dirt road is: tracktype, raised by smoothness; 0 when the map does not say"""
    g = re.match(r'grade([1-5])$', t.get('tracktype', '')); s = {'bad': 2, 'very_bad': 3, 'horrible': 4, 'very_horrible': 5}.get(t.get('smoothness'), 0)
    return max(int(g[1]) if g else 0, s, 3 if t.get('4wd_only') == 'yes' else 0)
def poly(R):
    P = [shapely.make_valid(Polygon([(y, x) for x, y in r])) for r in map(un, R) if len(r) > 3]
    return functools.reduce(lambda a, b: a.symmetric_difference(b), P) if P else None
def kind(t):
    """(road?, cost x10, grade 0-5 with 0 unknown, marked?) or None when a vehicle may not use it"""
    acc = t.get('motor_vehicle') or t.get('motorcar') or t.get('vehicle'); h = t['highway']
    if no(acc) or (not acc and no(t.get('access'))): return None
    s = t.get('surface'); paved = bool(s and HARD.match(s)); g = grade(t); m = int('h' in t.get('mk', '') or 'colour' in t or 'osmc:symbol' in t)
    if h == 'track':
        if re.match(r'^(impassable|very_horrible)$', t.get('smoothness', '')): return None
        if paved: return (1, 10, 0, 0)
        return (0, (13 if g == 5 else 11 if g == 4 else 10) - m, g, m)
    if h in ('path', 'footway', 'bridleway', 'cycleway', 'steps'): return None
    if h in ('unclassified', 'service') and s and not paved: return (0, 12 - m, g, m)
    if h == 'service': return None
    return (1, 10 if h not in ('residential', 'living_street') else 12, 0, 0)

def write(D):
    J = lambda n: json.load(open(f'{D}/{n}.json')); idx = J('index'); seen = set(); adj = collections.defaultdict(dict); shut = set()
    for k in idx['tiles']:
        T = [J('t' + k)] + ([J('r' + k)] if k in idx['roads'] else [])
        for la, lo, t in T[0]['p']:
            if 'barrier' in t and (no(t.get('access')) or t.get('locked') == 'yes' or t['barrier'] == 'border_control'): shut.add((la, lo))
        for x in T:
            kd = [kind(t) for t in x['tags']]
            for i, g, f in x['w']:
                if i in seen or not kd[g]: continue
                seen.add(i); r, c, gr, mk = kd[g]; ow = x['tags'][g].get('oneway'); p = un(f)
                if ow == '-1': p.reverse()
                o = 1 if r and ow in ('yes', '-1') else 0
                for a, b in zip(p, p[1:]):
                    if a == b: continue
                    e = (r, c, o, 1, gr, mk); cur = adj[a].get(b)            # road?, cost, oneway, forward
                    if cur is None or cur[:2] > e[:2]: adj[a][b] = e; adj[b][a] = (r, c, o, 0, gr, mk)
    for n in shut:
        for m in adj.pop(n, {}): adj[m].pop(n, None)
    q = [n for n in adj if len(adj[n]) == 1]                          # dead ends are left to the local planner
    while q:
        n = q.pop()
        if len(adj.get(n, ())) != 1: continue
        m = next(iter(adj[n])); del adj[n]; adj[m].pop(n, None)
        if len(adj[m]) == 1: q.append(m)
    def through(n):
        if len(adj[n]) != 2: return False
        (a, x), (b, y) = adj[n].items()
        return x[0] == y[0] and x[2] == y[2] and x[4:] == y[4:] and (not x[2] or x[3] != y[3])
    E = []; done = set()
    def walk(a, b):
        p = [a, b]; e = adj[a][b]; L = dist(a, b); C = L * e[1]; done.add((a, b)); done.add((b, a))
        while through(b) and b != p[0]:
            c = next(x for x in adj[b] if x != a); f = adj[b][c]; l = dist(b, c); L += l; C += l * f[1]; done.add((b, c)); done.add((c, b)); p.append(c); a, b = b, c
        if e[2] and not e[3]: p.reverse()
        E.append([p, L, C / L if L else 10, e[0], e[2], e[4] << 6 | e[5] << 5])
    for n in adj:
        if adj[n] and not through(n):
            for m in list(adj[n]):
                if (n, m) not in done: walk(n, m)
    Z = [(16 if t.get('military') == 'minefield' or t.get('hazard') == 'minefield' else 2, poly(R)) for t, R in J('zones')] + [(4 if z == 'A' else 8, poly(R)) for z, R in J('ab')] + [(32, LineString([(y, x) for x, y in un(f)])) for f in J('barrier')]
    Z = [z for z in Z if z[1] is not None and not z[1].is_empty]
    lines = [LineString([(y, x) for x, y in e[0]]) for e in E]; fl = [0] * len(E)
    if lines and Z:
      for i, j in zip(*STRtree([z[1] for z in Z]).query(lines, predicate='intersects')): fl[i] |= Z[j][0]
    K = [i for i in range(len(E)) if not fl[i] & 48 and E[i][0][0] != E[i][0][-1]]
    par = {}
    def root(x):
        while par.setdefault(x, x) != x: par[x] = par[par[x]]; x = par[x]
        return x
    for i in K: par[root(E[i][0][0])] = root(E[i][0][-1])
    tot = collections.Counter()
    for i in K: tot[root(E[i][0][0])] += E[i][1]
    K = [i for i in K if tot[root(E[i][0][0])] > 8000]
    K.sort(key=lambda i: (E[i][0][0][0] // 70000, E[i][0][0][1] // 70000)); N = {}; nodes = []
    def node(p):
        if p not in N: N[p] = len(nodes); nodes.append(p)
        return N[p]
    A, B, L, F, C = [], [], [], [], []; G = []
    for i in K:
        p, l, c, r, o, x = E[i]; A.append(node(p[0])); B.append(node(p[-1])); L.append(round(l)); C.append(round(c)); F.append(r | (fl[i] & 14) | (16 if o else 0) | x)
        s = LineString([(y, x) for x, y in p]).simplify(15); G.append(flat([(round(x), round(y)) for y, x in s.coords]))
    d = lambda v: [x - y for x, y in zip(v, [0] + v[:-1])]
    S = 1500; os.makedirs(D + '/g', exist_ok=True); dump = lambda n, o: json.dump(o, open(f'{D}/{n}.json', 'w'), separators=(',', ':'))
    dump('net', {'s': S, 'la': d([p[0] for p in nodes]), 'lo': d([p[1] for p in nodes]), 'a': d(A), 'b': [y - x for x, y in zip(A, B)], 'l': L, 'f': F, 'c': C})
    for i in range(0, len(G), S): dump(f'g/{i // S}', G[i:i + S])
    return {'net junctions': len(nodes), 'net links': len(G), 'net dirt km': round(sum(l for l, f in zip(L, F) if not f & 1) / 1000), 'net road km': round(sum(l for l, f in zip(L, F) if f & 1) / 1000), 'net marked km': round(sum(l for l, f in zip(L, F) if f & 32) / 1000), 'net graded km': round(sum(l for l, f in zip(L, F) if not f & 1 and f >> 6) / 1000)}
if __name__ == '__main__': print(write(sys.argv[1]))
