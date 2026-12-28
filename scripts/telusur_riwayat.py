"""Telusuri Riwayat Dokumen JDIH Kemenkeu: untuk tiap kode di kerja/telusur.json ('awal'), baca status, judul,
dicabut/diubah oleh; bila dicabut, ikuti pencabutnya sampai peraturan terbaru (yang tidak dicabut lagi)."""
import json, os, re, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cek_status as C, jdih
from bs4 import BeautifulSoup
F = os.path.join(C.ROOT, 'kerja', 'telusur.json')
d = json.load(open(F))
def baca(kode):
    if kode in d['hasil']: return d['hasil'][kode]
    h = {'kondisi': 'tidak_ada'}
    for s in C.slug_jdih({'nomor_lengkap': kode}):
        url = f'{jdih.BASE}/dok/{s}/summary'
        try: r = jdih.ambil(url)
        except Exception as e: h = {'kondisi': 'galat', 'galat': type(e).__name__}; continue
        k, x = C.urai(r.text, kode)
        if k == 'ok':
            ti = BeautifulSoup(r.text, 'html.parser').title
            judul = re.sub(r'\s*\|\s*JDIH.*$', '', ti.get_text()).split(' - ', 1)[-1].strip() if ti else ''
            h = {'kondisi': 'ok', 'url': url.replace('/summary', ''), 'judul': judul, **x}; break
        if k == 'galat': h = {'kondisi': 'galat'}
    d['hasil'][kode] = h
    print(kode, h.get('kondisi'), h.get('status'), 'dicabut_oleh', h.get('dicabut_oleh'), flush=True)
    return h
for k in d['awal']:
    rantai = [k]; cur = k
    for _ in range(8):
        h = baca(cur)
        nx = (h.get('dicabut_oleh') or [None])[0]
        if not nx or nx in rantai: break
        rantai.append(nx); cur = nx
    d.setdefault('rantai', {})[k] = rantai
    json.dump(d, open(F, 'w'), ensure_ascii=False, indent=1)
