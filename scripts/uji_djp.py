"""Pemeriksaan sekali jalan: bentuk API pencarian pajak.go.id (jenis KEP/SE, parameter cari)."""
import json, sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import djp
def g(u):
    try:
        r = djp.ambil(u); print('##', r.status_code, u, flush=True); return r
    except Exception as e: print('## ERR', u, e); return None
r = g(f'{djp.API}?locale=id&pageSize=3')
if r is not None and r.ok:
    d = r.json(); print(json.dumps({k: (v if k != 'data' else {kk: (vv if kk != 'items' else vv[:2]) for kk, vv in v.items()}) for k, v in d.items()}, ensure_ascii=False)[:3000])
for t in ['KEP-DJP', 'SE-DJP', 'KEP', 'SE', 'KEPDJP', 'SEDJP', 'PER-DJP']:
    r = g(f'{djp.API}?locale=id&pageSize=3&filter.type={t}')
    if r is not None and r.ok:
        it = r.json()['data'].get('items', []); print(t, [x.get('title') for x in it], [x.get('type') or x.get('category') for x in it])
for p in ['q', 'search', 'keyword', 'filter.search', 'filter.q', 'filter.keyword', 'filter.number', 'title']:
    r = g(f'{djp.API}?locale=id&pageSize=5&{p}=163/PJ/2003')
    if r is not None and r.ok:
        it = r.json()['data'].get('items', []); print(p, [x.get('title') for x in it][:5])
for u in ['https://www.pajak.go.id/en/node/59224', 'https://www.pajak.go.id/id/node/59224', 'https://www.pajak.go.id/en/node/60016']:
    try:
        m = djp.baca(u); print('BACA', u, m and {k: m.get(k) for k in ('kode', 'judul', 'gagal', 'pdf')}, len((m or {}).get('_pasal') or []))
    except Exception as e: print('BACA ERR', u, e)
