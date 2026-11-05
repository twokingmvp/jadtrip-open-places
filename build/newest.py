# newest Overture release id from the release catalogue (stdin: https://stac.overturemaps.org/catalog.json)
import json, re, sys
ids = []
for l in json.load(sys.stdin).get('links', []):
    m = re.search(r'(\d{4}-\d{2}-\d{2}\.\d+)', l.get('href', '')) if l.get('rel') == 'child' else None
    if m: ids.append(m.group(1))
if not ids: sys.exit('no release found')
print(max(ids, key=lambda s: (s.split('.')[0], int(s.split('.')[1]))))
