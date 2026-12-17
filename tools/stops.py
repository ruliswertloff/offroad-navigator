"""Places to stop along a route: picnic tables, benches, shelters, springs, viewpoints, camp sites, fuel, food."""
import json, collections
import shapely
from shapely import STRtree, Polygon, Point
L, green, built = [], [], []
def kind(t):
    if t.get('access') in ('private', 'no', 'customers') and t.get('amenity') not in ('fuel', 'restaurant', 'cafe', 'fast_food'): return None
    a = t.get('amenity'); o = t.get('tourism')
    if o == 'picnic_site': return 'p'
    if t.get('leisure') == 'picnic_table': return 't'
    if a == 'bbq': return 'q'
    if o in ('camp_site', 'camp_pitch', 'caravan_site'): return 'c'
    if a == 'shelter' and t.get('shelter_type') not in ('public_transport', 'bomb_shelter'): return 's'
    if o == 'viewpoint': return 'v'
    if t.get('natural') == 'spring': return 'n'
    if a == 'drinking_water': return 'w'
    if a == 'bench': return 'b'
    if a == 'fuel': return 'f'
    if a == 'toilets': return 'r'
    if a in ('restaurant', 'cafe', 'fast_food') and ('name' in t or 'name:he' in t): return 'e'
def add(t, la, lo):
    k = kind(t)
    if k: L.append((k, la, lo, t.get('name:he') or t.get('name') or ''))
def area(t, rings):
    if t.get('natural') == 'wood' or t.get('landuse') == 'forest' or t.get('leisure') == 'nature_reserve' or t.get('boundary') in ('national_park', 'protected_area'): dst = green
    elif t.get('landuse') in ('residential', 'industrial', 'commercial', 'retail') or t.get('amenity') in ('school', 'kindergarten'): dst = built
    else: return
    for r in rings:
        if len(r) > 3: dst.append(shapely.make_valid(Polygon([(x, y) for y, x in r])))
def write(OUT):
    P = [Point(lo, la) for k, la, lo, n in L]; f = [0] * len(L)
    for bit, A in ((1, green), (2, built)):
        if A and P:
            for i in set(STRtree(A).query(P, predicate='intersects')[0].tolist()): f[i] |= bit
    out = collections.defaultdict(list); seen = set(); cnt = collections.Counter()
    for (k, la, lo, n), b in sorted(zip(L, f), key=lambda x: -len(x[0][3])):
        q = (k, round(la * (4000 if k in 'bt' else 1500)), round(lo * (3500 if k in 'bt' else 1300)))
        if q in seen: continue                            # one mark for a group of tables or benches
        seen.add(q); out[k].append([round(la * 1e5), round(lo * 1e5), b] + ([n] if n else [])); cnt[k] += 1
        if b == 1: cnt[k + ' in nature'] += 1
    json.dump(out, open(OUT + '/stops.json', 'w'), ensure_ascii=False, separators=(',', ':'))
    return {'stops ' + k: v for k, v in sorted(cnt.items())}
