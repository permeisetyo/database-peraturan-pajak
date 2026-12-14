"""Susun ulang lampiran tabel tarif bea masuk (kode HS x tarif per tahun) langsung dari PDF naskah resmi.

Teks OCR lampiran semacam ini tidak bisa dibaca (kolom melebur), jadi terbitkan.py memotongnya dari teks pasal.
Skrip ini membaca PDF aslinya dengan posisi tiap kata (pdfplumber), lalu menulis data/tarif/<id>.json:

  {"id": 123, "peraturan": "PMK 83 Tahun 2026", "kolom": ["2026", ..., "2039 dst"],
   "baris": [{"hs": "0101.21.00", "u": "- - Bibit", "t": ["0", "0", ...], "h": 12}, {"g": "- Kuda :"} , ...],
   "gagal": [{"hs": "...", "h": 40}], "halaman": [5, 220], "pdf": "https://..."}

  u = uraian (bahasa Indonesia), t = tarif per kolom (persis seperti tertulis, tanpa "%"), h = halaman PDF,
  g = baris judul kelompok (tanpa tarif). Baris yang jumlah tarifnya tidak cocok dengan jumlah kolom masuk "gagal"
  dan tidak ditampilkan sebagai tabel (aplikasi menyebut halamannya supaya pengguna melihat naskah resmi).

Pemakaian (di GitHub Actions, lihat .github/workflows/tarif.yml):
  python scripts/tarif.py                 # semua peraturan yang lampiran tabelnya terpotong, belum diproses
  python scripts/tarif.py --id 123 456    # peraturan tertentu (diproses ulang)
  python scripts/tarif.py --pdf naskah.pdf --id 123   # dari berkas PDF lokal (uji)
"""
import argparse, json, os, re, sys, tempfile, traceback
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB = os.path.join(ROOT, 'data', 'db_dasar.json'); PASAL = os.path.join(ROOT, 'data', 'pasal'); KELUAR = os.path.join(ROOT, 'data', 'tarif')

HS = re.compile(r'^(\d{4}\.\d{2}(?:\.\d{2}){0,2}|\d{2}\.\d{2})$')       # 0101.21.00 / 0101.21 / 01.01
TAHUN = re.compile(r'^(19|20)\d{2}$')
ANGKA = re.compile(r'^(\d+(?:[.,]\d+)?)\s*%?$|^%$|^-$|^Bebas$|^Free$', re.I)


def baris_kata(words, tol=2.5):
    """Kelompokkan kata per baris berdasarkan posisi vertikal."""
    out = []
    for w in sorted(words, key=lambda w: (round(w['top']), w['x0'])):
        if out and abs(out[-1]['top'] - w['top']) <= tol:
            out[-1]['w'].append(w)
        else:
            out.append({'top': w['top'], 'w': [w]})
    for b in out: b['w'].sort(key=lambda w: w['x0'])
    return out


def kolom_tahun(words, batas_bawah):
    """Cari kolom tahun di kepala tabel (di atas baris data pertama): pusat x tiap kolom + labelnya."""
    cal = [w for w in words if w['bottom'] <= batas_bawah + 1 and (TAHUN.match(w['text']) or w['text'].lower().strip('.') == 'dst')]
    th = sorted([w for w in cal if TAHUN.match(w['text'])], key=lambda w: (w['x0'] + w['x1']) / 2)
    if len(th) < 3: return None
    kol = []
    for w in th:
        c = (w['x0'] + w['x1']) / 2
        if kol and abs(kol[-1]['x'] - c) < 4: continue           # tahun yang sama tertulis dua kali (kepala bertingkat)
        kol.append({'x': c, 'label': w['text']})
    if len(kol) < 3: return None
    jarak = sorted(kol[i + 1]['x'] - kol[i]['x'] for i in range(len(kol) - 1))[len(kol) // 2 - 1 if len(kol) > 2 else 0]
    for d in [w for w in cal if not TAHUN.match(w['text'])]:
        c = (d['x0'] + d['x1']) / 2
        if c > kol[-1]['x'] + .6 * jarak: kol.append({'x': c, 'label': 'dst'})
        elif abs(c - kol[-1]['x']) < .6 * jarak and 'dst' not in kol[-1]['label']: kol[-1]['label'] += ' dst'
    return {'kol': kol, 'jarak': jarak}


def batas_uraian(words, batas_bawah):
    """Batas kiri kolom uraian bahasa Inggris (kata "Description"/"Goods" di kepala tabel), bila ada."""
    for w in words:
        if w['bottom'] <= batas_bawah + 1 and re.match(r'^(Description|Deskripsi)', w['text'], re.I):
            return w['x0'] - 3
    return None


def celah_kolom(words, atas, x_hs, kiri_tarif):
    """Batas kolom uraian Indonesia | Inggris tanpa kepala tabel: celah vertikal terlebar (tidak dilewati kata mana pun)
    di antara kolom kode HS dan kolom tarif. Kata dalam satu sel tidak pernah menyeberangi garis kolom."""
    zona = [w for w in words if w['top'] >= atas - 3 and w['x0'] > x_hs + 30 and w['x1'] < kiri_tarif - 2 and not HS.match(w['text'])]
    if len(zona) < 20: return None
    lo, hi = int(min(w['x0'] for w in zona)), int(max(w['x1'] for w in zona)) + 1
    isi = [0] * (hi - lo + 1)
    for w in zona:
        for x in range(int(w['x0']) - lo, int(w['x1']) - lo + 1): isi[x] += 1
    best = (0, None); i = 0
    while i < len(isi):
        if isi[i] == 0:
            j = i
            while j < len(isi) and isi[j] == 0: j += 1
            if j - i > best[0] and i > 15 and j < len(isi) - 15: best = (j - i, lo + (i + j) / 2)
            i = j
        else: i += 1
    return best[1] if best[0] >= 3 else None


def baca_halaman(pg, nomor, keadaan):
    words = pg.extract_words(x_tolerance=1.5, y_tolerance=2, keep_blank_chars=False, use_text_flow=False)
    if not words: return []
    hs_kata = [w for w in words if HS.match(w['text'])]
    if len(hs_kata) < 2: return []
    atas = min(w['top'] for w in hs_kata)
    k = kolom_tahun(words, atas)
    baku = keadaan.get('baku')
    # kepala tabel halaman ini tidak lengkap (mis. halaman pertama, kepala bertingkat): pakai kepala yang paling umum
    if baku and (not k or len(k['kol']) != len(baku['kol'])): k = baku
    if k: keadaan['kolom'] = k; keadaan['batas_en'] = batas_uraian(words, atas) or keadaan.get('batas_en')
    k = keadaan.get('kolom')
    if not k: return []
    kol, jarak = k['kol'], k['jarak']
    kiri_tarif = kol[0]['x'] - .55 * jarak
    # kolom HS: posisi x kode HS yang paling sering
    xs = sorted(w['x0'] for w in hs_kata if w['x1'] < kiri_tarif)
    if not xs: return []
    x_hs = xs[len(xs) // 2]
    batas_en = keadaan.get('batas_en') or celah_kolom(words, atas, x_hs, kiri_tarif)
    hasil = []; cur = None
    for b in baris_kata([w for w in words if w['top'] >= atas - 3]):
        hs = next((w for w in b['w'] if HS.match(w['text']) and abs(w['x0'] - x_hs) < 25), None)
        tarif = [w for w in b['w'] if (w['x0'] + w['x1']) / 2 >= kiri_tarif and w is not hs]
        teks = [w for w in b['w'] if w is not hs and (w['x0'] + w['x1']) / 2 < kiri_tarif
                and (hs is None or w['x0'] > hs['x0']) and w['x0'] > x_hs - 2 + (0 if hs else 0)
                and (batas_en is None or w['x0'] < batas_en)]
        teks = [w for w in teks if not (re.match(r'^\d{1,4}$', w['text']) and w['x1'] < x_hs + 2)]   # kolom nomor urut
        sel = [[] for _ in kol]
        for w in tarif:
            c = (w['x0'] + w['x1']) / 2
            i = min(range(len(kol)), key=lambda j: abs(kol[j]['x'] - c))
            if abs(kol[i]['x'] - c) <= .6 * jarak: sel[i].append(w['text'])
        isi_tarif = [' '.join(s).replace('%', '').strip() for s in sel]
        ada_tarif = any(isi_tarif)
        kalimat = ' '.join(w['text'] for w in teks).strip()
        if hs:
            cur = {'hs': hs['text'], 'u': kalimat, 't': isi_tarif if ada_tarif else None, 'h': nomor}
            hasil.append(cur)
        elif ada_tarif and cur is not None and cur.get('t') is None:
            cur['t'] = isi_tarif                                   # tarif tercetak di baris kedua sel
            if kalimat: cur['u'] = (cur['u'] + ' ' + kalimat).strip()
        elif kalimat:
            if cur is not None and cur.get('hs') and (cur.get('t') is None or b['top'] - cur.get('_y', b['top']) < 14) and not re.match(r'^-', kalimat):
                cur['u'] = (cur['u'] + ' ' + kalimat).strip()      # uraian yang terlipat ke baris berikutnya
            else:
                cur = {'g': kalimat, 'h': nomor}; hasil.append(cur)
        if cur is not None: cur['_y'] = b['top']
    return hasil


def kepala_baku(d, mulai=1):
    """Lintasan pertama: kepala tabel (kolom tahun) yang paling sering muncul di seluruh halaman."""
    from collections import Counter
    hit = Counter(); contoh = {}
    for n, pg in enumerate(d.pages, 1):
        if n < mulai: continue
        try:
            words = pg.extract_words(x_tolerance=1.5, y_tolerance=2, keep_blank_chars=False, use_text_flow=False)
            hs = [w for w in words if HS.match(w['text'])]
            if len(hs) < 2: continue
            k = kolom_tahun(words, min(w['top'] for w in hs))
        except Exception: continue
        if k:
            kunci = tuple(c['label'] for c in k['kol']); hit[kunci] += 1; contoh.setdefault(kunci, k)
        pg.flush_cache() if hasattr(pg, 'flush_cache') else None
    return contoh[hit.most_common(1)[0][0]] if hit else None


def susun(pdf, mulai=1):
    import pdfplumber
    keadaan = {}; semua = []; hal = []
    with pdfplumber.open(pdf) as d:
        keadaan['baku'] = kepala_baku(d, mulai)
        for n, pg in enumerate(d.pages, 1):
            if n < mulai: continue
            try: r = baca_halaman(pg, n, keadaan)
            except Exception: traceback.print_exc(); r = []
            if r: semua += r; hal.append(n)
    if not keadaan.get('kolom') or not semua: return None
    labels = [k['label'] for k in keadaan['kolom']['kol']]
    baris, gagal = [], []
    for x in semua:
        x.pop('_y', None)
        if 'g' in x:
            if len(x['g']) <= 200: baris.append(x)
            continue
        t = x.get('t')
        if t and all(v for v in t) and len(t) == len(labels): baris.append(x)
        elif t is None and HS.match(x['hs']) and len(x['hs']) <= 7: baris.append({'g': (x['hs'] + ' ' + x['u']).strip(), 'h': x['h']})   # pos 4 digit tanpa tarif
        else: gagal.append({'hs': x['hs'], 'h': x['h']})
    return {'kolom': labels, 'baris': baris, 'gagal': gagal, 'halaman': [hal[0], hal[-1]] if hal else None}


def kandidat(db):
    """Peraturan yang teks pasalnya berakhir dengan catatan lampiran tabel terpotong."""
    out = []
    for p in db['peraturan']:
        f = os.path.join(PASAL, f"{p['id']}.json")
        if not os.path.exists(f): continue
        try: ps = json.load(open(f, encoding='utf8'))
        except Exception: continue
        if any('berupa tabel panjang' in (x.get('isi') or '')[-200:] or len(re.findall(r'\b\d{4}\.\d{2}\.\d{2}\b', x.get('isi') or '')) >= 12 for x in ps):
            out.append(p)
    return out


def awal_lampiran(pdf, cadangan=None):
    """Halaman pertama lampiran: halaman yang diawali kata LAMPIRAN (dicari di 40 halaman pertama)."""
    from pypdf import PdfReader
    rd = PdfReader(pdf)
    for i, pg in enumerate(rd.pages[:40], 1):
        try: t = (pg.extract_text() or '')[:400]
        except Exception: t = ''
        if re.search(r'^\s*LAMPIRAN\b', t, re.M) and i > 1: return i, len(rd.pages)
    return (cadangan or 1), len(rd.pages)


def gambar_lampiran(pdf, pid, mulai, akhir):
    """Halaman lampiran naskah asli dijadikan berkas lampiran aplikasi (PDF + gambar per halaman), sama seperti
    pratinjau formulir: lampiran/tarif-<id>/01.pdf dan 01-p1.png, 01-p2.png, ..."""
    from pypdf import PdfReader, PdfWriter
    import pecah_lampiran as PL
    keluar = os.path.join(ROOT, 'lampiran', f'tarif-{pid}')
    if os.path.isdir(keluar):
        for fn in os.listdir(keluar): os.remove(os.path.join(keluar, fn))
    os.makedirs(keluar, exist_ok=True)
    rd = PdfReader(pdf); w = PdfWriter()
    for h in range(mulai, akhir + 1): w.add_page(rd.pages[h - 1])
    w.compress_identical_objects(remove_duplicates=True, remove_unreferenced=True)
    p = os.path.join(keluar, '01.pdf')
    with open(p, 'wb') as fh: w.write(fh)
    n = PL.gambar(p, os.path.join(keluar, '01'))
    return {'peraturan_id': pid, 'gambar': n, 'kelompok': '', 'nomor_form': None, 'judul': 'Lampiran naskah asli (tabel tarif)',
            'halaman': f'hlm. {mulai}–{akhir}', 'file': f'lampiran/tarif-{pid}/01.pdf', 'ukuran': os.path.getsize(p), 'url': None, 'jenis': 'naskah'}


def unduh(url, ke):
    import jdih
    r = jdih.ambil(url); r.raise_for_status()
    if not r.content.startswith(b'%PDF'): raise ValueError('bukan PDF')
    open(ke, 'wb').write(r.content)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--id', nargs='*', type=int)
    ap.add_argument('--pdf')
    ap.add_argument('--maks', type=int, default=25)
    a = ap.parse_args()
    db = json.load(open(DB, encoding='utf8'))
    os.makedirs(KELUAR, exist_ok=True)
    by = {p['id']: p for p in db['peraturan']}
    jk = {j['id']: j['kode'] for j in db['jenis_peraturan']}
    if a.id: daftar = [by[i] for i in a.id if i in by]
    else: daftar = [p for p in kandidat(db) if not os.path.exists(os.path.join(KELUAR, f"{p['id']}.json"))][:a.maks]
    lap = []
    for p in daftar:
        info = {'id': p['id'], 'peraturan': p.get('nomor_lengkap')}
        print('•', p['id'], p.get('nomor_lengkap'))
        try:
            with tempfile.TemporaryDirectory() as td:
                pdf = a.pdf
                if not pdf:
                    import lengkapi
                    p['_kode'] = jk.get(p['jenis_id'])
                    url = lengkapi.url_pdf(p)
                    info['pdf'] = url
                    if not url: raise ValueError('URL PDF tidak ditemukan')
                    pdf = os.path.join(td, 'n.pdf'); unduh(url, pdf)
                r = susun(pdf)
                # halaman asli lampiran untuk penampil di aplikasi (juga bila tabelnya tidak bisa disusun)
                try:
                    m, n = awal_lampiran(pdf, (r or {}).get('halaman', [None])[0] if r and r.get('halaman') else None)
                    lamp = gambar_lampiran(pdf, p['id'], m, n); info['lampiran'] = lamp['halaman'] + f", {lamp['gambar']} gambar"
                except Exception as e:
                    lamp = None; print('  ! gambar lampiran gagal:', e)
            if not r:
                if lamp:
                    json.dump({'id': p['id'], 'peraturan': p.get('nomor_lengkap'), 'pdf': info.get('pdf'), 'kolom': [], 'baris': [], 'gagal': [], 'halaman': None, 'lampiran': lamp},
                              open(os.path.join(KELUAR, f"{p['id']}.json"), 'w', encoding='utf8'), ensure_ascii=False, separators=(',', ':'))
                raise ValueError('tabel tarif tidak dikenali (PDF hasil pindaian tanpa lapisan teks?)' + (' — halaman asli lampiran tetap disimpan' if lamp else ''))
            r = dict({'id': p['id'], 'peraturan': p.get('nomor_lengkap'), 'pdf': info.get('pdf'), 'lampiran': lamp}, **r)
            json.dump(r, open(os.path.join(KELUAR, f"{p['id']}.json"), 'w', encoding='utf8'), ensure_ascii=False, separators=(',', ':'))
            nb = sum(1 for x in r['baris'] if 'hs' in x)
            info.update(ok=True, kolom=r['kolom'], baris=nb, judul_kelompok=len(r['baris']) - nb, gagal=len(r['gagal']),
                        halaman=r['halaman'], contoh=r['baris'][:25], contoh_gagal=r['gagal'][:15])
            print(f"  ✓ {nb} baris tarif, {len(r['gagal'])} gagal, kolom {r['kolom']}")
        except Exception as e:
            info.update(ok=False, galat=str(e)); print('  !', e)
        lap.append(info)
    if lap:
        json.dump(lap, open(os.path.join(KELUAR, '_laporan.json'), 'w', encoding='utf8'), ensure_ascii=False, indent=1)


if __name__ == '__main__':
    main()
