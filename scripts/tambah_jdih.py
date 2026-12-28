"""Tambahkan peraturan tertentu dari JDIH Kemenkeu ke inbox (otomatis disetujui), dari daftar kode di
kerja/tambah_jdih.json ('kode'). Dipakai untuk peraturan cukai/kepabeanan yang menjadi pencabut."""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import jdih, cek_status as C
from cek_harian import proses, muat, simpan, slug, INBOX, DB
F = os.path.join(C.ROOT, 'kerja', 'tambah_jdih.json')
d = json.load(open(F)); d.setdefault('hasil', {})
db = json.load(open(DB, encoding='utf8'))
for k in d['kode']:
    if d['hasil'].get(k, {}).get('ok'): continue
    h = {'ok': False}
    for s in C.slug_jdih({'nomor_lengkap': k}):
        try: meta = jdih.baca_slug(s)
        except Exception as e: h['galat'] = str(e); continue
        if not meta or not meta.get('jenis_kode'): continue
        f = os.path.join(INBOX, slug(meta['jenis_kode'], meta['nomor'], meta['tahun']), 'meta.json')
        if not os.path.exists(f): proses(meta, db, [], lampiran=False)
        m = muat(f, None)
        if m:
            m['status'] = 'setuju'; m['otomatis'] = True; m['sumber'] = 'jdih'; simpan(f, m)
            h = {'ok': True, 'kode': meta.get('kode'), 'judul': meta.get('judul'), 'pasal': m.get('pasal_terbaca'), 'relasi': len(meta.get('relasi') or [])}
        break
    d['hasil'][k] = h; print(k, h, flush=True)
    json.dump(d, open(F, 'w'), ensure_ascii=False, indent=1)
