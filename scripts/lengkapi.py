"""Melengkapi teks pasal peraturan yang sudah ada di database tetapi belum punya teks.

Urutan sumber per peraturan:
  1. halaman pajak.go.id (naskah HTML rapi) -- juga untuk peraturan yang ditinjau manual tapi belum bertekst;
  2. PDF naskah resmi (pajak.go.id / JDIH Kemenkeu) yang punya lapisan teks (pdftotext);
  3. PDF hasil pindaian: OCR Tesseract bahasa Indonesia, lalu dibersihkan dari salah baca yang umum.
Teks hasil OCR ditandai (teks_ocr) supaya aplikasi menampilkan catatan "cocokkan dengan naskah resmi".

Hasil ditulis langsung ke data/pasal/<id>.json, keterangannya ke data/teks_tambahan.json
(dibaca terbitkan.py). Peraturan yang gagal dicatat beserta jumlah percobaannya agar tidak diulang terus.
"""
import json, os, re, shutil, subprocess, tempfile, time
from concurrent.futures import ThreadPoolExecutor
import djp, jdih, teks, bpk

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PASAL = os.path.join(ROOT, 'data', 'pasal')
TAMBAHAN = os.path.join(ROOT, 'data', 'teks_tambahan.json')
LAPORAN = os.path.join(ROOT, 'data', 'laporan_lengkapi.json')
ALAMAT = json.load(open(os.path.join(ROOT, 'data', 'alamat_djp.json'), encoding='utf8')) if os.path.exists(os.path.join(ROOT, 'data', 'alamat_djp.json')) else {}
MAKS_HAL = 80          # halaman OCR per naskah (lampiran tabel panjang tidak perlu)
MAKS_COBA = 2          # percobaan per peraturan sebelum dilewati
VERSI = 5              # naikkan bila cara melengkapi berubah: hitungan percobaan lama diulang dari nol
URUT_JENIS = {'UU': 0, 'PERPPU': 0, 'PP': 1, 'PERPRES': 2, 'KEPPRES': 2, 'PMK': 3, 'PER': 4, 'KMK': 5, 'KEP': 6, 'SE': 7}

def muat(f, d):
    try: return json.load(open(f, encoding='utf8'))
    except Exception: return d

def simpan(f, d):
    json.dump(d, open(f, 'w', encoding='utf8'), ensure_ascii=False, separators=(',', ':'))

def unduh(url):
    r = (djp.ambil(url) if 'pajak.go.id' in url else jdih.ambil(url))
    r.raise_for_status()
    return r.content if r.content[:5] == b'%PDF-' else None

def ocr_halaman(png):
    r = subprocess.run(['tesseract', png, '-', '-l', 'ind', '--psm', '4', '-c', 'preserve_interword_spaces=1'],
                       capture_output=True, text=True, timeout=180)
    return r.stdout

def teks_pdf(isi):
    """(teks, pakai_ocr). Lapisan teks PDF dipakai bila ada; bila tidak, OCR per halaman (2 sekaligus)."""
    with tempfile.TemporaryDirectory() as td:
        pdf = os.path.join(td, 'n.pdf'); open(pdf, 'wb').write(isi)
        txt = subprocess.run(['pdftotext', '-layout', pdf, '-'], capture_output=True, text=True).stdout
        if len(re.sub(r'\s', '', txt)) > 400 * max(1, txt.count('\f') // 4): return txt, False
        if not shutil.which('tesseract'): return '', False
        subprocess.run(['pdftoppm', '-r', '200', '-gray', '-png', '-l', str(MAKS_HAL), pdf, os.path.join(td, 'h')],
                       capture_output=True, timeout=600)
        hal = sorted(f for f in os.listdir(td) if f.startswith('h') and f.endswith('.png'))
        with ThreadPoolExecutor(2) as ex:
            bag = list(ex.map(ocr_halaman, [os.path.join(td, f) for f in hal]))
        return '\n\f'.join(bag), True

def pecah_teks(txt):
    from pecah_pasal import pecah
    txt = teks.bersih_ocr(txt)
    try:
        ps = pecah(txt)
        ps = [{'bab': x.get('bab'), 'nomor_pasal': x['nomor_pasal'], 'urutan': x['urutan'], 'isi': x['isi']} for x in ps]
    except SystemExit:
        ps = []
    if len(ps) < 1:
        ps = teks.pecah_diktum(txt)
    if len(ps) < 1:
        ps = teks.naskah_utuh(txt)   # SE / naskah tanpa pasal & diktum: tampil utuh
    return ps

def slug_calon(p):
    """Alamat /dok/<slug> JDIH yang mungkin untuk peraturan ini, apa pun alamat yang tersimpan di url_sumber.
    Dulu JDIH hanya dicoba bila url_sumber sudah alamat JDIH, sehingga mis. UU 1/2022 (tersimpan beralamat BPK) tak pernah dicari."""
    import cek_status as CS
    s = []
    u = p.get('url_sumber') or ''
    if 'jdih.kemenkeu.go.id/dok/' in u:
        s.append(u.rstrip('/').split('/dok/')[-1].split('?')[0].replace('/summary', ''))
    if p.get('_kode') in ('PER', 'KEP', 'SE'):
        sl, kt = CS.slug_dirjen(p)
        if kt:
            try: s += CS.cari_dirjen(p, kt)
            except Exception: pass
        s += sl
    else:
        s += CS.slug_jdih(p)
    return list(dict.fromkeys(x for x in s if x))[:6]

def url_pdf(p):
    if p.get('file_pdf'): return p['file_pdf']
    import cek_status as CS
    kt = CS.kunci(p.get('nomor_lengkap'))
    for sl in slug_calon(p):
        try: m = jdih.baca_slug(sl)
        except Exception as e:
            print('  ! JDIH gagal', sl, e); continue
        # JDIH membalas 200 untuk alamat apa pun: nomor di halaman harus sama dengan peraturan yang dicari
        if not m or not m.get('Kode') or not m.get('pdf'): continue
        if kt and CS.kunci(m.get('Kode')) not in (kt, None) and CS.kunci(m.get('nomor_lengkap')) != kt: continue
        return m['pdf']
    return None

_DJP = [None]
def djp_hidup():
    """pajak.go.id kadang menolak koneksi dari server luar negeri (mis. GitHub Actions): dicek sekali per jalan,
    supaya tiap peraturan tidak menunggu batas waktu sambungan."""
    if _DJP[0] is None:
        try: _DJP[0] = djp.SES.get(djp.BASE + '/robots.txt', timeout=20).status_code < 500
        except Exception: _DJP[0] = False
        print('pajak.go.id', 'dapat dijangkau' if _DJP[0] else 'tidak dapat dijangkau: dilewati pada jalan ini', flush=True)
    return _DJP[0]

def satu(p):
    """(pasal, info) untuk satu peraturan; pasal kosong bila tidak berhasil."""
    u = p.get('url_sumber') or ''
    if not ('pajak.go.id' in u and '/peraturan/' in u) and ALAMAT.get(p.get('nomor_lengkap')):
        u = ALAMAT[p['nomor_lengkap']]   # alamat hasil scripts/cari_alamat.py
        if not u.startswith('http'): u = djp.BASE + u
    if 'pajak.go.id' in u and ('/peraturan/' in u or '/node/' in u) and djp_hidup():
        try:
            m = djp.baca(u)
            if m and not m.get('gagal'):
                ps = m.get('_pasal') or []
                if not ps and m.get('_teks'):
                    ps = teks.pecah_diktum(m['_teks']) or teks.naskah_utuh(m['_teks'])
                if not ps and m.get('pdf'): p['file_pdf'] = m['pdf']
                if ps: return ps, {'sumber': 'html', 'berlaku_rinci': djp.berlaku_rinci(ps)}
        except Exception as e:
            print('  ! pajak.go.id gagal', p.get('nomor_lengkap'), e)
    pdf = url_pdf(p)
    isi = None
    if pdf and re.search(r'\.html?$', pdf, re.I):
        # naskah lama di JDIH berupa HTM: teksnya langsung dipakai, tanpa OCR
        try:
            from bs4 import BeautifulSoup
            r = jdih.ambil(pdf); r.raise_for_status()
            txt = BeautifulSoup(r.content, 'html.parser').get_text('\n')
            if len(txt.strip()) >= 200:
                ps = pecah_teks(txt)
                if ps: return ps, {'sumber': 'htm', 'berlaku_rinci': teks.berlaku_rinci(ps), 'pdf': pdf}
        except Exception as e: print('  ! HTM gagal', pdf, e)
        pdf = None
    if pdf:
        try: isi = unduh(pdf)
        except Exception as e: print('  ! unduh gagal', pdf, e)
    if not isi:
        # cadangan resmi: JDIH BPK (UU, Perppu, PP, Perpres, Keppres, PMK, KMK)
        try:
            pdf = bpk.cari_pdf(p.get('_kode'), p.get('nomor'), p.get('tahun'))
            isi = bpk.ambil(pdf).content if pdf else None
            if isi and isi[:5] != b'%PDF-': isi = None
        except Exception as e:
            print('  ! JDIH BPK gagal', p.get('nomor_lengkap'), e); isi = None
    if not isi: return [], {'alasan': 'PDF tidak tersedia di pajak.go.id, JDIH Kemenkeu, maupun JDIH BPK'}
    txt, ocr = teks_pdf(isi)
    if len(txt.strip()) < 200: return [], {'alasan': 'PDF tanpa teks (OCR juga gagal)'}
    ps = pecah_teks(txt)
    if not ps: return [], {'alasan': 'teks ada tetapi tidak bisa dipecah', 'pdf': pdf}
    return ps, {'sumber': 'ocr' if ocr else 'pdf', 'ocr': ocr, 'berlaku_rinci': teks.berlaku_rinci(ps) if ps else [], 'pdf': pdf}

def lengkapi(db, st, habis):
    """Dipanggil tarik_massal.py pada mode pantau, memakai sisa waktu jalan."""
    jk = {j['id']: j['kode'] for j in db['jenis_peraturan']}
    if st.get('lengkapi_versi') != VERSI:
        st['lengkapi'] = {}; st['lengkapi_versi'] = VERSI   # cara baru: semua yang gagal dicoba lagi
    coba = st.setdefault('lengkapi', {})
    tamb = muat(TAMBAHAN, {})
    lap = muat(LAPORAN, {})   # alasan gagal per peraturan, untuk ditinjau
    calon = [p for p in db['peraturan'] if not os.path.exists(os.path.join(PASAL, f"{p['id']}.json"))
             and coba.get(str(p['id']), 0) < MAKS_COBA and p.get('judul')]
    # yang penting dulu: berlaku > diubah > dicabut, lalu hierarki, lalu terbaru
    calon.sort(key=lambda p: ({'Berlaku': 0, 'Berlaku (diubah)': 1}.get(p.get('status'), 2), URUT_JENIS.get(jk.get(p['jenis_id']), 9), -(p.get('tahun') or 0)))
    print(f'Melengkapi teks pasal: {len(calon)} peraturan belum bertekst', flush=True)
    n = 0
    for p in calon:
        if habis(): break
        p['_kode'] = jk.get(p['jenis_id'])
        t0 = time.time()
        try: ps, info = satu(p)
        except Exception as e: ps, info = [], {'alasan': str(e)[:120]}
        p.pop('_kode', None)
        coba[str(p['id'])] = coba.get(str(p['id']), 0) + 1
        if ps:
            os.makedirs(PASAL, exist_ok=True)
            simpan(os.path.join(PASAL, f"{p['id']}.json"), [dict(x, peraturan_id=p['id']) for x in ps])
            tamb[str(p['id'])] = {k: v for k, v in info.items() if v not in (None, [], '')}
            simpan(TAMBAHAN, tamb); n += 1
            if lap.pop(str(p['id']), None) is not None: simpan(LAPORAN, lap)
            print(f"  + {p['nomor_lengkap']}: {len(ps)} pasal ({info.get('sumber')}, {time.time() - t0:.0f} dtk)", flush=True)
        else:
            print(f"  - {p['nomor_lengkap']}: {info.get('alasan')}", flush=True)
            lap[str(p['id'])] = {'kode': p['nomor_lengkap'], 'alasan': info.get('alasan'), 'coba': coba[str(p['id'])]}
            simpan(LAPORAN, lap)
    print(f'Teks pasal dilengkapi: {n} peraturan', flush=True)
    return n
