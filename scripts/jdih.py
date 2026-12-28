"""Pembaca halaman detail JDIH Kemenkeu (https://jdih.kemenkeu.go.id/dok/<kode>-<nomor>-tahun-<tahun>)."""
import re, time, requests
import kode as KD
from bs4 import BeautifulSoup

BASE = 'https://jdih.kemenkeu.go.id'
UA = 'database-peraturan-pajak/1.0 (cek harian; hubungi pemilik repo)'
JEDA = 3  # detik antar-permintaan: jangan membebani situs JDIH
SES = requests.Session(); SES.headers['User-Agent'] = UA
_last = [0.0]

def ambil(url, **kw):
    tunggu = JEDA - (time.time() - _last[0])
    if tunggu > 0: time.sleep(tunggu)
    _last[0] = time.time()
    return SES.get(url, timeout=60, **kw)

LABEL = ['Kode', 'Judul', 'Nomor', 'Tahun', 'Jenis Peraturan', 'Singkatan Jenis', 'T.E.U.', 'Bidang', 'Subyek',
         'Tanggal Penetapan', 'Tanggal Pengundangan', 'Tanggal Berlaku', 'Tempat Terbit', 'Sumber', 'Status']
BULAN = {'jan': 1, 'feb': 2, 'mar': 3, 'apr': 4, 'mei': 5, 'may': 5, 'jun': 6, 'jul': 7, 'agu': 8, 'aug': 8, 'sep': 9,
         'okt': 10, 'oct': 10, 'nov': 11, 'des': 12, 'dec': 12}
KODE_RE = r'((?:UU|PERPPU|PP|PERPRES|PMK|KMK|PER|KEP|SE)\s+\d+[A-Z]?\s+TAHUN\s+\d{4}|\d+/(?:PMK|KMK)\.\d+/\d{4}|\d+/MK/[A-Z.\d]+/\d{4}|(?:PER|SE|KEP)-\d+/(?:PJ|BC|PB)(?:\.\d+)?/\d{4})'
KODE = KODE_RE
REL = [(r'mencabut sebagian', 'MENCABUT_SEBAGIAN', 'keluar'), (r'mencabut', 'MENCABUT', 'keluar'), (r'mengubah', 'MENGUBAH', 'keluar'),
       (r'dicabut (?:dengan|oleh)', 'MENCABUT', 'masuk'), (r'diubah (?:dengan|oleh)', 'MENGUBAH', 'masuk')]

def tanggal(s):
    m = re.search(r'(\d{1,2})\s+([A-Za-z]{3})[a-z]*\.?\s+(\d{4})', s or '')
    if not m or m.group(2).lower()[:3] not in BULAN: return None
    return f'{m.group(3)}-{BULAN[m.group(2).lower()[:3]]:02d}-{int(m.group(1)):02d}'

def url_dok(kode, nomor, tahun):
    return f'{BASE}/dok/{kode.lower()}-{nomor}-tahun-{tahun}'

def baca(kode, nomor, tahun):
    """Kembalikan dict metadata, atau None bila dokumen belum ada. Halaman Next.js bisa membalas 200
    untuk dokumen yang tidak ada, jadi keberadaan dicek dari teks kode (mis. 'PMK 80 TAHUN 2026')."""
    url = url_dok(kode, nomor, tahun)
    r = ambil(url)
    if r.status_code == 404: return None
    r.raise_for_status()
    soup = BeautifulSoup(r.text, 'html.parser')
    teks = soup.get_text('\n')
    kode_lengkap = f'{kode.upper()} {nomor} TAHUN {tahun}'
    if kode_lengkap not in re.sub(r'\s+', ' ', teks.upper()):
        return None
    baris = [b.strip() for b in teks.split('\n') if b.strip()]
    meta = {'kode': kode_lengkap, 'jenis_kode': kode.upper(), 'nomor': nomor, 'tahun': tahun, 'url_sumber': url}
    for i, b in enumerate(baris):
        for lab in LABEL:
            if b == lab and i + 1 < len(baris) and baris[i + 1] not in LABEL:
                meta.setdefault(lab, baris[i + 1])
            elif b.startswith(lab + ':'):
                meta.setdefault(lab, b[len(lab) + 1:].strip())
    pdf = [a['href'] for a in soup.find_all('a', href=True) if '/api/download/' in a['href'] and a['href'].lower().endswith('.pdf') and '/abtrak/' not in a['href'].lower()]
    meta['pdf'] = (BASE + pdf[0] if pdf[0].startswith('/') else pdf[0]) if pdf else naskah_url(r.text)
    datar = re.sub(r'\s+', ' ', teks)
    relasi = []
    for pola, jenis, arah in REL:
        for m in re.finditer(r'(?i)(?:dokumen ini )?\b' + pola + r'\s+' + KODE + r'\s+tentang\s+(.{0,160}?)(?=\s+(?:\d{2} [A-Z][a-z]{2} \d{4}|Dokumen ini|Mencabut|Mengubah|Dicabut|Diubah)|$)', datar):
            item = {'jenis_relasi': jenis, 'arah': arah, 'kode': m.group(1).upper(), 'judul': m.group(2).strip()}
            if item not in relasi and not any(x['kode'] == item['kode'] and x['arah'] == arah for x in relasi):
                relasi.append(item)
    meta['relasi'] = relasi
    meta['judul'] = meta.get('Judul')
    meta['tgl_ditetapkan'] = tanggal(meta.get('Tanggal Penetapan'))
    meta['tgl_diundangkan'] = tanggal(meta.get('Tanggal Pengundangan'))
    meta['tgl_berlaku'] = tanggal(meta.get('Tanggal Berlaku'))
    meta['_html'] = r.text
    return meta


def daftar_tahun(tahun, halaman):
    """Satu halaman hasil pencarian JDIH per tahun (10 dokumen): [(slug, teks_kartu)], ada_halaman_berikutnya."""
    r = ambil(f'{BASE}/search?tahun={tahun}&page={halaman}')
    r.raise_for_status()
    soup = BeautifulSoup(r.text, 'html.parser')
    out, lihat = [], set()
    for a in soup.select('a[href^="/dok/"]'):
        s = a['href'].split('/dok/')[1].split('?')[0]
        if s in lihat: continue
        lihat.add(s)
        kartu = a
        for _ in range(6):
            if kartu.parent is None: break
            kartu = kartu.parent
            if len(kartu.get_text(' ', strip=True)) > 120: break
        out.append((s, kartu.get_text(' ', strip=True)))
    berikut = bool(soup.select_one(f'a[href*="page={halaman + 1}"]'))
    return out, berikut

def naskah_url(html):
    """Alamat naskah di halaman dokumen JDIH. Urutan: PDF ber-UUID, lalu fulltext PDF, lalu fulltext HTM
    (peraturan lama). Berkas 'abtrak' (abstrak) tidak dipakai."""
    u = re.findall(r'(?:https://jdih\.kemenkeu\.go\.id)?/api/download/[0-9a-fA-F-]{36}/[^"\'<>]+?\.pdf(?=["\'])', html, re.I)
    u += re.findall(r'(?:https://jdih\.kemenkeu\.go\.id)?/api/download/fulltext/\d{4}/[^"\'<>]+?\.pdf(?=["\'])', html, re.I)
    u += re.findall(r'(?:https://jdih\.kemenkeu\.go\.id)?/api/download/fulltext/\d{4}/[^"\'\s<>]+?\.html?', html, re.I)
    u = [x for x in u if '/abtrak/' not in x.lower()]
    if not u: return None
    u = u[0].replace(' ', '%20')   # nama berkas bisa berspasi ("SE 13 BC 2023.pdf")
    return BASE + u if u.startswith('/') else u

def baca_slug(slug):
    """Seperti baca(), tapi dari alamat /dok/<slug> hasil daftar_tahun (format nomor apa pun)."""
    url = f'{BASE}/dok/{slug}'
    r = ambil(url)
    if r.status_code == 404: return None
    r.raise_for_status()
    soup = BeautifulSoup(r.text, 'html.parser')
    teks = soup.get_text('\n')
    baris = [b.strip() for b in teks.split('\n') if b.strip()]
    meta = {'url_sumber': url}
    for i, b in enumerate(baris):
        for lab in LABEL + ['Tipe Dokumen']:
            if b == lab and i + 1 < len(baris) and baris[i + 1] not in LABEL:
                meta.setdefault(lab, baris[i + 1])
    if meta.get('Tipe Dokumen') and meta['Tipe Dokumen'].lower() != 'peraturan': return None
    k = KD.normalisasi(meta.get('Kode', '')) or KD.normalisasi(slug.replace('-', ' '))
    if not k: return None
    meta.update({'kode': k[3], 'jenis_kode': k[0], 'nomor': k[1], 'tahun': k[2], 'nomor_lengkap': k[3]})
    meta['pdf'] = naskah_url(r.text)
    datar = re.sub(r'\s+', ' ', teks)
    relasi = []
    for pola, jenis, arah in REL:
        for m in re.finditer(r'(?i)\b' + pola + r'\s+' + KODE_RE + r'\s+tentang\s+(.{0,160}?)(?=\s+(?:\d{2} [A-Z][a-z]{2} \d{4}|Dokumen ini|Mencabut|Mengubah|Dicabut|Diubah)|$)', datar):
            kk = KD.normalisasi(m.group(1))
            if kk and not any(x['kode'] == kk[3] and x['arah'] == arah for x in relasi):
                relasi.append({'jenis_relasi': jenis, 'arah': arah, 'kode': kk[3], 'judul': m.group(2).strip()})
    meta['relasi'] = relasi
    meta['judul'] = meta.get('Judul')
    meta['tgl_ditetapkan'] = tanggal(meta.get('Tanggal Penetapan'))
    meta['tgl_diundangkan'] = tanggal(meta.get('Tanggal Pengundangan'))
    meta['tgl_berlaku'] = tanggal(meta.get('Tanggal Berlaku'))
    hdr = re.search(r'(Berlaku|Tidak Berlaku|Dicabut|Diubah)\s*Abstrak', datar)
    if hdr and not meta.get('Status'): meta['Status'] = hdr.group(1)
    meta['_html'] = ''
    return meta
