"""Cek status peraturan lama yang tampil 'Berlaku' ke JDIH Kemenkeu (sumber resmi).

Daftar id di data/cek_status_daftar.json ('ids'); hasil per id di 'hasil':
  kondisi  'ok'           halaman JDIH ditemukan dan nomornya cocok
           'tidak_ada'    JDIH tidak punya dokumen ini (semua alamat yang dicoba kosong)
           'tidak_dicek'  jenis yang tidak dimuat JDIH Kemenkeu (PER/KEP/SE Dirjen)
           'galat'        gangguan jaringan/server; dicoba lagi pada jalan berikutnya (paling banyak 3 kali)
  status, dicabut_oleh, dicabut_sebagian_oleh, diubah_oleh, lebih_baru, url
Hasil ini hanya bahan tinjauan; tidak langsung mengubah relasi atau status di aplikasi.
"""
import json, os, re, sys, time, argparse
from datetime import date
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kode as KD
from bs4 import BeautifulSoup

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
F = os.path.join(ROOT, 'data', 'cek_status_daftar.json')
SELESAI = ('ok', 'tidak_ada')
MAKS_COBA = 3

def kunci(s):
    """(jenis, nomor, tahun) tanpa unit, supaya 'PMK 101 Tahun 2016' sama dengan '101/PMK.010/2016'."""
    k = KD.normalisasi(s or '')
    return (k[0], str(k[1]).split('/')[0].lower(), k[2]) if k else None

def slug_jdih(p):
    """Alamat /dok/<slug> yang mungkin dipakai JDIH, paling mungkin lebih dulu. Angka unit (01, 010) tidak diubah."""
    s = []
    nl = p.get('nomor_lengkap') or ''
    m = re.match(r'0*(\d+[a-z]?)/(KMK|PMK|KM)\.(\d+)/(\d{4})$', nl, re.I)
    if m:
        s.append(f'{m.group(1).lower()}-{m.group(2).lower()}-{m.group(3)}-{m.group(4)}')
    m = re.match(r'(UU|PERPPU|PP|PERPRES|KEPPRES|PMK) (\d+[a-z]?) Tahun (\d{4})$', nl, re.I)
    if m:
        jen, no, th = m.group(1).lower(), m.group(2), m.group(3)
        # PMK lama di JDIH memakai nomor ber-unit (101-pmk-010-2016); unitnya diambil dari alamat pajak.go.id bila ada
        u = (p.get('url_sumber') or '').lower()
        for mm in re.finditer(r'(?<![0-9])0*(\d+[a-z]?)-pmk-(\d+)-(\d{4})', u):
            if jen == 'pmk' and mm.group(1) == no.lower() and mm.group(3) == th:
                s.append(f'{no.lower()}-pmk-{mm.group(2)}-{th}')
        s.append(f'{jen}-{no.lower()}-tahun-{th}')
    u = p.get('url_sumber') or ''
    if 'jdih.kemenkeu.go.id/dok/' in u:
        s.insert(0, u.rstrip('/').split('/dok/')[-1].split('?')[0].replace('/summary', ''))
    return list(dict.fromkeys(x for x in s if x))[:3]

def urai(html, nomor_target):
    """Baca halaman ringkasan JDIH. Kembalikan (kondisi, data)."""
    t = re.sub(r'\s+', ' ', BeautifulSoup(html, 'html.parser').get_text(' ')).strip()
    if len(t) < 200:
        return 'tidak_ada', {}
    m = re.search(r'\b(Tidak Berlaku|Dicabut Sebagian|Dicabut|Berlaku|Diubah|Belum Berlaku)\s+(?=Fulltext|Abstrak|Pratinjau|Tinjauan|Tersedia)', t)
    kepala = t[max(0, (m.start() if m else 400) - 200):(m.start() if m else 400)]
    kt = kunci(nomor_target)
    ada = {kunci(x) for x in re.findall(r'\S+(?: TAHUN \d{4})?', kepala)}
    # nomor yang tertulis di kepala halaman harus sama dengan peraturan yang dicek (JDIH membalas 200 untuk alamat apa pun)
    if not m and 'Beranda Dokumen' not in t and 'Dokumen Hukum' in t:
        # kerangka situs (menu saja) tanpa isi dokumen: JDIH tidak punya dokumen di alamat ini
        return 'tidak_ada', {}
    if not m and not (ada - {None}):
        # halaman tidak berbentuk halaman dokumen (sedang dimuat/galat server): ulangi nanti, jangan dianggap tidak ada
        return 'galat', {'galat': 'halaman tak terduga', 'cuplikan': t[:150] + ' ... ' + t[-150:]}
    if kt and kt not in ada and not re.search(re.escape(nomor_target), kepala, re.I):
        return 'beda_dokumen', {'kepala': kepala[-120:]}
    d = {'status': m.group(1) if m else None, 'dicabut_oleh': [], 'dicabut_sebagian_oleh': [], 'diubah_oleh': [],
         'lebih_baru': 'Tersedia peraturan yang lebih baru' in t}
    i = t.find('Riwayat Dokumen')
    riw = t[i:] if i >= 0 else ''
    for mm in re.finditer(r'Dokumen ini (dicabut sebagian|dicabut|diubah) (?:oleh|dengan) (.{3,40}?) tentang', riw, re.I):
        k = KD.normalisasi(mm.group(2))
        if not k: continue
        kol = {'dicabut sebagian': 'dicabut_sebagian_oleh', 'dicabut': 'dicabut_oleh', 'diubah': 'diubah_oleh'}[mm.group(1).lower()]
        if k[3] not in d[kol]: d[kol].append(k[3])
    # "diubah oleh X" tanpa "tentang" di akhir daftar
    for mm in re.finditer(r'Dokumen ini (dicabut sebagian|dicabut|diubah) (?:oleh|dengan) ((?:UU|PERPPU|PP|PERPRES|KEPPRES|PMK|KMK) \d+[A-Z]? TAHUN \d{4}|\d+[A-Z]?/(?:PMK|KMK)\.\d+/\d{4})(?! tentang)', riw, re.I):
        k = KD.normalisasi(mm.group(2))
        kol = {'dicabut sebagian': 'dicabut_sebagian_oleh', 'dicabut': 'dicabut_oleh', 'diubah': 'diubah_oleh'}[mm.group(1).lower()]
        if k and k[3] not in d[kol]: d[kol].append(k[3])
    return 'ok', d

def dari_jdih(slug, nomor_target):
    import jdih
    url = f'{jdih.BASE}/dok/{slug}/summary'
    try:
        r = jdih.SES.get(url, timeout=25)
    except Exception as e:
        return 'galat', {'galat': type(e).__name__, 'url': url}
    finally:
        time.sleep(1)
    if r.status_code == 404: return 'tidak_ada', {}
    if r.status_code != 200: return 'galat', {'galat': f'HTTP {r.status_code}', 'url': url}
    k, d = urai(r.text, nomor_target)
    d['url'] = url
    return k, d

DIRJEN = re.compile(r'^(PER|KEP|SE)-0*(\d+[A-Z]?)/(PJ|BC)\.?(\d*)/(\d{4})$', re.I)
SLUG_DIRJEN = re.compile(r'^(?:perdjp-|kepdjp-|se-|perdjbc-|kepdjbc-)?(per|kep|se)-0*(\d+[a-z]?)-?(pj|bc)-?(\d*)-*(\d{4})-?$')

def kunci_slug(sl):
    m = SLUG_DIRJEN.match(sl.lower())
    return (m.group(1), m.group(2), m.group(3), m.group(4).lstrip('0'), m.group(5)) if m else None

def slug_dirjen(p):
    """Alamat JDIH yang mungkin untuk peraturan Dirjen; formatnya beragam (per-14-pj-2019, perdjp-per-06-pj-2019,
    kepdjp-kep-425-pj-2019, per-8pj2025, se-se-01-pj-41-1995, kep-06-pj-1995)."""
    m = DIRJEN.match((p.get('nomor_lengkap') or '').replace(' ', ''))
    if not m: return [], None
    j, no, u, sub, th = m.group(1).lower(), m.group(2).lower(), m.group(3).lower(), m.group(4), m.group(5)
    no2 = no.zfill(2) if no[:1].isdigit() and len(re.match(r'\d+', no).group()) < 2 else no
    us = f'{u}-{sub}' if sub else u
    awal = {'per': 'perdjp-per', 'kep': 'kepdjp-kep', 'se': 'se-se'}[j] if u == 'pj' else j
    c = [f'{j}-{no}-{us}-{th}', f'{j}-{no2}-{us}-{th}', f'{awal}-{no2}-{us}-{th}', f'{awal}-{no}-{us}-{th}', f'{j}-{no}{u}{sub}{th}']
    return list(dict.fromkeys(c)), (j, no, u, sub.lstrip('0'), th)

def cari_dirjen(p, kt):
    """Pencarian JDIH (?q=nomor&tahun=) -- hanya hasil yang alamatnya bernomor sama yang dipakai."""
    import jdih, urllib.parse
    try:
        r = jdih.SES.get(f"{jdih.BASE}/search?q={urllib.parse.quote(p['nomor_lengkap'])}&tahun={kt[4]}", timeout=25)
    except Exception:
        return []
    finally:
        time.sleep(1)
    if r.status_code != 200: return []
    sl = [x['href'].split('/dok/')[1].split('?')[0] for x in BeautifulSoup(r.text, 'html.parser').select('a[href^="/dok/"]')]
    return [x for x in dict.fromkeys(sl) if kunci_slug(x) == kt]

def cek(p, jk):
    if jk.get(p['jenis_id']) in ('PER', 'KEP', 'SE'):
        cand, kt = slug_dirjen(p)
        u = p.get('url_sumber') or ''
        if not kt and 'jdih.kemenkeu.go.id/dok/' in u: cand, kt = [], ('', '', '', '', '')
        if not kt: return {'kondisi': 'tidak_ada', 'alasan': 'nomor tidak terbaca'}
        if 'jdih.kemenkeu.go.id/dok/' in u: cand.insert(0, u.rstrip('/').split('/dok/')[-1].replace('/summary', ''))
        galat = None
        for s in list(dict.fromkeys(cand)) + (cari_dirjen(p, kt) if kt[0] else []):
            k, d = dari_jdih(s, p['nomor_lengkap'])
            if k == 'ok': return {'kondisi': 'ok', **d}
            if k == 'galat': galat = d
        if galat: return {'kondisi': 'galat', **galat}
        return {'kondisi': 'tidak_ada', 'dicoba': cand, 'alasan': 'tidak ada di JDIH Kemenkeu'}
    galat = None
    for s in slug_jdih(p):
        k, d = dari_jdih(s, p['nomor_lengkap'])
        if k == 'ok': return {'kondisi': 'ok', **d}
        if k == 'galat': galat = d
        if k == 'beda_dokumen': print('  ! beda dokumen', s, d.get('kepala'), flush=True)
    if galat: return {'kondisi': 'galat', **galat}
    return {'kondisi': 'tidak_ada', 'dicoba': slug_jdih(p)}

def main():
    a = argparse.ArgumentParser()
    a.add_argument('--menit', type=float, default=300); a.add_argument('--uji', nargs='*')
    a = a.parse_args()
    if a.uji:
        import jdih
        for sl in a.uji:
            if sl.startswith('?'):   # coba halaman pencarian: ?q=PER-10/PJ/2011
                r = jdih.ambil(f'{jdih.BASE}/search{sl}'); soup = BeautifulSoup(r.text, 'html.parser')
                sl2 = list(dict.fromkeys(x['href'] for x in soup.select('a[href^="/dok/"]')))
                print('CARI', sl, r.status_code, len(r.text), sl2[:8], flush=True); continue
            print(sl, dari_jdih(sl, sl), flush=True)
            t = re.sub(r'\s+', ' ', BeautifulSoup(jdih.SES.get(f'{jdih.BASE}/dok/{sl}/summary', timeout=25).text, 'html.parser').get_text(' '))
            i = t.find('Beranda Dokumen'); print('   KEPALA:', t[i:i + 500] if i >= 0 else 'TEKS(' + str(len(t)) + '): ' + t[:300] + ' ... ' + t[-300:]); j = t.find('Riwayat Dokumen'); print('   RIWAYAT:', t[j:j + 400] if j >= 0 else '-', flush=True)
        return
    batas = time.time() + min(a.menit, 320) * 60          # job dibatasi 340 menit; sisakan waktu untuk menyimpan
    d = json.load(open(F, encoding='utf8'))
    db = json.load(open(os.path.join(ROOT, 'data', 'db_dasar.json'), encoding='utf8'))
    jk = {j['id']: j['kode'] for j in db['jenis_peraturan']}
    P = {p['id']: p for p in db['peraturan']}
    simpan = lambda: json.dump(d, open(F, 'w', encoding='utf8'), ensure_ascii=False, indent=0)
    n = beruntun = 0
    for i in d['ids']:
        lama = d['hasil'].get(str(i)) or {}
        if lama.get('kondisi') in SELESAI or i not in P: continue
        if lama.get('kondisi') == 'galat' and lama.get('coba', 0) >= MAKS_COBA: continue
        if time.time() > batas: break
        h = cek(P[i], jk); h['dicek'] = date.today().isoformat()
        if h['kondisi'] == 'galat':
            h['coba'] = lama.get('coba', 0) + 1; beruntun += 1
        else:
            beruntun = 0
        d['hasil'][str(i)] = h; n += 1
        print(i, P[i]['nomor_lengkap'], json.dumps(h, ensure_ascii=False)[:220], flush=True)
        if n % 25 == 0: simpan(); print(n, 'dicek', flush=True)
        if beruntun >= 10: time.sleep(20)
        if beruntun >= 30: print('JDIH tidak bisa dihubungi; berhenti.', flush=True); break
    simpan()
    from collections import Counter
    print(f'Selesai sesi: {n} dicek, total {len(d["hasil"])}/{len(d["ids"])}', dict(Counter(x.get("kondisi") for x in d['hasil'].values())))

if __name__ == '__main__':
    main()
