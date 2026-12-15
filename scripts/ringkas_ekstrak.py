"""Ringkasan ekstraktif untuk peraturan yang belum punya ringkasan tertulis.

Tidak mengarang: isi ringkasan disusun dari judul, relasi (mengubah/mencabut) di database, dan kalimat-kalimat
pasal yang memuat ketentuan pokok (tarif, batas waktu, kewajiban, pengecualian, mulai berlaku). Kalimat diambil
apa adanya dari naskah, hanya dipendekkan rujukan "sebagaimana dimaksud ...".

Keluaran: data/ringkasan_ekstrak.json  [{peraturan_id, isi, poin_penting}]
Pemakaian: python scripts/ringkas_ekstrak.py [--db data/db_dasar.json] [--pasal data/pasal]
"""
import argparse, json, os, re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

NAMA_JENIS = {'UU': 'Undang-undang', 'PERPPU': 'Perppu', 'PP': 'Peraturan Pemerintah', 'PERPRES': 'Peraturan Presiden',
              'KEPPRES': 'Keputusan Presiden', 'PMK': 'Peraturan Menteri Keuangan', 'KMK': 'Keputusan Menteri Keuangan',
              'PER': 'Peraturan Direktur Jenderal', 'KEP': 'Keputusan Direktur Jenderal', 'SE': 'Surat Edaran'}

PENTING = [
    (r'\d+(,\d+)?\s*%|persen', 4), (r'Rp\s?\d', 3), (r'paling (lama|lambat|singkat|sedikit|banyak|tinggi|rendah)', 3),
    (r'\bdibebaskan\b|tidak dipungut|tidak dikenakan|dikecualikan|ditanggung pemerintah', 3),
    (r'\bwajib\b', 2), (r'\btarif\b', 2), (r'jangka waktu|hari kerja|bulan|tahun pajak|masa pajak', 1),
    (r'dikenai sanksi|denda', 2), (r'berlaku (sejak|mulai|pada)|mulai berlaku', 1), (r'permohonan', 1),
]
RUJUK = re.compile(r'\s*sebagaimana (dimaksud|tercantum|diatur) (?:(?:dalam|pada) )?(Pasal \d+[A-Z]?|ayat \(?\d+[a-z]?\)?|huruf [a-z]|angka \d+|dan|,|\s)+', re.I)
BUANG = re.compile(r'^(Dalam (Peraturan|Keputusan|Undang)[^,]{0,60} ini yang dimaksud|Yang dimaksud dengan)|'
                   r'^(Cukup jelas|Ditetapkan di|Diundangkan di|Agar setiap orang)', re.I)

AKR = {w.lower(): w for w in ['PPN', 'PPnBM', 'PPh', 'PBB', 'BPHTB', 'NPWP', 'NPPKP', 'PKP', 'SPT', 'LPG', 'BBM', 'PT', 'DPR', 'APBN',
       'NJOP', 'UMKM', 'KEK', 'BUMN', 'BUMD', 'P3B', 'SKP', 'STP', 'SPPT', 'Indonesia', 'Republik', 'Dirjen', 'Pertamina', 'Persero',
       'IKN', 'ASEAN', 'WTO', 'CEPA', 'Jakarta', 'Batam', 'Bintan', 'Karimun', 'Sabang']}
AKRONIM = re.compile(r'\b(' + '|'.join(re.escape(k) for k in AKR) + r')\b', re.I)


def bersih(t):
    t = re.sub(r'\s+', ' ', t or '').strip()
    t = re.sub(r'\s*sebagaimana dimaksud (dalam|pada) (Pasal \d+[A-Z]?|ayat \(\d+[a-z]?\)|huruf [a-z]|angka \d+|dan|,|\s)+', ' ', t)
    t = re.sub(r'\(([a-z ]+(puluh|belas|ratus|ribu)?[a-z ]*)\)', '', t)   # "(tiga puluh)" setelah angka
    t = re.sub(r'\s+([,.;:])', r'\1', t)
    t = re.sub(r'(\d), (\d)', r'\1,\2', t)
    t = re.sub(r'\s{2,}', ' ', t)
    t = re.sub(r'([:;.])\s*[a-z]\.?\s*$', r'\1', t)   # "... sebagai berikut: a." / "... Nilai. c."
    t = re.sub(r'^\W+', '', t).strip(' ;.')
    return t


def kalimat(isi):
    isi = re.sub(r'\s+', ' ', isi or '')
    isi = RUJUK.sub(' ', isi)                                 # buang rujukan dulu, baru pecah per ayat
    isi = re.sub(r'(^|(?<=[.:;]))\s*\(\d+[a-z]?\)\s+', '\n', isi)   # "(2) ..." di awal kalimat = ayat baru
    out = []
    for blok in isi.split('\n'):
        for k in re.split(r'(?<=[a-z0-9\)])[.;]\s+(?=[A-Z])', blok):
            k = bersih(k)
            if 60 <= len(k) <= 300: out.append(k)
    return out


def layak(k):
    if BUANG.search(k) or k.endswith(':') or re.search(r'\s[a-z]\.?$', k): return False
    huruf = sum(c.isalpha() for c in k)
    if huruf < .6 * len(k): return False                  # sisa tabel / OCR rusak
    if re.search(r'[^\x00-\x7FÀ-ɏ–—’“”•]', k): return False
    if k.count('…') or k.count('....'): return False
    if re.match(r'^[a-z]\.\s', k): return False           # potongan butir
    if re.match(r'^(,|dan |atau |yang |dilakukan |kepada |terhadap |untuk |dengan |serta |maka |sehingga |sepanjang |dalam hal ini)', k, re.I): return False
    if re.search(r';\s*[a-z]\.\s', k) or re.search(r'\b[a-z]\.\s.*\b[a-z]\.\s', k): return False   # daftar butir terpotong
    if k.count('(') != k.count(')'): return False
    if re.search(r'^[A-Z][^,]{2,80}? (adalah|yang selanjutnya disebut|yang selanjutnya disingkat) ', k): return False   # definisi
    if re.search(r'\s\d{1,3}\.\s', k) or re.search(r'\s\d{1,3}\.$', k): return False   # butir bernomor ikut terambil
    if re.search(r'(;|\b(dan|atau))\s*[a-z]\.?$', k): return False
    return True


def skor(k):
    return sum(b for r, b in PENTING if re.search(r, k, re.I))


def ringkas(p, ps, jenis, rel_ke, nama_per):
    pasal = [x for x in ps if str(x.get('nomor_pasal')) not in ('1',) and not str(x.get('nomor_pasal', '')).upper().startswith('PENJ')]
    kal = []
    for i, x in enumerate(pasal):
        for k in kalimat(x.get('isi')):
            if layak(k): kal.append((skor(k) - i * .02, i, k))
    # pilih kalimat terbaik tanpa yang mirip
    pilih = []
    for s, i, k in sorted(kal, key=lambda z: -z[0]):
        if s < 2: break
        kunci = set(re.findall(r'[a-z]{5,}', k.lower()))
        if any(len(kunci & set(re.findall(r'[a-z]{5,}', q.lower()))) > .6 * max(1, len(kunci)) for _, q in pilih): continue
        pilih.append((i, k))
        if len(pilih) >= 4: break
    pilih.sort()
    mulai = next((k for x in reversed(pasal) for k in kalimat(x.get('isi')) if re.search(r'mulai berlaku', k, re.I) and len(k) < 200), None)

    jd = re.sub(r'\s+', ' ', p.get('judul') or '').strip().rstrip('.')
    hb = [c for c in jd if c.isalpha()]
    if hb and sum(c.isupper() for c in hb) > .5 * len(hb): jd = jd.capitalize()
    jd = AKRONIM.sub(lambda m: AKR[m.group(0).lower()], jd)
    jd = re.sub(r'\bBEA\b', 'bea', jd)
    jd = re.sub(r'^(peraturan|keputusan) menteri keuangan tentang\s+', '', jd, flags=re.I)
    jd = re.sub(r'\b(januari|februari|maret|april|mei|juni|juli|agustus|september|oktober|november|desember)\b', lambda m: m.group(0).capitalize(), jd)
    nj = NAMA_JENIS.get(jenis, jenis)
    nl = p.get('nomor_lengkap') or ''
    if jenis in ('PER', 'KEP', 'SE'): nj += ' Pajak' if '/PJ' in nl else ' Bea dan Cukai' if '/BC' in nl else ''
    w0 = jd.split(' ')[0] if jd else ''
    isi = f"{nj} tentang {jd[0].lower() + jd[1:] if jd and w0 not in AKR.values() and not w0[1:2].isupper() else jd}."
    ubah = [nama_per(r['ke_id']) for r in rel_ke if r['jenis_relasi'] == 'MENGUBAH']
    cabut = [nama_per(r['ke_id']) for r in rel_ke if r['jenis_relasi'] in ('MENCABUT', 'MENCABUT_SEBAGIAN')]
    if ubah: isi += f" Mengubah {', '.join(u for u in ubah[:3] if u)}."
    if cabut: isi += f" Mencabut {', '.join(c for c in cabut[:3] if c)}{' dan lainnya' if len(cabut) > 3 else ''}."
    poin = [k[0].upper() + k[1:] + ('' if k.endswith('.') else '.') for _, k in pilih]
    if mulai and all(mulai[:40] not in q for q in poin): poin.append(mulai[0].upper() + mulai[1:] + ('' if mulai.endswith('.') else '.'))
    if not poin: return None
    return {'peraturan_id': p['id'], 'isi': isi, 'poin_penting': '\n'.join(poin)}


def buat(db, pasal_dir, kecuali=()):
    jk = {j['id']: j['kode'] for j in db['jenis_peraturan']}
    by = {p['id']: p for p in db['peraturan']}
    nama_per = lambda i: (by.get(i) or {}).get('nomor_lengkap')
    rel = {}
    for r in db['relasi_peraturan']: rel.setdefault(r['dari_id'], []).append(r)
    hasil = []
    for p in db['peraturan']:
        if p['id'] in kecuali: continue
        fp = os.path.join(pasal_dir, f"{p['id']}.json")
        if not os.path.exists(fp): continue
        try: r = ringkas(p, json.load(open(fp, encoding='utf8')), jk.get(p['jenis_id'], ''), rel.get(p['id'], []), nama_per)
        except Exception as e: print('!', p['id'], e); continue
        if r: hasil.append(r)
    return hasil


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--db', default=os.path.join(ROOT, 'data', 'db_dasar.json'))
    ap.add_argument('--pasal', default=os.path.join(ROOT, 'data', 'pasal'))
    ap.add_argument('--keluar', default=os.path.join(ROOT, 'data', 'ringkasan_ekstrak.json'))
    a = ap.parse_args()
    db = json.load(open(a.db, encoding='utf8'))
    jk = {j['id']: j['kode'] for j in db['jenis_peraturan']}
    by = {p['id']: p for p in db['peraturan']}
    nama_per = lambda i: (by.get(i) or {}).get('nomor_lengkap')
    rel = {}
    for r in db['relasi_peraturan']: rel.setdefault(r['dari_id'], []).append(r)
    tulis = set()
    f = os.path.join(ROOT, 'data', 'ringkasan_tulis.json')
    if os.path.exists(f): tulis = {r.get('peraturan_id') for r in json.load(open(f, encoding='utf8'))}
    hasil = []
    for p in db['peraturan']:
        if p['id'] in tulis: continue
        fp = os.path.join(a.pasal, f"{p['id']}.json")
        if not os.path.exists(fp): continue
        try: r = ringkas(p, json.load(open(fp, encoding='utf8')), jk.get(p['jenis_id'], ''), rel.get(p['id'], []), nama_per)
        except Exception as e: print('!', p['id'], e); continue
        if r: hasil.append(r)
    json.dump(hasil, open(a.keluar, 'w', encoding='utf8'), ensure_ascii=False, indent=1)
    print(f'{len(hasil)} ringkasan ekstraktif → {a.keluar}')


if __name__ == '__main__':
    main()
