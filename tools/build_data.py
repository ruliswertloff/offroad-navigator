"""Cut an OpenStreetMap extract into small JSON tiles for the navigator. Usage: build_data.py in.osm.pbf outdir"""
import sys, os, json, math, re, collections
import osmium
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import search_index as SI
import stops
import routes as RT
SRC, OUT = sys.argv[1], sys.argv[2]
STEP = 0.1
TRAIL = {'track','path','footway','bridleway','cycleway','steps','unclassified','service'}
ROAD = {'residential','living_street','tertiary','secondary','primary','road','trunk','trunk_link','primary_link','secondary_link','tertiary_link'}
KEEP = ['highway','surface','tracktype','smoothness','access','foot','bicycle','motor_vehicle','motorcar','vehicle','oneway','colour','osmc:symbol','4wd_only','sac_scale','mtb:scale','trail_visibility']
MIL = {'danger_area','range','training_area','minefield','base','barracks'}
PKEEP = ['name','name:he','natural','tourism','historic','amenity','man_made','barrier','access','locked']
FKEEP = ('barrier','name','name:he','name:en','border_type','military','description')
SEC = re.compile(r'בי?טחון|הפרדה|separat|security|west bank|الفصل', re.I)   # names used for the separation barrier
E6 = lambda v: round(v * 1e6)
new = lambda: {'tags': [], '_i': {}, 'w': []}
trail = collections.defaultdict(new); road = collections.defaultdict(new)
fence = collections.defaultdict(list); poi = collections.defaultdict(list)
zones = []; ab = []; bar = {}
rep = collections.Counter(); named = collections.Counter(); areas = []

def tile(la, lo): return f'{math.floor(la / STEP)}_{math.floor(lo / STEP)}'
def flat(pts):
    out, a, b = [], 0, 0
    for la, lo in pts: out += [la - a, lo - b]; a, b = la, lo
    return out
def tiles_of(pts):
    s = {tile(la / 1e6, lo / 1e6) for la, lo in pts}
    for (a, b), (c, d) in zip(pts, pts[1:]):          # a long segment may cross a tile without a vertex in it
        n = int(max(abs(a - c), abs(b - d)) / 1e6 / (STEP / 4))
        for i in range(1, n + 1): s.add(tile((a + (c - a) * i / (n + 1)) / 1e6, (b + (d - b) * i / (n + 1)) / 1e6))
    return s
def is_poi(t):
    return (t.get('natural') in ('spring','cave_entrance','peak') or t.get('tourism') in ('viewpoint','attraction','camp_site','picnic_site')
            or 'historic' in t or t.get('man_made') in ('cistern','water_well') or t.get('amenity') == 'drinking_water')
def is_mil(t): return t.get('military') in MIL or t.get('landuse') == 'military' or t.get('hazard') == 'minefield'
def add_poi(t, la, lo): poi[tile(la, lo)].append([E6(la), E6(lo), {k: t[k] for k in PKEEP if k in t}])

class H(osmium.SimpleHandler):
    def node(self, n):
        if not len(n.tags): return
        t = dict(n.tags); SI.thing(t, n.location.lat, n.location.lon); stops.add(t, n.location.lat, n.location.lon)
        if 'barrier' in t or is_poi(t): add_poi(t, n.location.lat, n.location.lon)
    def way(self, w):
        t = dict(w.tags)
        if not t: return
        if w.id in RT.of:
            try: RT.add(w.id, t, [(E6(n.lat), E6(n.lon)) for n in w.nodes])
            except osmium.InvalidLocationError: pass
        h = t.get('highway'); b = t.get('barrier') in ('fence','wall','border'); want = SI.wants(t) or (h and 'name' in t); stop = stops.kind(t)
        if not (want or stop or h in TRAIL or h in ROAD or b or is_poi(t)): return
        try: pts = [(E6(n.lat), E6(n.lon)) for n in w.nodes]
        except osmium.InvalidLocationError: rep['dropped: missing node'] += 1; return
        if len(pts) < 2: return
        if want: SI.way(t, pts)
        if stop: stops.add(t, sum(p[0] for p in pts) / len(pts) / 1e6, sum(p[1] for p in pts) / len(pts) / 1e6)
        if not (h in TRAIL or h in ROAD or b or is_poi(t)): return
        if h in TRAIL or h in ROAD:
            if h == 'footway' and t.get('footway') in ('sidewalk','crossing'): return
            if h == 'service' and t.get('service') in ('parking_aisle','driveway'): return
            k = {x: t[x] for x in KEEP if x in t}; k.update(RT.extra(w.id, t)); s = json.dumps(k, ensure_ascii=False); f = flat(pts)
            for q in tiles_of(pts):
                T = (trail if h in TRAIL else road)[q]
                if s not in T['_i']: T['_i'][s] = len(T['tags']); T['tags'].append(k)
                T['w'].append([w.id, T['_i'][s], f])
            rep['way ' + h] += 1
        elif b:
            g = {k: t[k] for k in FKEEP if k in t}
            bar[w.id] = (g, pts)
            rep['barrier ' + t['barrier']] += 1
            if len(g) > 1: named[json.dumps(g, ensure_ascii=False)] += 1
        else: add_poi(t, sum(p[0] for p in pts) / len(pts) / 1e6, sum(p[1] for p in pts) / len(pts) / 1e6)
    def area(self, a):
        t = dict(a.tags)
        stops.area(t, [[(n.lat, n.lon) for n in o] for o in a.outer_rings()])
        if SI.is_town(t): SI.town(t, [[(n.lat, n.lon) for n in o] for o in a.outer_rings()])
        elif not a.from_way() and SI.wants(t):
            q = [(n.lat, n.lon) for o in a.outer_rings() for n in o]
            if q: SI.thing(t, sum(x[0] for x in q) / len(q), sum(x[1] for x in q) / len(q))
        z = {'Area A': 'A', 'Area B': 'B'}.get(t.get('name:en')) if t.get('boundary') == 'administrative' else None
        if z:
            for o in a.outer_rings(): ab.append([z, [flat([(E6(n.lat), E6(n.lon)) for n in x]) for x in [o, *a.inner_rings(o)]]])
            return
        if not is_mil(t): return
        r = []
        for o in a.outer_rings():
            r.append(flat([(E6(n.lat), E6(n.lon)) for n in o]))
            for i in a.inner_rings(o): r.append(flat([(E6(n.lat), E6(n.lon)) for n in i]))
        zones.append([{k: t[k] for k in ('military','hazard','name','name:he') if k in t}, r])
    def relation(self, r):
        t = dict(r.tags)
        if 'boundary' in t and re.search(r'\bArea [ABC]\b|שטח [ABC]|Oslo|אוסלו|barrier', ' '.join(t.values())): areas.append([r.id, t])

RT.prepare(SRC)
H().apply_file(SRC, locations=True, idx='flex_mem')
os.makedirs(OUT, exist_ok=True)
# the barrier is named in some ways only: unnamed fences joined to it end to end are treated as part of it
sec = {i for i, (g, p) in bar.items() if SEC.search(' '.join(g.values())) or g['barrier'] == 'border'}
ends = {e for i in sec for e in (bar[i][1][0], bar[i][1][-1])}
while True:
    n = {i for i, (g, p) in bar.items() if i not in sec and len(g) == 1 and (p[0] in ends or p[-1] in ends)}
    if not n: break
    sec |= n; ends |= {e for i in n for e in (bar[i][1][0], bar[i][1][-1])}
for i, (g, p) in bar.items():
    for q in tiles_of(p): fence[q].append([i, {**g, 'sec': 1} if i in sec else g, flat(p)])
def dump(n, o):
    with open(f'{OUT}/{n}.json', 'w') as f: json.dump(o, f, ensure_ascii=False, separators=(',', ':'))
keys = sorted(set(trail) | set(fence) | set(poi) | set(road))
for k in keys:
    dump('t' + k, {'tags': trail[k]['tags'], 'w': trail[k]['w'], 'f': fence[k], 'p': poi[k]})
    if road[k]['w']: dump('r' + k, {'tags': road[k]['tags'], 'w': road[k]['w']})
dump('zones', zones); dump('ab', ab); dump('barrier', [flat(bar[i][1]) for i in sorted(sec)])
rep['separation barrier ways'] = len(sec); rep['area A parts'] = sum(x[0] == 'A' for x in ab); rep['area B parts'] = sum(x[0] == 'B' for x in ab)
ts = osmium.io.Reader(SRC).header().get('osmosis_replication_timestamp') or ''
dump('index', {'step': STEP, 'date': ts[:10], 'tiles': keys, 'roads': [k for k in keys if road[k]['w']]})
rep.update(stops.write(OUT))
import net
rep.update(net.write(OUT))
q, TR = RT.write(OUT, [x for x in SI.nodes if SI.TOWN[x[3]] >= 3]); rep.update(q)
for x in TR:
    if x[14]: SI.things.append((x[1], x[9] / 1e5, x[10] / 1e5, 'route:' + x[2], x[4], '', {'t': x[0], 'l': x[5]}))
for a in sys.argv[3:]:
    if a.startswith('--biz=') and os.path.exists(a[6:]): SI.biz(a[6:])
rep.update(SI.write(OUT))
dump('report', {'counts': rep, 'zones': len(zones), 'business_categories': SI.bizcat.most_common(150), 'named_barriers': named.most_common(80), 'area_relations': areas[:40]})
print(dict(rep), 'zones', len(zones), 'tiles', len(keys))
if '--check' in sys.argv: assert rep['way track'] > 10000 and len(keys) > 200 and len(sec) > 40 and rep['area A parts'] and rep['area B parts'] and len(TR) > 500, 'extract looks incomplete'
