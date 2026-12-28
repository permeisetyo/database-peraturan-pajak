"""Ambil naskah resmi (JDIH Kemenkeu) peraturan yang disebut sebagai pengganti/pencabut, lalu cari apakah naskahnya
menyebut peraturan sasaran. Masukan/keluaran: kerja/klaim_cek.json."""
import json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import jdih, lengkapi, kode as KD
from bs4 import BeautifulSoup
F = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'kerja', 'klaim_cek.json')
d = json.load(open(F))
def pola(nomor):
    m = re.match(r'0*(\d+)([a-z]?)/(KMK|PMK|KM)\.0*(\d+)/(\d{4})$', nomor, re.I)
    if m:
        no, hf, j, u, th = m.groups(); return rf'(?<![\d/])0*{no}\s*{hf}\s*/\s*{j}\s*\.?\s*0*{u}\s*/\s*{th}'
    return re.escape(nomor)
for it in d:
    it['hasil'] = []
    for s in it['slug']:
        url = f'{jdih.BASE}/dok/{s}/summary'
        try: r = jdih.ambil(url)
        except Exception as e: it['hasil'].append({'slug': s, 'galat': str(e)}); continue
        t = re.sub(r'\s+', ' ', BeautifulSoup(r.text, 'html.parser').get_text(' '))
        if 'Beranda Dokumen' not in t: it['hasil'].append({'slug': s, 'ada': False}); continue
        h = {'slug': s, 'ada': True, 'url': url}
        m = re.search(r'Beranda Dokumen (.{0,400}?) (?:Tidak Berlaku|Dicabut|Berlaku|Diubah)', t); h['judul'] = m.group(1) if m else t[:300]
        i = t.find('Riwayat Dokumen'); h['riwayat'] = t[i:i+1500] if i >= 0 else ''
        pdf = re.findall(r'(?:https://jdih\.kemenkeu\.go\.id)?/api/download/[^"\'\s<>]+\.pdf', r.text)
        teks = ''
        if pdf:
            u = pdf[0] if pdf[0].startswith('http') else jdih.BASE + pdf[0]
            try: teks = lengkapi.teks_pdf(jdih.ambil(u).content)[0] or ''
            except Exception as e: h['galat_pdf'] = str(e)
            h['pdf'] = u
        h['panjang_naskah'] = len(teks)
        for tg in it['target']:
            ms = [teks[max(0, x.start()-300):x.end()+300] for x in re.finditer(pola(tg), teks, re.I)]
            ms += [h['riwayat'][max(0, x.start()-100):x.end()+100] for x in re.finditer(pola(tg), h['riwayat'], re.I)]
            h.setdefault('sebutan', {})[tg] = [re.sub(r'\s+', ' ', x) for x in ms[:3]]
        it['hasil'].append(h)
        print(it['klaim'], s, 'naskah', len(teks), {k: len(v) for k, v in h['sebutan'].items()}, flush=True)
        break
json.dump(d, open(F, 'w'), ensure_ascii=False, indent=1)
