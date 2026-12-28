"""Lengkapi teks pasal item inbox (dari JDIH) yang belum punya pasal: cari tautan naskah (PDF / Fulltext HTML)
di halaman /dok/<slug> dan /dok/<slug>/files, ambil teksnya (OCR bila PDF pindaian), pecah per pasal."""
import json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import jdih, lengkapi
from ganti_naskah import teks_html
from cek_harian import muat, simpan, INBOX
for s in sorted(os.listdir(INBOX)):
    f = os.path.join(INBOX, s, 'meta.json')
    if not os.path.isfile(f): continue
    m = muat(f, None)
    if not m or m.get('sumber') != 'jdih' or m.get('pasal_terbaca'): continue
    base = m['url_sumber'].rstrip('/')
    links = []
    for u in (base, base + '/files'):
        try: h = jdih.ambil(u).text
        except Exception: continue
        links += re.findall(r'(?:https://jdih\.kemenkeu\.go\.id)?/api/download/[^"\'\s<>\\]+?\.(?:pdf|htm|html|HTM|PDF)', h)
    links = list(dict.fromkeys(l if l.startswith('http') else jdih.BASE + l for l in links))
    # naskah utama dulu (bukan lampiran / abstrak)
    links.sort(key=lambda l: (bool(re.search(r'(?i)lamp|abs?trak', l)), not l.lower().endswith('.pdf')))
    txt = ''
    for l in links:
        if re.search(r'(?i)lamp|abs?trak', l): continue
        try:
            r = jdih.ambil(l)
            t = lengkapi.teks_pdf(r.content)[0] if l.lower().endswith('.pdf') else teks_html(r.text)
        except Exception as e:
            print('  !', s, l, e); continue
        if len(re.sub(r'\s', '', t)) > 400: txt = t; m['naskah_url'] = l; break
    if not txt: print(s, 'tanpa naskah', len(links)); continue
    ps = lengkapi.pecah_teks(txt)
    if ps:
        simpan(os.path.join(INBOX, s, 'pasal.json'), ps); m['pasal_terbaca'] = len(ps)
        m['catatan_cek'] = [c for c in m.get('catatan_cek', []) if 'PDF' not in c] + ['Teks dari naskah JDIH: ' + m['naskah_url']]
        simpan(f, m)
    print(s, len(ps), 'pasal', flush=True)
