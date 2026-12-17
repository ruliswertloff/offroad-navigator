"""Place, business, street and house-number search index, cut into small files by the first letters of every word."""
import json, math, os, re, collections
KEYS = ('amenity','shop','office','craft','tourism','historic','leisure','healthcare','natural','man_made','railway','aeroway','club','place','emergency','industrial')
SKIP = {'parking_space','bench','waste_basket','recycling','vending_machine','tree','tree_row','switch','level_crossing','crossing','signal','milestone','buffer_stop','street_lamp','surveillance','rail','abandoned','pitch','garden','fire_hydrant','letter_box','post_box','quarter_block'}
TOWN = {'city': 5, 'town': 4, 'village': 3, 'suburb': 2, 'neighbourhood': 2, 'quarter': 2, 'hamlet': 2, 'isolated_dwelling': 1, 'locality': 1}
things, streets, houses, towns, nodes = [], collections.defaultdict(list), [], [], []
E6 = lambda v: round(v * 1e6)
def norm(x):
    x = re.sub(r'[\u0591-\u05C7\u200e\u200f]', '', x.lower()); x = re.sub(r'["\'`״׳’”“]', '', x)
    return re.sub(r'[\W_]+', ' ', x).strip()
def kind(t):
    for k in KEYS:
        v = t.get(k)
        if v and v not in SKIP and v != 'no': return (k, v)
    if t.get('highway') in ('motorway_junction', 'services', 'rest_area'): return ('highway', t['highway'])
    if 'building' in t: return ('building', 'building')
def wants(t): return bool(('name' in t or 'name:he' in t or 'brand' in t) and kind(t)) or 'addr:housenumber' in t
def is_town(t): return (t.get('place') in ('city', 'town', 'village', 'hamlet') or (t.get('boundary') == 'administrative' and t.get('admin_level') == '8')) and ('name' in t or 'name:he' in t)
def nm(t): return t.get('name:he') or t.get('name') or t.get('brand:he') or t.get('brand')
def town(t, rings):
    for r in rings:
        a = [p[0] for p in r]; b = [p[1] for p in r]
        towns.append((nm(t), min(a), min(b), max(a), max(b), r))
def thing(t, la, lo):
    if t.get('place') in TOWN and nm(t): nodes.append((nm(t), la, lo, t['place']))
    if 'addr:housenumber' in t and 'addr:street' in t: houses.append((t['addr:street'], t.get('addr:city'), t['addr:housenumber'], la, lo))
    n = nm(t); k = kind(t) if n else None
    if not k: return
    alt = '|'.join(dict.fromkeys(t[x] for x in ('name', 'name:en', 'name:ar', 'alt_name', 'old_name', 'short_name', 'brand', 'operator') if t.get(x) and t[x] != n))
    x = {}
    if t.get('phone') or t.get('contact:phone'): x['p'] = t.get('phone') or t.get('contact:phone')
    if t.get('website') or t.get('contact:website'): x['w'] = t.get('website') or t.get('contact:website')
    if t.get('opening_hours'): x['h'] = t['opening_hours']
    if t.get('addr:street'): x['a'] = (t['addr:street'] + ' ' + t.get('addr:housenumber', '')).strip()
    things.append((n, la, lo, k[0] + ':' + k[1], t.get('addr:city'), alt, x))
def way(t, pts):
    if 'highway' in t and 'name' in t and t['highway'] not in ('motorway_junction', 'services', 'rest_area'):
        m = pts[len(pts) // 2]; streets[nm(t)].append((m[0] / 1e6, m[1] / 1e6, len(pts))); return
    if wants(t): thing(t, sum(p[0] for p in pts) / len(pts) / 1e6, sum(p[1] for p in pts) / len(pts) / 1e6)

firms = []; bizrep = collections.Counter(); bizcat = collections.Counter()
def biz(path):
    """Businesses from Overture Maps (places theme), one GeoJSON feature per line."""
    for line in open(path, encoding='utf-8'):
        line = line.strip('\x1e \n')
        if not line: continue
        f = json.loads(line); p = f.get('properties') or {}; bizrep['read'] += 1
        ad = (p.get('addresses') or [{}])[0] or {}; c = ad.get('country')
        if c not in ('IL', 'PS', None): continue
        if (p.get('confidence') or 0) < .45: bizrep['low confidence'] += 1; continue
        if 'closed' in (p.get('operating_status') or ''): bizrep['closed'] += 1; continue
        nn = p.get('names') or {}; cm = nn.get('common') or {}
        if isinstance(cm, list): cm = dict(cm)
        n = cm.get('he') or nn.get('primary')
        if not n or len(norm(n)) < 2 or (f.get('geometry') or {}).get('type') != 'Point': continue
        lo, la = f['geometry']['coordinates'][:2]
        cat = p.get('basic_category') or (p.get('taxonomy') or {}).get('primary') or ''
        x = {}
        if p.get('phones'): x['p'] = p['phones'][0]
        if p.get('websites'): x['w'] = p['websites'][0][:200]
        if ad.get('freeform'): x['a'] = ad['freeform'][:80]
        alt = '|'.join(dict.fromkeys(v for v in [nn.get('primary'), *cm.values()] if v and v != n))
        firms.append((n, la, lo, 'biz:' + cat, ad.get('locality'), alt, x, c)); bizcat[cat] += 1

def write(OUT):
    grid = collections.defaultdict(list); ng = collections.defaultdict(list)
    for i, (n, a, b, c, d, r) in enumerate(towns):
        for y in range(math.floor(a * 20), math.floor(c * 20) + 1):
            for x in range(math.floor(b * 20), math.floor(d * 20) + 1): grid[y, x].append(i)
    for n, la, lo, p in nodes:
        if TOWN[p] >= 3: ng[math.floor(la * 20), math.floor(lo * 20)].append((n, la, lo))
    def inside(r, la, lo):
        c = False
        for (a, b), (d, e) in zip(r, r[1:]):
            if (a > la) != (d > la) and lo < (e - b) * (la - a) / (d - a) + b: c = not c
        return c
    memo = {}
    def where(la, lo):
        q = (round(la, 4), round(lo, 4))
        if q in memo: return memo[q]
        g = (math.floor(la * 20), math.floor(lo * 20)); best = None
        for i in grid.get(g, ()):
            n, a, b, c, d, r = towns[i]
            if a <= la <= c and b <= lo <= d and inside(r, la, lo):
                s = (c - a) * (d - b)
                if best is None or s < best[0]: best = (s, n)
        if best: o = best[1]
        else:
            m = [((la - y) ** 2 + ((lo - x) * .85) ** 2, n) for i in (-1, 0, 1) for j in (-1, 0, 1) for n, y, x in ng.get((g[0] + i, g[1] + j), ())]
            o = min(m)[1] if m and min(m)[0] < .045 ** 2 else ''
        memo[q] = o; return o
    E = []; seen = set()
    for n, la, lo, p in nodes:
        k = (norm(n), round(la, 2), round(lo, 2))
        if k not in seen: seen.add(k)
    rank = lambda k: TOWN.get(k[6:], 1) if k.startswith('place:') else 0 if k.startswith('building') else 1
    for n, la, lo, k, city, alt, x in things:
        q = (norm(n), round(la * 1500), round(lo * 1300))
        if q in seen: continue
        seen.add(q); w = where(la, lo) or city or ''
        E.append([n, E6(la), E6(lo), k, '' if norm(w) == norm(n) else w, alt, x, rank(k)])
    near = collections.defaultdict(set)
    for e in E: near[norm(e[0])].add((e[1], e[2]))
    for n, la, lo, k, city, alt, x, c in firms:
        w = where(la, lo)
        if not w and c is None: bizrep['outside'] += 1; continue
        a, b = E6(la), E6(lo); q = norm(n)
        if any(abs(a - i) < 1800 and abs(b - j) < 2100 for i, j in near[q]): bizrep['already known'] += 1; continue
        near[q].add((a, b)); bizrep['added'] += 1
        E.append([n, a, b, k, w or city or '', alt, x, 1])
    S = {}                                             # (street, town) -> [weight, lat sum, lon sum, numbers]
    disp = {}
    for n, L in streets.items():
        for la, lo, w in L:
            c = where(la, lo); q = (norm(n), norm(c)); disp.setdefault(q, (n, c)); o = S.setdefault(q, [0, 0, 0, {}]); o[0] += w; o[1] += la * w; o[2] += lo * w
    for st, city, num, la, lo in houses:
        c = where(la, lo) or city or ''; q = (norm(st), norm(c))
        if q not in S and city and (norm(st), norm(city)) in S: q = (norm(st), norm(city))
        disp.setdefault(q, (st, c)); o = S.setdefault(q, [0, 0, 0, {}]); o[3].setdefault(num.strip(), [E6(la), E6(lo)])
        if not o[0]: o[0], o[1], o[2] = 1e-9, la * 1e-9, lo * 1e-9
    H = collections.defaultdict(dict); hid = 0
    for q, (w, a, b, nums) in S.items():
        if not q[0]: continue
        n, c = disp[q]; x = {}
        if nums: hid += 1; x = {'n': hid}; H[hid % 200][hid] = [[k, *v] for k, v in nums.items()]
        E.append([n, E6(a / w), E6(b / w), 'street', c, '', x, 1])
    os.makedirs(OUT + '/s', exist_ok=True); os.makedirs(OUT + '/h', exist_ok=True)
    D = lambda f, o: open(f, 'w').write(json.dumps(o, ensure_ascii=False, separators=(',', ':')))
    P = collections.defaultdict(set)
    for i, e in enumerate(E):
        for tok in set((norm(e[0]) + ' ' + norm(e[5])).split()):
            if len(tok) > 1: P[tok[:2]].add(i)
    fn = lambda p: '-'.join(f'{ord(c):x}' for c in p); size = {}
    def put(p, ids): D(f'{OUT}/s/{fn(p)}.json', [E[i][:7] for i in sorted(ids, key=lambda i: -E[i][7])]); size[fn(p)] = len(ids)
    cut = []
    for p, ids in P.items():
        if len(ids) <= 2500: put(p, ids); continue
        cut.append(fn(p)); put(p, sorted(ids, key=lambda i: (-E[i][7], len(E[i][0])))[:1200]); Q = collections.defaultdict(set)
        for i in ids:
            for tok in set((norm(E[i][0]) + ' ' + norm(E[i][5])).split()):
                if tok[:2] == p and len(tok) > 2: Q[tok[:3]].add(i)
        for q, j in Q.items(): put(q, j)
    for k, v in H.items(): D(f'{OUT}/h/{k}.json', v)
    D(OUT + '/search.json', {'n': size, 'cut': cut})
    return {'search places': len(things), 'search streets': len(S), 'search house numbers': len(houses), 'search files': len(size), 'towns': len(towns), **{'businesses ' + k: v for k, v in bizrep.items()}}
