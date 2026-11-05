# Build the JadTrip open places data files (Overture Maps places, Thailand) for the trip planner importer.
# python3 extract.py <release>   -> th.parquet (Thailand rows of that release)
# python3 build.py <release>     -> out/open_places/{manifest.json, op_001.tsv.gz ..., NOTICE.txt}
import duckdb, json, gzip, hashlib, os, re, sys, time, unicodedata, math
import numpy as np
import shapely

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.environ.get('OUT_DIR') or os.path.join(HERE, 'out', 'open_places')
SRC_PARQUET = os.environ.get('SRC_PARQUET') or os.path.join(HERE, 'th.parquet')
os.makedirs(OUT, exist_ok=True)
for f in os.listdir(OUT): os.remove(os.path.join(OUT, f))
RELEASE = sys.argv[1] if len(sys.argv) > 1 else os.environ.get('RELEASE', '')
if not re.fullmatch(r'\d{4}-\d{2}-\d{2}\.\d+', RELEASE): sys.exit('usage: build.py <overture release, e.g. 2026-10-21.0>')
BUILDER = 2   # version of these rules (the trip planner shows it; a new rule set can be imported for the same release)
CHUNK = 20000

# category groups (kept in sync with jadtrip_tripplanner_op_cats() in config.php)
G = {
 1: 'cafe coffee_shop non_alcoholic_beverage_venue smoothie_juice_bar',
 2: 'restaurant casual_eatery fast_food_restaurant food_and_drink food_truck_stand food_service food_court food_and_beverage_store',
 3: 'bar dance_club lounge music_venue brewery winery alcoholic_beverage_venue nightlife_venue distillery comedy_club',
 4: 'lodging hotel resort bed_and_breakfast private_lodging inn campground rv_park',
 5: 'historic_site museum art_gallery monument amusement_park zoo aquarium animal_attraction castle fort cultural_center theatre_venue arts_and_entertainment amusement_attraction science_attraction planetarium sculpture_statue street_art lighthouse marina pier public_plaza fairgrounds farm garden park recreational_trail_or_path event_venue golf_course',
 6: 'buddhist_place_of_worship christian_place_of_worship muslim_place_of_worship hindu_place_of_worship place_of_worship religious_landmark religious_organization',
 7: 'beach national_park mountain waterfall river lake nature_reserve forest hot_springs island land_feature geographic_entities canal',
 8: 'shopping_mall market farmers_market department_store',
}
CAT = {c: g for g, s in G.items() for c in s.split()}
MINCONF = {0: 0.6, 2: 0.33}   # group 0 = no category: only well-known pages; food_and_beverage_store needs 0.5 (below)

slugs = json.load(open(os.path.join(HERE, 'prov_slugs.json')))
geo = json.load(open(os.path.join(HERE, 'geo_prov.json')))   # same file as the trip planner plugin
m = geo['meta']

def poly(ring):
    pts = [(ring[i], ring[i + 1]) for i in range(0, len(ring) - 1, 2)]
    return shapely.Polygon(pts) if len(pts) >= 3 else None

prov_polys = []   # (index, polygon)
for slug, pv in geo['prov'].items():
    for ring in pv['p']:
        p = poly(ring)
        if p is not None and p.is_valid: prov_polys.append((slugs.index(slug) + 1, p))
        elif p is not None: prov_polys.append((slugs.index(slug) + 1, p.buffer(0)))
other = [poly(r) for r in geo.get('other', [])]
other = [o if o.is_valid else o.buffer(0) for o in other if o is not None]

con = duckdb.connect()
rows = con.execute(f"select name, cat, st, addr, lat, lng, conf, src, loc from '{SRC_PARQUET}' where name is not null").fetchall()
print('rows in bbox', len(rows))

RE_RES = re.compile(r'แมนชั่น|แมนชั่่น|อพาร์ท|อพาร์ต|อะพาร์ต|หอพัก|ห้องเช่า|ห้องพักรายเดือน|คอนโด|อาคารชุด|ทาวน์เฮ้าส์|ทาวน์โฮม|หมู่บ้านจัดสรร|ห้างหุ้นส่วน|หจก\.|บจก\.|บริษัท|condo|apartment|mansion|dormitory|townhome|townhouse|co\.,? ?ltd|company limited|limited partnership')
RE_RES2 = re.compile(r'เพลส|เรสซิเดนซ์|เรสซิเด้นซ์|เรสซิเดนท์|residence|residences|\bplace\b|ซอย|\bsoi\b')
RE_STAY = re.compile(r'pool ?villa|พูลวิลล่า|รีสอร์ท|resort|hotel|โรงแรม|โฮสเทล|hostel|homestay|โฮมสเตย์|guest ?house|เกสต์เฮาส์')
RE_DULL = re.compile(r'โรงฆ่าสัตว์|โรงสี|หอประชุม|ห้องประชุม|อาคารสัมมนา|ฟิตเนส|fitness|\bgym\b|สำนักงาน|ไปรษณีย์|คลินิก|clinic|โรงงาน|factory outlet')
RE_WAT = re.compile(r'^(วัด|wat\s)|ศาลเจ้า|โบสถ์|มัสยิด', re.I)
RE_OLD = re.compile(r'โบราณ|ปราสาท|ประสาท|พระราชวัง|^วัง|อนุสาวรีย์|อนุสรณ์|พิพิธภัณฑ์|กำแพงเมือง|ป้อมปราการ|^ป้อม|เจดีย์|พระธาตุ|ซากเมือง|เมืองเก่า|ย่านเก่า|ตลาดเก่า|ถนนคนเดิน|ประวัติศาสตร์|บ้านพิพิธ|เรือนไทย|คุ้ม|historical|historic|ruins|palace|museum|monument|memorial|old town|heritage|fort')

def keep(r):
    name, cat, st, addr, lat, lng, conf, src, loc = r
    if st in ('permanently_closed', 'temporarily_closed'): return 0
    g = CAT.get(cat, 0) if cat else 0
    if cat and g == 0: return 0
    conf = conf or 0
    if g == 0 and conf < 0.6: return 0
    if cat == 'food_and_beverage_store' and conf < 0.5: return 0
    if cat == 'religious_organization' and conf < 0.5: return 0
    if cat in ('event_venue', 'golf_course', 'geographic_entities', 'land_feature') and conf < 0.5: return 0
    if conf < 0.33: return 0
    g = g if g else 9
    low = name.lower()
    # Overture's "historic_site" in Thailand is mostly condos, apartments and village pages: real old places stay
    # "ที่เที่ยว", temples go to temples, the rest is a plain place (still found by name)
    if cat == 'historic_site':
        if RE_WAT.search(name): g = 6
        elif RE_STAY.search(low): g = 4
        elif not RE_OLD.search(low) or (low.startswith('บ้าน') and not low.startswith('บ้านพิพิธ')): g = 9
    if g == 9 and RE_WAT.search(name): g = 6
    if g == 5 and RE_DULL.search(low): g = 9
    # homes / rooms to rent / companies are not places to review (a hotel keeps "condo" / "residence" in its name)
    if g in (5, 9) and RE_RES.search(low): return 0
    if cat == 'historic_site' and g == 9 and RE_RES2.search(low): return 0
    return g

sel = []
for r in rows:
    g = keep(r)
    if g: sel.append((r, g))
print('after category / confidence', len(sel))

# province of each point (same projection as jadtrip_tripplanner_province_at)
xs = np.array([(r[5] - m['lon0']) * m['cl'] * m['k'] for r, g in sel])
ys = np.array([(m['lat0'] - r[4]) * m['k'] for r, g in sel])
pidx = np.zeros(len(sel), dtype=np.int16)
for i, p in prov_polys:
    hit = shapely.contains_xy(p, xs, ys) & (pidx == 0)
    pidx[hit] = i
out_mask = pidx == 0
print('not inside a province', int(out_mask.sum()))
# outside: neighbour land -> drop; sea / small island -> nearest province coast within 44 map units (~80 km)
oth_union = shapely.union_all(other)
prov_by_idx = {}
for i, p in prov_polys: prov_by_idx.setdefault(i, []).append(p)
prov_union = {i: shapely.union_all(ps) for i, ps in prov_by_idx.items()}
krabi = slugs.index('krabi') + 1
for j in np.where(out_mask)[0]:
    x, y = xs[j], ys[j]
    pt = shapely.Point(x, y)
    if oth_union.contains(pt): continue
    lat, lng = sel[j][0][4], sel[j][0][5]
    if math.hypot((lat - 7.71) * 111.0, (lng - 98.775) * 108.0) <= 12: pidx[j] = krabi; continue
    best, bd = 0, 44.0
    for i, u in prov_union.items():
        d = u.distance(pt)
        if d < bd: best, bd = i, d
    if best and oth_union.distance(pt) >= bd: pidx[j] = best
print('kept with a province', int((pidx > 0).sum()))

FOLD = str.maketrans('àáâãäåèéêëìíîïòóôõöùúûüçñ๐๑๒๓๔๕๖๗๘๙', 'aaaaaaeeeeiiiiooooouuuucn0123456789')
def norm(s):
    s = s.lower().translate(FOLD)
    return ''.join(ch for ch in s if unicodedata.category(ch)[0] in 'LMN')

def clean_text(s, n):
    s = (s or '').replace('\t', ' ').replace('\n', ' ').replace('\r', ' ')
    s = ''.join(ch for ch in s if ord(ch) < 0x10000 and unicodedata.category(ch) not in ('Cc', 'Cf', 'Cs', 'Co'))
    s = re.sub(r'\s+', ' ', s).strip(' ,-|')
    return s[:n]

LOCS = []
SRC = {'meta': 1, 'Foursquare': 2, 'Microsoft': 3, 'AllThePlaces': 4}
recs = {}
for j, (r, g) in enumerate(sel):
    if not pidx[j]: continue
    name, cat, st, addr, lat, lng, conf, src, loc = r
    if loc: LOCS.append((loc, int(pidx[j])))
    nm = clean_text(name, 120)
    nk = norm(nm)
    if len(nk) < 2: continue
    a = clean_text(addr, 90)
    if a and (norm(a) == nk or re.match(r'^(https?://|www\.)', a, re.I) or re.fullmatch(r'[\d\s/\-,.]+', a)): a = ''
    key = (nk, round(lat, 3), round(lng, 3))
    rec = (nm, nk[:250], g, int(round(lat * 1e6)), int(round(lng * 1e6)), int(pidx[j]), int(round((conf or 0) * 100)), SRC.get(src, 9), a)
    old = recs.get(key)
    if old is None or rec[6] > old[6]: recs[key] = rec
recs = list(recs.values())
# stable order: province, then name key (each chunk then touches few provinces)
recs.sort(key=lambda x: (x[5], x[1]))
print('final rows', len(recs))
# quality gate: a broken source (schema change, partial download) must not reach the website
import collections
_pv = collections.Counter(r[5] for r in recs)
if not (700000 <= len(recs) <= 1600000) or len(_pv) < 77 or min(_pv.values()) < 50:
    sys.exit('quality check failed: rows %d, provinces %d, smallest province %d' % (len(recs), len(_pv), min(_pv.values()) if _pv else 0))

files = []
for n in range(0, len(recs), CHUNK):
    part = recs[n:n + CHUNK]
    fn = 'op_%03d.tsv.gz' % (n // CHUNK + 1)
    body = ''.join('\t'.join(str(v) for v in rec) + '\n' for rec in part).encode('utf-8')
    with gzip.GzipFile(os.path.join(OUT, fn), 'wb', 9, mtime=0) as f: f.write(body)
    raw = open(os.path.join(OUT, fn), 'rb').read()
    files.append({'f': fn, 'rows': len(part), 'md5': hashlib.md5(raw).hexdigest(), 'bytes': len(raw)})
ver = time.strftime('%Y%m%d')
man = {'name': 'JadTrip open places (Overture Maps, Thailand)', 'version': ver, 'release': RELEASE, 'tag': 'op-' + RELEASE, 'builder': BUILDER, 'rows': len(recs),
       'cols': ['name', 'nk', 'cat', 'lat_e6', 'lng_e6', 'pv', 'conf', 'src', 'addr'], 'provinces': slugs,
       'cats': {str(k): v.split() for k, v in G.items()}, 'files': files}
json.dump(man, open(os.path.join(OUT, 'manifest.json'), 'w'), ensure_ascii=False, indent=1)
notice = open(os.path.join(HERE, 'NOTICE.tpl'), encoding='utf-8').read().replace('{release}', RELEASE)
open(os.path.join(OUT, 'NOTICE.txt'), 'w', encoding='utf-8').write(notice)
import collections
print('by group', collections.Counter(r[2] for r in recs))
print('by province top', collections.Counter(slugs[r[5] - 1] for r in recs).most_common(8))
print('files', len(files), 'MB', round(sum(f['bytes'] for f in files) / 1e6, 1))
