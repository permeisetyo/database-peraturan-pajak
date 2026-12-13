"""JDIH BPK (peraturan.bpk.go.id) -- sumber resmi cadangan untuk PDF naskah UU, Perppu, PP, Perpres, Keppres, PMK, KMK
bila naskah di pajak.go.id dan JDIH Kemenkeu tidak tersedia atau tautannya rusak.

  cari_pdf(kode, nomor, tahun) -> URL PDF atau None
Alur: halaman pencarian (?nomor=&tahun=&jenis=) -> halaman Details yang judulnya cocok -> tautan /Download/<id>/<berkas>.pdf
"""
import re, time
import requests

BASE = 'https://peraturan.bpk.go.id'
JENIS = {'UU': 8, 'PERPPU': 9, 'PP': 10, 'PERPRES': 11, 'KEPPRES': 12, 'PMK': 42, 'KMK': 66}
UA = 'database-peraturan-pajak/1.0 (pengambilan berkala; hubungi pemilik repo)'
JEDA = 2.0
SES = requests.Session(); SES.headers['User-Agent'] = UA
_last = [0.0]

def ambil(url, **kw):
    tunggu = JEDA - (time.time() - _last[0])
    if tunggu > 0: time.sleep(tunggu)
    _last[0] = time.time()
    for coba in range(3):
        try:
            return SES.get(url, timeout=60, **kw)
        except requests.RequestException:
            if coba == 2: raise
            time.sleep(5 * (coba + 1))

def cari_pdf(kode, nomor, tahun):
    j = JENIS.get((kode or '').upper())
    if not j or not tahun: return None
    no = re.match(r'\d+', str(nomor or ''))
    if not no: return None
    no = no.group(0)
    r = ambil(f'{BASE}/Search', params={'keywords': '', 'tentang': '', 'nomor': no, 'tahun': tahun, 'jenis': j})
    if r.status_code != 200: return None
    det = None
    for href, teks in re.findall(r'href="(/Details/\d+/[^"]+)"[^>]*>([^<]*)<', r.text):
        if re.search(rf'\b(?:No\.?|Nomor)\s*{no}\b.*\b{tahun}\b', teks, re.I) or re.search(rf'-no-{no}-tahun-{tahun}$', href):
            det = href; break
    if not det:
        m = re.search(rf'href="(/Details/\d+/[a-z-]*-no-{no}-tahun-{tahun})"', r.text)
        det = m.group(1) if m else None
    if not det: return None
    d = ambil(BASE + det)
    if d.status_code != 200: return None
    dl = [x for x in re.findall(r'(/Download/\d+/[^"\'\s<>`]+?\.pdf)', d.text, re.I)]
    return BASE + dl[0] if dl else None
