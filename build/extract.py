# Thailand rows of one Overture Maps "places" release -> th.parquet (input of build.py)
# python3 extract.py            -> the newest release (from the Overture release catalogue)
# python3 extract.py 2026-10-21.0
# prints the release on the last line (the GitHub workflow reads it)
import duckdb, json, os, re, sys, time, urllib.parse, urllib.request, xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
BUCKET = 'https://overturemaps-us-west-2.s3.us-west-2.amazonaws.com'
BBOX = (97.2, 105.8, 5.4, 20.6)   # Thailand: lng min, lng max, lat min, lat max

def get(url, timeout=60):
    req = urllib.request.Request(url, headers={'User-Agent': 'jadtrip-open-places-builder'})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()

def latest_release():
    cat = json.loads(get('https://stac.overturemaps.org/catalog.json'))
    ids = []
    for l in cat.get('links', []):
        if l.get('rel') != 'child': continue
        m = re.search(r'(\d{4}-\d{2}-\d{2}\.\d+)', l.get('href', ''))
        if m: ids.append(m.group(1))
    if not ids: sys.exit('no release found in the Overture catalogue')
    return max(ids, key=lambda s: (s.split('.')[0], int(s.split('.')[1])))

def files_of(release):
    prefix = 'release/%s/theme=places/type=place/' % release
    xml = get(BUCKET + '/?list-type=2&prefix=' + urllib.parse.quote(prefix, safe='/='))
    ns = {'s': 'http://s3.amazonaws.com/doc/2006-03-01/'}
    keys = [k.text for k in ET.fromstring(xml).findall('.//s:Contents/s:Key', ns) if k.text.endswith('.parquet')]
    if not keys: sys.exit('no places files for release ' + release)
    return [BUCKET + '/' + k for k in sorted(keys)]

release = sys.argv[1] if len(sys.argv) > 1 else latest_release()
if not re.fullmatch(r'\d{4}-\d{2}-\d{2}\.\d+', release): sys.exit('bad release ' + release)
files = files_of(release)
print('release', release, 'files', len(files), flush=True)

con = duckdb.connect()
con.execute('INSTALL httpfs; LOAD httpfs;')
proxy = os.environ.get('HTTPS_PROXY') or os.environ.get('https_proxy')
if proxy:   # only where a proxy is needed (not on GitHub)
    p = urllib.parse.urlparse(proxy)
    con.execute(f"SET http_proxy='{p.hostname}:{p.port}'")
cols = {r[0] for r in con.execute(f"DESCRIBE SELECT * FROM read_parquet('{files[0]}')").fetchall()}
cat = 'basic_category' if 'basic_category' in cols else 'categories.primary'   # older releases: categories.primary
st = 'operating_status' if 'operating_status' in cols else 'NULL'
lst = str(files)
t = time.time()
con.execute(f"""COPY (SELECT id, names.primary AS name,
   names.common['th'] AS n_th, names.common['en'] AS n_en,
   {cat} AS cat, {st} AS st,
   addresses[1].freeform AS addr, addresses[1].locality AS loc,
   bbox.xmin AS lng, bbox.ymin AS lat, confidence AS conf, sources[1].dataset AS src
  FROM read_parquet({lst}, hive_partitioning=0)
  WHERE bbox.xmin BETWEEN {BBOX[0]} AND {BBOX[1]} AND bbox.ymin BETWEEN {BBOX[2]} AND {BBOX[3]})
  TO '{os.path.join(HERE, 'th.parquet')}' (FORMAT parquet)""")
n = con.execute(f"SELECT count(*) FROM '{os.path.join(HERE, 'th.parquet')}'").fetchone()[0]
print('rows', n, 'seconds', round(time.time() - t), flush=True)
if n < 1000000: sys.exit('too few rows: %d' % n)
print(release)
