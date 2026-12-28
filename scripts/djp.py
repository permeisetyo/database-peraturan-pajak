"""Pembaca peraturan dari situs resmi DJP (https://www.pajak.go.id/id/peraturan).

- daftar(tipe, cursor): API daftar peraturan (UU, PP, PERPRES, PMK, KMK, PER-DJP, SE-DJP), 50 per halaman.
- baca(href): halaman detail -> metadata, teks per pasal (dari naskah HTML yang rapi), lampiran,
  riwayat (Mengubah / Diubah oleh / Mencabut / Dicabut oleh) dan peraturan terkait.
"""
import teks
import json, re, time, requests
from bs4 import BeautifulSoup
import kode

BASE = 'https://www.pajak.go.id'
API = BASE + '/api/v1/datasets/peraturan'
TIPE = ['UU', 'PP', 'PERPRES', 'PMK', 'KMK', 'PER-DJP']  # SE tidak tersedia di portal baru DJP (filter tak dikenal = semua jenis)
UA = 'database-peraturan-pajak/1.0 (pengambilan berkala; hubungi pemilik repo)'
JEDA = 2.0
SES = requests.Session(); SES.headers['User-Agent'] = UA
_last = [0.0]
BULAN = {'jan': 1, 'feb': 2, 'mar': 3, 'apr': 4, 'mei': 5, 'may': 5, 'jun': 6, 'jul': 7, 'agu': 8, 'agt': 8, 'aug': 8,
         'sep': 9, 'okt': 10, 'oct': 10, 'nov': 11, 'des': 12, 'dec': 12}
RIWAYAT = [(r'dicabut sebagian', 'MENCABUT_SEBAGIAN', 'masuk'), (r'mencabut sebagian', 'MENCABUT_SEBAGIAN', 'keluar'),
           (r'dicabut', 'MENCABUT', 'masuk'), (r'mencabut', 'MENCABUT', 'keluar'),
           (r'diubah', 'MENGUBAH', 'masuk'), (r'mengubah', 'MENGUBAH', 'keluar'),
           (r'dilaksanakan|diatur lebih lanjut', 'MELAKSANAKAN', 'masuk'), (r'melaksanakan', 'MELAKSANAKAN', 'keluar')]

def ambil(url, **kw):
    tunggu = JEDA - (time.time() - _last[0])
    if tunggu > 0: time.sleep(tunggu)
    _last[0] = time.time()
    for coba in range(3):
        try:
            r = SES.get(url, timeout=60, **kw)
            if r.status_code in (429, 502, 503, 504): time.sleep(20 * (coba + 1)); continue
            return r
        except requests.RequestException:
            if coba == 2: raise
            time.sleep(15)
    return r

def tanggal(s):
    m = re.search(r'(\d{1,2})\s+([A-Za-z]{3})[a-z]*\.?\s+(\d{4})', s or '')
    if not m or m.group(2).lower()[:3] not in BULAN: return None
    return f'{m.group(3)}-{BULAN[m.group(2).lower()[:3]]:02d}-{int(m.group(1)):02d}'

def daftar(tipe, cursor=None, ukuran=50):
    """Satu halaman daftar: (items, cursor_berikutnya)."""
    u = f'{API}?locale=id&sort=terbaru&pageSize={ukuran}&filter.type={tipe}' + (f'&cursor={requests.utils.quote(cursor)}' if cursor else '')
    r = ambil(u); r.raise_for_status()
    d = r.json()['data']
    return d.get('items', []), d.get('nextCursor')

# ---------- naskah HTML -> baris -> pasal ----------
def _label_ol(ol, i):
    """Nomor butir <ol> yang dibuat tampilan (data-list), bukan tertulis di teks."""
    jenis = (ol.get('data-list') or ol.get('type') or 'decimal').lower()
    try: mulai = int(ol.get('start', 1))
    except ValueError: mulai = 1
    n = mulai + i
    if jenis in ('lower-alpha', 'a', 'lower-latin'): return (chr(96 + n) if n <= 26 else 'a' + chr(96 + n - 26)) + '.'
    if jenis in ('upper-alpha', 'A', 'upper-latin'): return chr(64 + n) + '.'
    if 'roman' in jenis or jenis in ('i', 'I'):
        r = ''; v = n
        for k, sym in ((10, 'x'), (9, 'ix'), (5, 'v'), (4, 'iv'), (1, 'i')):
            while v >= k: r += sym; v -= k
        return (r.upper() if jenis.startswith('upper') or jenis == 'I' else r) + '.'
    return f'{n}.'

def _bersih(t):
    return re.sub(r'\s+', ' ', (t or '').replace('\xa0', ' ')).strip()

def baris_pb(naskah):
    """Bentuk halaman baru pajak.go.id (pb-legal): judul pasal di div[data-subhead], ayat di <tr> (td[data-label]),
    huruf/angka di <ol data-list> (nomornya dibuat tampilan), baris di dalam sel dipisah <br>."""
    from bs4 import NavigableString, Tag
    out = []

    def tulis(gap, label, teks):
        t = _bersih(teks)
        if t or label: out.append((gap, label, t))

    def alir(node, gap, label=''):
        """Tulis isi sebuah wadah; teks pertama memakai label (mis. '(1)' atau 'a.')."""
        buf, lab = [], [label]
        def siram():
            t = ''.join(buf); buf.clear()
            if _bersih(t): tulis(gap, lab[0], t); lab[0] = ''
        for ch in node.children:
            if isinstance(ch, NavigableString):
                buf.append(str(ch)); continue
            if not isinstance(ch, Tag): continue
            nm = ch.name
            if nm == 'br': siram()
            elif nm == 'ol':
                siram()
                if lab[0]: tulis(gap, lab[0], ''); lab[0] = ''
                for i, li in enumerate(ch.find_all('li', recursive=False)):
                    alir(li, gap + 1, _label_ol(ch, i))
            elif nm == 'table':
                siram(); tabel(ch, gap)
            elif nm in ('div', 'p', 'section', 'blockquote'):
                siram()
                if ch.has_attr('data-subhead'): tulis(0, '', ch.get_text(' ')); continue
                g = int(ch['data-indent']) if ch.has_attr('data-indent') and str(ch['data-indent']).isdigit() else gap
                alir(ch, g)
            elif nm in ('script', 'style', 'svg', 'button', 'form', 'input'): continue
            else: buf.append(ch.get_text(' '))
        siram()
        if lab[0]: tulis(gap, lab[0], '')

    def tabel(t, gap):
        g0 = int(t['data-indent']) if t.has_attr('data-indent') and str(t['data-indent']).isdigit() else gap
        for tr in t.find_all('tr'):
            if tr.find_parent('table') is not t: continue
            g, label = g0, ''
            sel = tr.find_all(['td', 'th'], recursive=False)
            isi = []
            for td in sel:
                if td.has_attr('data-gap') and not isi and not label: g += 1; continue
                if td.has_attr('data-label') and not isi: label = _bersih(td.get_text(' ')); continue
                isi.append(td)
            if not isi:
                if label: tulis(g, label, '')
                continue
            for j, td in enumerate(isi):
                if _bersih(td.get_text(' ')) in (':', ''): 
                    if j == len(isi) - 1 and label: tulis(g, label, '')
                    continue
                alir(td, g, label if label else ''); label = ''

    alir(naskah, 0)
    return out

def baris(naskah):
    """Setiap <tr> jadi satu baris: (kedalaman, label, teks). Kolom kosong di depan (data-gap) = kedalaman."""
    out = []
    for el in naskah.find_all(['tr', 'p']):
        if el.name == 'p' and el.find_parent('tr'): continue
        if el.name == 'p':
            t = re.sub(r'\s+', ' ', el.get_text(' ')).strip()
            if t: out.append((0, '', t))
            continue
        gap, label, isi, pecahan = 0, '', [], None
        for td in el.find_all(['td', 'th'], recursive=False):
            t = re.sub(r'\s+', ' ', td.get_text(' ')).replace('\xa0', ' ').strip()
            if td.has_attr('data-gap') and not isi and not label: gap += 1; continue
            if td.has_attr('data-label') and not isi: label = t; continue
            ps = td.find_all('p')
            if len(ps) > 1 and not isi:  # satu sel berisi banyak paragraf (mis. naskah UU lama): tiap paragraf satu baris
                pecahan = [re.sub(r'\s+', ' ', p.get_text(' ')).replace('\xa0', ' ').strip() for p in ps]
                pecahan = [x for x in pecahan if x]; continue
            if t and t != ':': isi.append(t)
        if pecahan:
            for i, x in enumerate(pecahan): out.append((gap, label if i == 0 else '', x))
            continue
        teks = ' '.join(isi).strip()
        if teks or label: out.append((gap, label, teks))
    return out

PASAL = re.compile(r'^Pasal\s+(\d+[A-Z]?|[IVXLC]+)$')
# diktum keputusan (KMK, KEP, Keppres): KESATU, KEDUA, ... KEDUA PULUH SATU
DIKTUM = re.compile(r'^(PERTAMA|KE(?:SATU|DUA|TIGA|EMPAT|LIMA|ENAM|TUJUH|DELAPAN|SEMBILAN|SEPULUH|SEBELAS)(?:\s+(?:BELAS|PULUH(?:\s+(?:SATU|DUA|TIGA|EMPAT|LIMA|ENAM|TUJUH|DELAPAN|SEMBILAN))?))?)\s*:?\s*(.*)$')
PEMBACA = 3  # naikkan bila cara membaca naskah berubah, supaya hasil lama dibaca ulang
BAB = re.compile(r'^(BAB\s+[IVXLC]+[A-Z]?)\b\s*(.*)$')

def pasal_dari_baris(rows):
    """Bentuk sama dengan pecah_pasal.py: isi per pasal, ayat '(1) ..', huruf 'a. ..', tingkat 2 diawali dua spasi,
    perintah perubahan '@1. ..' dan judul pasal yang diubah '#Pasal 7'."""
    hasil, cur, bab, dasar, judul = [], None, None, None, False
    for gap, label, teks in rows:
        s = teks.strip()
        if re.match(r'^(Agar setiap orang mengetahuinya|Ditetapkan di)', s): break
        mb = BAB.match(s) if not label else None
        if mb and (cur is None or not re.match(r'^[IVXLC]+$', cur['nomor_pasal'])):
            bab = (mb.group(1) + (' ' + mb.group(2) if mb.group(2) else '')).strip(); judul = True; continue
        roman_ctx = cur is not None and re.match(r'^[IVXLC]+$', cur['nomor_pasal'])
        if not label and not roman_ctx and re.match(r'^(Bagian\s+(Ke\w+|Pertama|Umum)|Paragraf\s+\d+[A-Z]?)$', s):
            judul = True; continue  # judul bagian/paragraf bukan isi pasal
        if judul and not label and not PASAL.match(s) and not DIKTUM.match(s) and len(s) < 300 and not s.endswith(('.', ';', ':')):
            if s.isupper() and bab and '·' not in bab: bab = bab + ' · ' + s
            continue  # baris judul setelah BAB/Bagian/Paragraf
        judul = False
        md = DIKTUM.match(s) if not label else None
        if md and (cur is None or re.match(r'^(KE[A-Z]|PERTAMA$)', cur['nomor_pasal'])):
            cur = {'bab': None, 'nomor_pasal': md.group(1), 'urutan': len(hasil) + 1, '_l': [], '_g': None}
            hasil.append(cur); dasar = None
            if md.group(2).strip(): cur['_l'].append(md.group(2).strip())
            continue
        mp = PASAL.match(s) if not label else None
        if mp:
            no = mp.group(1)
            if cur and re.match(r'^[IVXLC]+$', cur['nomor_pasal']) and not re.match(r'^[IVXLC]+$', no):
                cur['_l'].append(f'#Pasal {no}'); continue  # pasal yang diubah, di dalam Pasal I peraturan perubahan
            cur = {'bab': bab, 'nomor_pasal': no, 'urutan': len(hasil) + 1, '_l': [], '_g': None}
            hasil.append(cur); dasar = None; continue
        if cur is None: continue
        if bab and not label and s.isupper() and len(s) < 160 and not cur['_l'] and cur['bab'] == bab: continue
        if dasar is None: dasar = gap
        if label:
            tingkat = max(0, gap - dasar)
            roman = re.match(r'^[IVXLC]+$', cur['nomor_pasal'])
            if roman and re.match(r'^\d+\.?$', label) and re.match(r'^(Ketentuan|Di antara|Pasal|Lampiran|Penjelasan|Judul|BAB|Bagian|Paragraf|Huruf|Ayat)\b', s):
                cur['_l'].append(f'@{label.rstrip(".")}. {s}'); continue
            lab = label if label.endswith(('.', ')')) else label + '.'
            cur['_l'].append(('  ' * tingkat) + f'{lab} {s}')
        elif s:
            if cur['_l'] and gap > (dasar or 0) and not cur['_l'][-1].startswith(('#', '@')):
                cur['_l'].append(('  ' * max(0, gap - (dasar or 0))) + s)  # lanjutan kalimat setelah daftar
            else:
                cur['_l'].append(s)
    for p in hasil:
        p['isi'] = '\n'.join(p.pop('_l')).strip(); p.pop('_g', None)
    return [p for p in hasil if p['isi']]

SINGKAT = r'^(pph|ppn|ppnbm|pbb|npwp|pkp|bphtb|spt|ssp|skp|stp|ntpn|nik|nitku|ptkp|bkp|jkp|djp|dpp|pmse|umkm|bumn|bumd|apbn|ktp|kpp|p3b|hpp|kup|ri|bea)$'
def kalimat(t):
    """Judul situs ditulis kapital semua: jadikan kalimat biasa, tapi nomor (PER-10/PJ/2024) dan singkatan tetap kapital."""
    if not t or not t.isupper(): return t
    w = t.lower().split(' ')
    out = [x.upper() if re.search(r'\d', x) or re.match(SINGKAT, x.strip('(),.;:')) else x for x in w]
    s = ' '.join(out)
    return s[:1].upper() + s[1:]

def berlaku(pasal):
    """Tanggal mulai berlaku utama (kalimat penutup didahulukan) -- lihat teks.berlaku."""
    return teks.berlaku(pasal)

def berlaku_rinci(pasal):
    """Ketentuan mulai berlaku bertahap, tanpa kalimat penutup -- lihat teks.berlaku_rinci."""
    return teks.berlaku_rinci(pasal)

def pencabutan_dari_teks(pasal):
    """Rujukan yang dicabut di pasal penutup, bila riwayat situs kosong. Rujukan di dalam judul peraturan yang dicabut
    tidak dihitung; pencabutan pasal/lampiran tertentu menjadi MENCABUT_SEBAGIAN (lihat kode.dicabut_dari_kalimat)."""
    out = []
    for p in pasal[-4:]:
        for kal in kode.kalimat_cabut(p['isi']):
            for k, sebagian in kode.dicabut_dari_kalimat(kal):
                if any(o['kode'] == k[3] for o in out): continue
                out.append({'jenis_relasi': 'MENCABUT_SEBAGIAN' if sebagian else 'MENCABUT', 'arah': 'keluar', 'kode': k[3], 'judul': '', 'dari_teks': True})
    return out

def baca(href):
    url = href if href.startswith('http') else BASE + href
    r = ambil(url)
    if r.status_code == 404: return None
    r.raise_for_status()
    soup = BeautifulSoup(r.text, 'html.parser')
    h1 = soup.find('h1'); judul_h1 = h1.get_text(' ', strip=True) if h1 else ''
    k = kode.normalisasi(judul_h1) or kode.normalisasi(href.replace('-', ' '))
    if not k: return {'gagal': f'Nomor tidak dikenali: {judul_h1!r}', 'url_sumber': url}
    jenis, nomor, tahun, lengkap = k
    hero = soup.find(id='page-hero') or soup
    p = h1.find_next('p') if h1 else None
    tentang = re.sub(r'^TENTANG\s+', '', p.get_text(' ', strip=True), flags=re.I) if p else ''
    tgl = None
    for li in hero.select('ul li'):
        tgl = tanggal(li.get_text(' ', strip=True)) or tgl
    naskah = soup.find(id='naskah-peraturan')
    rows = (baris_pb(naskah) if naskah.select_one('.pb-legal,[data-subhead]') else baris(naskah)) if naskah else []
    pasal = pasal_dari_baris(rows) if rows else []
    tb, ket = berlaku(pasal)
    if not tb and ket and re.search(r'ditetapkan', ket, re.I): tb = tgl
    relasi = []
    for li in (soup.select('#s-riwayat li') if soup.find(id='s-riwayat') else []):
        lab = (li.find(attrs={'data-variant': True}) or li).get_text(' ', strip=True).lower()
        teks = li.get_text(' ', strip=True)
        kk = kode.normalisasi(teks)
        if not kk: continue
        for pola, jr, arah in RIWAYAT:
            if re.search(pola, lab):
                a = li.find('a', href=True)
                relasi.append({'jenis_relasi': jr, 'arah': arah, 'kode': kk[3], 'judul': '', 'href': a['href'] if a else None}); break
    if not any(x['jenis_relasi'] == 'MENCABUT' and x['arah'] == 'keluar' for x in relasi):
        relasi += [x for x in pencabutan_dari_teks(pasal) if x['kode'] != lengkap]
    terkait = []
    for art in soup.select('#s-terkait article'):
        a = art.find('a', href=True); kk = kode.normalisasi(a.get_text(' ', strip=True)) if a else None
        if kk and kk[3] != lengkap: terkait.append({'kode': kk[3], 'href': a['href']})
    lampiran = []
    naskah_pdf = None
    for a in soup.select('#s-lampiran a[href]'):
        u = a['href'] if a['href'].startswith('http') else BASE + a['href']
        t = a.get_text(' ', strip=True)
        if 'naskah' in a['href'].lower() or 'naskah' in t.lower(): naskah_pdf = u
        else: lampiran.append({'judul': t, 'url': u})
    return {'kode': lengkap, 'jenis_kode': jenis, 'nomor': nomor, 'tahun': tahun, 'nomor_lengkap': lengkap,
            'judul': kalimat(tentang), 'tgl_ditetapkan': tgl, 'tgl_berlaku': tb, 'ket_berlaku': ket,
            'url_sumber': url, 'pdf': naskah_pdf, 'lampiran_url': lampiran, 'relasi': relasi, 'terkait': terkait,
            'sumber': 'pajak.go.id', 'pembaca': PEMBACA, '_pasal': pasal, 'berlaku_rinci': berlaku_rinci(pasal), 'baris_naskah': len(rows),
            '_teks': '\n'.join(t for _, _, t in rows) if rows and not pasal else ''}
