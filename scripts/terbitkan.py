"""Gabungkan peraturan di inbox yang berstatus "setuju" ke data/db_dasar.json,
lalu buat paket untuk aplikasi: dist/db.json (format impor aplikasi) dan dist/versi.json."""
import collections, datetime as dt, hashlib, json, os, re, shutil, sys, unicodedata
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kode as KODE
import teks as TEKS

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB = os.path.join(ROOT, 'data', 'db_dasar.json'); INBOX = os.path.join(ROOT, 'inbox'); ARSIP = os.path.join(ROOT, 'arsip'); DIST = os.path.join(ROOT, 'dist'); PASAL = os.path.join(ROOT, 'data', 'pasal')
INSTANSI = {'UU': 1, 'PERPPU': 2, 'PP': 2, 'PERPRES': 2, 'PMK': 3, 'KMK': 3}

def kode_ke_kunci(k):
    r = KODE.normalisasi(k)
    if not r: return None
    j, no, th, lengkap = r
    return j, no, th, lengkap

NAMA_JENIS = {'KEPPRES': ('Keputusan Presiden', 4)}
def tambah_jenis(db, jenis, jkode, kd):
    if kd in jenis: return
    nid = max(j['id'] for j in db['jenis_peraturan']) + 1
    nama, tingkat = NAMA_JENIS.get(kd, (kd, 99))
    db['jenis_peraturan'].append({'id': nid, 'kode': kd, 'nama': nama, 'tingkat_hierarki': tingkat})
    jenis[kd] = nid; jkode[nid] = kd

def kata(teks):
    """Sama dengan norm() di aplikasi: huruf kecil, aksen dibuang, selain huruf/angka jadi spasi."""
    t = unicodedata.normalize('NFD', (teks or '').lower())
    t = ''.join(c for c in t if not unicodedata.combining(c))
    return set(w for w in re.sub(r'[^a-z0-9]+', ' ', t).split() if len(w) >= 2 or w.isdigit())

JUDUL_RE = re.compile(r'^(BAB\s+[IVXLC]+[A-Z]?|Bagian\s+(Ke\w+|Pertama|Umum)|Paragraf\s+\d+[A-Z]?)\b')
def _kapital(s):
    return not re.search(r'[a-z]', s) and re.search(r'[A-Z]{3,}', s) and not re.match(r'^[#@(]|^\d+\.', s)
def bersih_judul(ps):
    """Judul BAB/Bagian/Paragraf (dan nama penanda tangan) yang terbawa ke akhir pasal sebelumnya dibuang;
    judul BAB dipindah ke kolom bab pasal berikutnya. Aturan sama dengan buangJudul() di aplikasi."""
    for i, x in enumerate(ps):
        L = (x.get('isi') or '').rstrip().split('\n'); buang = []
        while len(L) >= 2:
            z, y = L[-1].strip(), L[-2].strip()
            if (len(z) > 130 and not (_kapital(z) and len(z) < 300)) or re.search(r'\bPasal \d+[A-Z]? [A-Z]', z): break
            if JUDUL_RE.match(y) and len(y) < 40 and not re.search(r'[.;:,]$', z): buang = [y, z] + buang; del L[-2:]; continue
            if JUDUL_RE.match(z) or _kapital(z): buang = [z] + buang; L.pop(); continue
            break
        if not buang: continue
        x['isi'] = '\n'.join(L)
        judul = ' '.join(b for b in buang if _kapital(b))
        if judul and i + 1 < len(ps):
            nb = ps[i + 1].get('bab') or ''
            if nb.startswith('BAB') and '·' not in nb: ps[i + 1]['bab'] = nb + ' · ' + judul
    return ps

def rapikan_semua_pasal(db=None):
    """Sekali jalan atas semua data/pasal/*.json; hanya berkas yang berubah ditulis ulang."""
    if not os.path.isdir(PASAL): return 0
    jk = {j['id']: j['kode'] for j in (db or {}).get('jenis_peraturan', [])}
    jenis = {f"{p['id']}.json": jk.get(p.get('jenis_id')) for p in (db or {}).get('peraturan', [])}
    n = 0
    for fn in os.listdir(PASAL):
        fp = os.path.join(PASAL, fn); a = json.load(open(fp, encoding='utf8'))
        lama = json.dumps(a, ensure_ascii=False); bersih_judul(a)
        for x in a: x['isi'] = TEKS.potong_lampiran(TEKS.hapus_tte(TEKS.bersih_ocr(x.get('isi') or '')))
        if jenis.get(fn): a = TEKS.potong_penutup(a, jenis[fn])
        if json.dumps(a, ensure_ascii=False) != lama:
            json.dump(a, open(fp, 'w', encoding='utf8'), ensure_ascii=False, separators=(',', ':')); n += 1
    return n

def buat_indeks(db):
    """Indeks isi pasal untuk pencarian di aplikasi tanpa mengunduh seluruh teks:
    {"v": versi, "p": {kata: id peraturan bertambah, ditulis selisih heksadesimal dipisah koma}}."""
    dok = {}
    for x in db['pasal']:
        dok.setdefault(x['peraturan_id'], set()).update(kata(x.get('isi')))
    if os.path.isdir(PASAL):
        for f in os.listdir(PASAL):
            if not f.endswith('.json'): continue
            try: ps = json.load(open(os.path.join(PASAL, f), encoding='utf8'))
            except Exception: continue
            s = dok.setdefault(int(f[:-5]), set())
            for x in ps: s.update(kata(x.get('isi')))
    post = {}
    for pid in sorted(dok):
        for w in dok[pid]: post.setdefault(w, []).append(pid)
    def enc(ids):
        out, prev = [], 0
        for i in ids: out.append(format(i - prev, 'x')); prev = i
        return ','.join(out)
    p = {w: enc(v) for w, v in sorted(post.items())}
    raw = json.dumps(p, separators=(',', ':')).encode('utf8')
    v = hashlib.sha256(raw).hexdigest()[:12]
    open(os.path.join(DIST, 'indeks.json'), 'wb').write(json.dumps({'v': v, 'p': p}, separators=(',', ':')).encode('utf8'))
    print(f'Indeks pencarian: {len(dok)} peraturan, {len(p)} kata, {len(raw) // 1024} KB')
    return v, len(raw)

# relasi yang pasti (sumber resmi) tetapi tidak terbaca dari situs: (dari, ke, jenis) dengan nomor_lengkap
RELASI_TAMBAHAN = [
    ('PMK 172 Tahun 2023', 'PMK 213 Tahun 2016', 'MENCABUT'),   # transfer pricing: dokumentasi TP
    ('PMK 172 Tahun 2023', 'PMK 22 Tahun 2020', 'MENCABUT'),    # APA
    ('PMK 172 Tahun 2023', 'PMK 49 Tahun 2019', 'MENCABUT'),    # MAP
    ('45/PMK.010/2022', '24/PMK.010/2017', 'MENCABUT'),   # tinjauan status 23-12-2026: kalimat pencabutan di pasal penutup
    ('70/PMK.04/2021', '124/PMK.04/2019', 'MENCABUT'),   # tinjauan status 23-12-2026: kalimat pencabutan di pasal penutup
    ('48/PMK.010/2022', '18/PMK.010/2018', 'MENCABUT'),   # tinjauan status 23-12-2026: kalimat pencabutan di pasal penutup
    ('PP 10 Tahun 2023', 'PP 64 Tahun 2013', 'MENCABUT'),   # tinjauan status 23-12-2026: kalimat pencabutan di pasal penutup
    ('KEP-8/PJ/2023', '30/PJ/2009', 'MENCABUT'),   # tinjauan status 23-12-2026: kalimat pencabutan di pasal penutup
    ('PER-2/PJ/2015', '34/PJ/2008', 'MENCABUT'),   # tinjauan status 23-12-2026: kalimat pencabutan di pasal penutup
    ('PER-32/PJ/2016', '4/PJ/2008', 'MENCABUT'),   # tinjauan status 23-12-2026: kalimat pencabutan di pasal penutup
    ('PER-20/PJ/2013', '44/PJ/2008', 'MENCABUT'),   # tinjauan status 23-12-2026: kalimat pencabutan di pasal penutup
    ('PER-49/PJ/2010', '48/PJ/2008', 'MENCABUT'),   # tinjauan status 23-12-2026: kalimat pencabutan di pasal penutup
    ('PER-32/PJ/2016', '5/PJ/2008', 'MENCABUT'),   # tinjauan status 23-12-2026: kalimat pencabutan di pasal penutup
    ('PER-64/PJ/2010', '50/PJ/2008', 'MENCABUT'),   # tinjauan status 23-12-2026: kalimat pencabutan di pasal penutup
]

def koreksi_relasi(db, jkode):
    """1) Tambahkan RELASI_TAMBAHAN bila kedua peraturan ada.
    2) "MENCABUT" yang ternyata hanya mencabut sebagian pasal/lampiran (mis. "Pasal 95 sampai dengan Pasal 112 PER-11/PJ/2025
       ... dicabut") diubah menjadi MENCABUT_SEBAGIAN, dengan membaca kalimat pencabutan di pasal peraturan pencabut.
    Mengembalikan id peraturan yang statusnya perlu dihitung ulang."""
    norm = lambda x: re.sub(r'[^a-z0-9]', '', str(x).lower())
    by = {}
    for p in db['peraturan']: by.setdefault(norm(p.get('nomor_lengkap')), []).append(p)   # entri bernomor sama beda tanda baca (140/KMK/03/2009) ikut kena
    ulang = set(); nid = max([r['id'] for r in db['relasi_peraturan']] + [0]) + 1
    tamb = list(RELASI_TAMBAHAN)
    f = os.path.join(ROOT, 'data', 'relasi_tambahan.json')   # pencabutan yang terbaca dari pasal penutup peraturan pencabut (dengan kutipan bukti)
    if os.path.exists(f):
        tamb += [(r['dari'], r['ke'], r.get('jenis', 'MENCABUT')) for r in json.load(open(f, encoding='utf8'))]
    for a, b, j in tamb:
      for pa in by.get(norm(a), []):
        for pb in by.get(norm(b), []):
          if pa['id'] == pb['id']: continue
          db['relasi_peraturan'] = [r for r in db['relasi_peraturan'] if not (r['dari_id'] == pa['id'] and r['ke_id'] == pb['id'])]
          db['relasi_peraturan'].append({'id': nid, 'dari_id': pa['id'], 'ke_id': pb['id'], 'jenis_relasi': j, 'pasal_terkait': None, 'catatan': None}); nid += 1
          ulang.add(pb['id'])
    kunci = {}
    for p in db['peraturan']:
        kunci[(jkode.get(p['jenis_id']), str(p.get('nomor')), p.get('tahun'))] = p['id']
    manual = set()
    for a, b, _ in tamb:
        for pa in by.get(norm(a), []):
            for pb in by.get(norm(b), []): manual.add((pa['id'], pb['id']))
    cache = {}
    def dicabut(pid):
        """{id peraturan yang dicabut: sebagian?} dari kalimat pencabutan di naskah pid (lihat kode.dicabut_dari_kalimat).
        Satu kalimat pencabutan utuh sudah cukup untuk MENCABUT."""
        if pid not in cache:
            try: t = ' '.join((x.get('isi') or '') for x in json.load(open(os.path.join(PASAL, f'{pid}.json'), encoding='utf8')))
            except Exception: t = ''
            hasil = {}
            for kal in KODE.kalimat_cabut(t):
                for kd, sebagian in KODE.dicabut_dari_kalimat(kal):
                    q = kunci.get((kd[0], str(kd[1]), kd[2]))
                    if q: hasil[q] = hasil.get(q, True) and sebagian
            cache[pid] = hasil
        return cache[pid]
    # Nilai ulang MENCABUT dan MENCABUT_SEBAGIAN dari kalimat pencabutan di peraturan pencabut. Hanya diubah bila
    # kalimatnya ditemukan; tanpa bukti, atau bila relasinya ditetapkan manual (relasi_tambahan.json), dibiarkan.
    for r in db['relasi_peraturan']:
        if r['jenis_relasi'] not in ('MENCABUT', 'MENCABUT_SEBAGIAN') or (r['dari_id'], r['ke_id']) in manual: continue
        h = dicabut(r['dari_id'])
        if r['ke_id'] not in h: continue
        j = 'MENCABUT_SEBAGIAN' if h[r['ke_id']] else 'MENCABUT'
        if j != r['jenis_relasi']:
            r['jenis_relasi'] = j; ulang.add(r['ke_id'])
    # Peraturan yang lebih rendah tidak dapat mencabut peraturan yang lebih tinggi (mis. "PER-16/PJ/2016 mencabut
    # PMK 101 Tahun 2016"): relasi semacam itu salah baca rujukan, jadi diturunkan menjadi MERUJUK.
    TINGKAT = {'UU': 1, 'PERPPU': 1, 'PP': 2, 'PERPRES': 2, 'KEPPRES': 2, 'PMK': 3, 'KMK': 3, 'PER': 4, 'KEP': 4, 'SE': 4}
    byid = {p['id']: p for p in db['peraturan']}
    for r in db['relasi_peraturan']:
        if r['jenis_relasi'] not in ('MENCABUT', 'MENCABUT_SEBAGIAN'): continue
        a, b = byid.get(r['dari_id']), byid.get(r['ke_id'])
        if a and b and TINGKAT.get(jkode.get(a['jenis_id']), 9) > TINGKAT.get(jkode.get(b['jenis_id']), 9):
            r['jenis_relasi'] = 'MERUJUK'; ulang.add(r['ke_id'])
    for p in db['peraturan']:
        if p['id'] in ulang: p['ditinjau'] = False; p['status'] = None
    return len(ulang)

STATUS_JDIH = os.path.join(ROOT, 'data', 'status_jdih.json')

def terapkan_status_jdih(db):
    """Status hasil pengecekan ke JDIH Kemenkeu (data/status_jdih.json, dari scripts/cek_status.py, disetujui pengguna):
    peraturan yang di JDIH tertulis dicabut ikut berstatus Dicabut, walau pencabutnya belum ada di database."""
    if not os.path.exists(STATUS_JDIH): return 0
    ss = {re.sub(r'[^a-z0-9]', '', x['nomor'].lower()): x for x in json.load(open(STATUS_JDIH, encoding='utf8'))}
    def kk(x):
        k = KODE.normalisasi(x or '')
        return (k[0], str(k[1]).split('/')[0].lower(), k[2]) if k else None
    nb = {}
    for q in db['peraturan']:
        nb[re.sub(r'[^a-z0-9]', '', (q.get('nomor_lengkap') or '').lower())] = q['id']
        if kk(q.get('nomor_lengkap')): nb.setdefault(kk(q.get('nomor_lengkap')), q['id'])
    n = 0
    for p in db['peraturan']:
        x = ss.get(re.sub(r'[^a-z0-9]', '', (p.get('nomor_lengkap') or '').lower()))
        if not x or x.get('status') != 'Dicabut': continue
        # naskah pencabut lebih kuat dari label JDIH: bila pencabut yang disebut JDIH ternyata hanya mencabut sebagian
        # (relasi MENCABUT_SEBAGIAN hasil baca kalimat pencabutan), status JDIH tidak dipakai
        pen = {nb.get(re.sub(r'[^a-z0-9]', '', k.lower())) or nb.get(kk(k)) for k in x.get('dicabut_oleh') or []} - {None}
        if pen and all(any(r['dari_id'] == q and r['ke_id'] == p['id'] and r['jenis_relasi'] == 'MENCABUT_SEBAGIAN'
                           for r in db['relasi_peraturan']) for q in pen):
            if p.get('status_jdih') == 'Dicabut':   # sisa terbitan sebelumnya
                p['status_jdih'] = None; p['ditinjau'] = False; p['status'] = None
            p.pop('dicabut_oleh_jdih', None); p.pop('rantai_jdih', None)
            continue
        if p.get('status') != 'Dicabut': n += 1
        p['status_jdih'] = 'Dicabut'; p['ditinjau'] = False; p['status'] = None
        p['dicabut_oleh_jdih'] = x.get('dicabut_oleh') or []
        p['rantai_jdih'] = x.get('rantai') or []
    return n

JUDUL_TAMBAHAN = os.path.join(ROOT, 'data', 'judul_tambahan.json')

def terapkan_judul_tambahan(db):
    """Judul untuk peraturan yang judulnya kosong (biasanya peraturan lama yang hanya dikenal dari naskah pencabutnya):
    data/judul_tambahan.json. Judul peraturan yang sudah punya naskah tidak ditimpa."""
    if not os.path.exists(JUDUL_TAMBAHAN): return 0
    jj = {re.sub(r'[^a-z0-9]', '', x['nomor'].lower()): x['judul'] for x in json.load(open(JUDUL_TAMBAHAN, encoding='utf8'))}
    n = 0
    for p in db['peraturan']:
        j = jj.get(re.sub(r'[^a-z0-9]', '', (p.get('nomor_lengkap') or '').lower()))
        if not j or p.get('judul') == j: continue
        # judul yang sudah ada hanya diganti bila peraturan belum punya naskah sendiri (judulnya pun dulu dari daftar ini)
        if (p.get('judul') or '').strip() and os.path.exists(os.path.join(PASAL, f"{p['id']}.json")): continue
        p['judul'] = j; n += 1
    return n

TIDAK_BERLAKU = os.path.join(ROOT, 'data', 'tidak_berlaku.json')

def terapkan_tidak_berlaku(db):
    """Peraturan yang tidak berlaku tanpa dicabut (einmalig, masa berlaku habis, dll.): data/tidak_berlaku.json."""
    if not os.path.exists(TIDAK_BERLAKU): return 0
    ss = {re.sub(r'[^a-z0-9]', '', x['nomor'].lower()): x for x in json.load(open(TIDAK_BERLAKU, encoding='utf8'))}
    n = 0
    for p in db['peraturan']:
        x = ss.get(re.sub(r'[^a-z0-9]', '', (p.get('nomor_lengkap') or '').lower()))
        if not x: continue
        if p.get('status') != 'Dicabut': n += 1
        p['status_jdih'] = 'Tidak berlaku'; p['ditinjau'] = False; p['status'] = None
        p['_tb'] = x
    return n

def tandai_sebab(db):
    """Sebab tidak berlaku untuk kartu peraturan. Status internal tetap 'Dicabut' (aplikasi lama), aplikasi menampilkannya
    sebagai 'Tidak berlaku'. Yang punya relasi MENCABUT: sebab diturunkan aplikasi dari relasi (Dicabut oleh ...)."""
    dicabut = {r['ke_id'] for r in db['relasi_peraturan'] if r['jenis_relasi'] == 'MENCABUT'}
    for p in db['peraturan']:
        tb = p.pop('_tb', None)
        p.pop('sebab_tb', None); p.pop('ket_tb', None)
        if p.get('status') != 'Dicabut' or p['id'] in dicabut: continue
        if tb:
            p['sebab_tb'], p['ket_tb'] = tb['sebab'], tb['ket']
        elif p.get('dicabut_oleh_jdih'):
            k = 'Dicabut oleh ' + ', '.join(p['dicabut_oleh_jdih']) + ' (menurut JDIH Kemenkeu)'
            if len(p.get('rantai_jdih') or []) > 1:
                k += '; pengaturan terbaru: ' + p['rantai_jdih'][-1] + ' (' + ' → '.join(p['rantai_jdih']) + ')'
            p['sebab_tb'], p['ket_tb'] = 'dicabut', k
        else:
            p['sebab_tb'], p['ket_tb'] = 'dicabut', 'Dicabut (peraturan pencabutnya belum tercatat di aplikasi)'

USULAN = os.path.join(ROOT, 'data', 'usulan_pencabutan.json')

def usulan_pencabutan(db):
    """Kalimat pencabutan di naskah yang belum menjadi relasi (peraturan yang dicabut masih tampil berlaku).
    Tidak diterapkan otomatis -- pembaca kalimat masih bisa salah -- tapi ditulis ke data/usulan_pencabutan.json
    untuk ditinjau; yang disetujui dipindah ke data/relasi_tambahan.json."""
    jk = {j['id']: j['kode'] for j in db['jenis_peraturan']}
    P = {p['id']: p for p in db['peraturan']}
    kunci = {(jk.get(p['jenis_id']), str(p.get('nomor')), p.get('tahun')): p['id'] for p in db['peraturan']}
    ada = {(r['dari_id'], r['ke_id']) for r in db['relasi_peraturan'] if r['jenis_relasi'] in ('MENCABUT', 'MENCABUT_SEBAGIAN')}
    # usulan yang sudah ditinjau dan ditolak (mis. ternyata perubahan, bukan pencabutan) tidak diusulkan lagi
    f_tolak = os.path.join(ROOT, 'data', 'usulan_ditolak.json')
    tolak = {(x['dari'], x['ke']) for x in json.load(open(f_tolak, encoding='utf8'))} if os.path.exists(f_tolak) else set()
    out = []
    for q, p in P.items():
        f = os.path.join(PASAL, f'{q}.json')
        if not os.path.exists(f): continue
        try: t = ' '.join((x.get('isi') or '') for x in json.load(open(f, encoding='utf8')))
        except Exception: continue
        for kal in KODE.kalimat_cabut(t):
            for kd, sebagian in KODE.dicabut_dari_kalimat(kal):
                pid = kunci.get((kd[0], str(kd[1]), kd[2]))
                if not pid or pid == q or (q, pid) in ada: continue
                b = P[pid]
                if (p['nomor_lengkap'], b['nomor_lengkap']) in tolak: continue
                if b.get('status') == 'Dicabut' or (b.get('tahun') or 0) > (p.get('tahun') or 0): continue
                if KODE.TINGKAT.get(jk.get(b['jenis_id']), 9) < KODE.TINGKAT.get(jk.get(p['jenis_id']), 9): continue
                out.append({'dari': p['nomor_lengkap'], 'ke': b['nomor_lengkap'], 'jenis': 'MENCABUT_SEBAGIAN' if sebagian else 'MENCABUT',
                            'bukti': kal[:600]})
                ada.add((q, pid))
    json.dump(out, open(USULAN, 'w', encoding='utf8'), ensure_ascii=False, indent=1)
    return len(out)

def tetapkan_status(db):
    """Status peraturan yang belum ditinjau diturunkan dari relasi: dicabut > diubah > berlaku.
    Peraturan yang sudah ditinjau manual tidak disentuh."""
    dicabut = {r['ke_id'] for r in db['relasi_peraturan'] if r['jenis_relasi'] == 'MENCABUT'}
    diubah = {r['ke_id'] for r in db['relasi_peraturan'] if r['jenis_relasi'] in ('MENGUBAH', 'MENCABUT_SEBAGIAN')}
    for p in db['peraturan']:
        if p.get('ditinjau', True) and p.get('status'): continue
        sj = (p.get('status_jdih') or '').lower()
        if p['id'] in dicabut or 'tidak berlaku' in sj or 'dicabut' in sj: p['status'] = 'Dicabut'
        elif p['id'] in diubah or 'diubah' in sj: p['status'] = 'Berlaku (diubah)'
        else: p['status'] = 'Berlaku'

# entri yang terbukti keliru (judul dan isi tidak cocok) -> dihapus setiap terbit
HAPUS = {('UU', '123', 2021)}   # "UU 123 Tahun 2021": judul UU HPP, isi pasal Bea Meterai (sisa data awal)

# entri yang judul/nomornya keliru di sumber (pajak.go.id) tetapi naskahnya benar -> dikoreksi setiap terbit
KOREKSI_ENTRI = {
    ('PMK', '105', 2005): {'nomor_lengkap': '105/PMK.06/2005',
                           'judul': 'Penyesuaian harga satuan dan nilai kontrak kegiatan pemerintah tahun anggaran 2005'},
}   # judul lama "PPN ... bahan baku makanan ternak/unggas ditanggung oleh pemerintah" tidak sesuai naskah resmi JDIH

def koreksi_entri(db, jkode):
    n = 0
    for p in db['peraturan']:
        k = KOREKSI_ENTRI.get((jkode.get(p['jenis_id']), str(p.get('nomor')), p.get('tahun')))
        if k and any(p.get(a) != b for a, b in k.items()): p.update(k); n += 1
        # spasi tak terputus yang tersimpan rusak (dua kali salah kodekan): "BANGUNANÃƒâ€šÃ‚Â "
        j = p.get('judul') or ''
        if re.search('[ÃÂ]|â€', j):
            b = re.sub(r'\s+', ' ', re.sub('(?:[ÃÂ].?|â€.)+', ' ', j)).strip()
            if b != j: p['judul'] = b; n += 1
    return n

def hapus_keliru(db, jkode):
    buang = {p['id'] for p in db['peraturan'] if (jkode.get(p['jenis_id']), str(p.get('nomor')), p.get('tahun')) in HAPUS}
    if not buang: return 0
    db['peraturan'] = [p for p in db['peraturan'] if p['id'] not in buang]
    for t in ('peraturan_topik', 'ringkasan', 'lampiran', 'peraturan_tag', 'pasal'):
        db[t] = [x for x in db.get(t, []) if x.get('peraturan_id') not in buang]
    db['relasi_peraturan'] = [r for r in db['relasi_peraturan'] if r['dari_id'] not in buang and r['ke_id'] not in buang]
    for i in buang:
        f = os.path.join(PASAL, f'{i}.json')
        if os.path.exists(f): os.remove(f)
    return len(buang)

# entri ganda: {id_dibuang: id_dipertahankan}, beserta perbaikan label entri yang dipertahankan
GABUNG = {1834: 1804,   # PER-1/PJ/2024 tercatat dua kali: 1834 (JDIH, tanpa teks) dan 1804 (pajak.go.id, 17 pasal)
          2419: 4673}   # PER-5/PJ/2025: 2419 (JDIH, tanpa teks) dan 4673 (pajak.go.id, 20 pasal, tercatat sebagai KEP)
LABEL = {4673: {'jenis_id': 7, 'nomor': '5/PJ', 'nomor_lengkap': 'PER-5/PJ/2025', 'instansi_id': 4},
         1804: {'nomor': '1/PJ', 'nomor_lengkap': 'PER-1/PJ/2024', 'instansi_id': 4,
                'file_pdf': 'https://jdih.kemenkeu.go.id/api/download/5903a779-ab98-4695-8f36-6aa7d5151fdf/PER1PJ2024.pdf'}}

def gabung_ganda(db):
    ada = {p['id'] for p in db['peraturan']}; n = 0
    for buang, tetap in GABUNG.items():
        if buang not in ada or tetap not in ada: continue
        db['peraturan'] = [p for p in db['peraturan'] if p['id'] != buang]
        for r in db['relasi_peraturan']:
            if r['dari_id'] == buang: r['dari_id'] = tetap
            if r['ke_id'] == buang: r['ke_id'] = tetap
        db['relasi_peraturan'] = [r for r in db['relasi_peraturan'] if r['dari_id'] != r['ke_id']]
        for t in ('peraturan_topik', 'ringkasan', 'lampiran', 'peraturan_tag', 'pasal'):
            db[t] = [x for x in db.get(t, []) if x.get('peraturan_id') != buang]
        n += 1
    for p in db['peraturan']:
        if p['id'] in LABEL: p.update(LABEL[p['id']])
    return n

def per_tanpa_awalan(db, jenis):
    """Peraturan Dirjen yang tercatat sebagai KEP dengan nomor 'N/PJ/TTTT' (tanpa awalan 'PER-'), padahal sumbernya
    halaman '.../per-N-pj-TTTT' atau judulnya 'Peraturan Direktur Jenderal ...': dilabeli ulang menjadi PER-N/PJ/TTTT.
    Bila PER-N/PJ/TTTT juga sudah tercatat (biasanya entri JDIH tanpa teks), keduanya digabung: yang punya teks
    dipertahankan, relasi dipindahkan, dan status Dicabut dari entri lain ikut terbawa."""
    by = {p['nomor_lengkap']: p for p in db['peraturan']}
    teks = lambda p: os.path.exists(os.path.join(PASAL, f"{p['id']}.json"))
    buang = {}; n = 0
    for p in list(db['peraturan']):
        if p['jenis_id'] != jenis['KEP'] or p['id'] in buang: continue
        m = re.fullmatch(r'0*(\d+)/PJ/(\d{4})', p.get('nomor_lengkap') or '')
        if not m: continue
        kode = f'PER-{m.group(1)}/PJ/{m.group(2)}'
        q = by.get(kode)
        url = p.get('url_sumber') or ''; judul = (p.get('judul') or '').lower()
        mirip = q is not None and (not q.get('judul') or q['judul'].lower()[:30] == judul[:30])
        if '/kep-' in url or '-kep-' in url: continue
        if not ('-per-' in url or 'perdjp-' in url or judul.startswith('peraturan dir') or mirip
                or (int(m.group(2)) >= 2008 and re.search(r'/peraturan/[A-Za-z0-9]+-\d+-pj-\d{4}$', url))): continue
        tetap, lain = (q, p) if (q and teks(q)) else (p, q)
        if q:
            for k in ('judul', 'tgl_ditetapkan', 'url_sumber', 'file_pdf'):
                if not tetap.get(k) and lain.get(k): tetap[k] = lain[k]
            if lain.get('status') == 'Dicabut' and tetap.get('status') != 'Dicabut':
                tetap['status'] = 'Dicabut'; tetap['status_jdih'] = lain.get('status_jdih') or 'Dicabut'
                tetap['ditinjau'] = lain.get('ditinjau', False)
            buang[lain['id']] = tetap['id']
        tetap.update({'jenis_id': jenis['PER'], 'nomor': f'{m.group(1)}/PJ', 'nomor_lengkap': kode})
        n += 1
    if buang:
        db['peraturan'] = [p for p in db['peraturan'] if p['id'] not in buang]
        for r in db['relasi_peraturan']:
            r['dari_id'] = buang.get(r['dari_id'], r['dari_id']); r['ke_id'] = buang.get(r['ke_id'], r['ke_id'])
        db['relasi_peraturan'] = [r for r in db['relasi_peraturan'] if r['dari_id'] != r['ke_id']]
        for t in ('peraturan_topik', 'ringkasan', 'lampiran', 'peraturan_tag', 'pasal'):
            db[t] = [x for x in db.get(t, []) if x.get('peraturan_id') not in buang]
    return n, len(buang)

def terapkan_tambahan(db):
    """Teks pasal hasil tahap 'lengkapi' (tarik_massal/lengkapi.py): jumlah pasal, penanda OCR, berlaku bertahap."""
    tamb = json.load(open(os.path.join(ROOT, 'data', 'teks_tambahan.json'), encoding='utf8')) if os.path.exists(os.path.join(ROOT, 'data', 'teks_tambahan.json')) else {}
    by = {str(p['id']): p for p in db['peraturan']}
    for i, info in tamb.items():
        p = by.get(i); f = os.path.join(PASAL, f'{i}.json')
        if not p or not os.path.exists(f): continue
        p['n_pasal'] = len(json.load(open(f, encoding='utf8')))
        if info.get('ocr'): p['teks_ocr'] = True
        else: p.pop('teks_ocr', None)
        # naskah resmi tidak tersedia online: teks dari salinan yang diketik ulang (scripts/naskah_tempel.py)
        if info.get('salinan'): p['teks_salinan'] = True
        else: p.pop('teks_salinan', None)
        if info.get('pdf') and not p.get('file_pdf'): p['file_pdf'] = info['pdf']

def terapkan_lampiran_tarif(db):
    """Halaman asli lampiran tabel tarif (scripts/tarif.py) dimasukkan ke tabel lampiran, tampil seperti formulir."""
    d = os.path.join(ROOT, 'data', 'tarif')
    if not os.path.isdir(d): return 0
    baru = []
    for fn in os.listdir(d):
        if not re.match(r'^\d+\.json$', fn): continue
        try: l = json.load(open(os.path.join(d, fn), encoding='utf8')).get('lampiran')
        except Exception: l = None
        if l and os.path.exists(os.path.join(ROOT, l['file'])): baru.append(l)
    files = {l['file'] for l in baru}
    db['lampiran'] = [x for x in db.get('lampiran', []) if x.get('file') not in files] + baru
    return len(baru)

def terapkan_formulir(db):
    """Formulir hasil scripts/formulir.py (data/formulir/<id>.json) dimasukkan ke tabel lampiran untuk menu Formulir."""
    d = os.path.join(ROOT, 'data', 'formulir')
    if not os.path.isdir(d): return 0
    baru = []
    for fn in os.listdir(d):
        if not re.match(r'^\d+\.json$', fn): continue
        try: baru += [l for l in json.load(open(os.path.join(d, fn), encoding='utf8')) if os.path.exists(os.path.join(ROOT, l['file']))]
        except Exception: pass
    pids = {l['peraturan_id'] for l in baru}
    db['lampiran'] = [x for x in db.get('lampiran', []) if not (x['peraturan_id'] in pids and x.get('jenis') == 'formulir')] + baru
    return len(baru)

def norm_kode(k): return re.sub(r'[^a-z0-9]', '', (k or '').lower())

def terapkan_ringkasan_ekstrak(db):
    """Ringkasan ekstraktif (kalimat pasal apa adanya) untuk peraturan yang belum punya ringkasan tertulis maupun
    ringkasan lain. Ditandai oleh='ekstrak' supaya aplikasi memberi catatan bahwa ringkasan disusun otomatis."""
    import ringkas_ekstrak as RE
    pd = os.path.join(ROOT, 'data', 'pasal')
    if not os.path.isdir(pd): return 0
    ada = {r['peraturan_id'] for r in db.get('ringkasan', []) if r.get('oleh') != 'ekstrak'}
    baru = [dict(r, oleh='ekstrak', draf=False) for r in RE.buat(db, pd, kecuali=ada)]
    db['ringkasan'] = [r for r in db.get('ringkasan', []) if r.get('oleh') != 'ekstrak'] + baru
    return len(baru)

def terapkan_ringkasan_tulis(db):
    """data/ringkasan_tulis.json: ringkasan yang ditulis dari naskah (bukan teks resmi). Menggantikan ringkasan lama
    untuk peraturan yang sama; ditandai oleh='tulis' supaya aplikasi memberi catatan "cocokkan dengan naskah resmi"."""
    f = os.path.join(ROOT, 'data', 'ringkasan_tulis.json')
    if not os.path.exists(f): return 0
    kd = {norm_kode(p.get('nomor_lengkap')): p['id'] for p in db['peraturan']}
    baru = {}
    for r in json.load(open(f, encoding='utf8')):
        pid = r.get('peraturan_id') or kd.get(norm_kode(r.get('kode')))   # boleh dirujuk dengan nomor, mis. "SE-1/PJ/2024"
        if pid: baru[pid] = dict({k: v for k, v in r.items() if k != 'kode'}, peraturan_id=pid, oleh='tulis', draf=False)
    ada = {p['id'] for p in db['peraturan']}
    baru = {k: v for k, v in baru.items() if k in ada}
    db['ringkasan'] = [r for r in db.get('ringkasan', []) if r['peraturan_id'] not in baru] + list(baru.values())
    return len(baru)

def terapkan_topik_tambahan(db):
    """data/topik_tambahan.json: {nomor_lengkap: [id topik]} untuk peraturan yang topiknya tidak terdeteksi otomatis."""
    f = os.path.join(ROOT, 'data', 'topik_tambahan.json')
    if not os.path.exists(f): return 0
    tamb = {k: v for k, v in json.load(open(f, encoding='utf8')).items() if not k.startswith('_')}
    by = {p['nomor_lengkap']: p['id'] for p in db['peraturan']}
    ada = {(x['peraturan_id'], x['topik_id']) for x in db['peraturan_topik']}
    topik = {t['id'] for t in db['topik']}
    n = 0
    for nomor, ids in tamb.items():
        pid = by.get(nomor)
        if pid is None: print(f'Topik tambahan: {nomor} tidak ditemukan'); continue
        for t in ids:
            if t in topik and (pid, t) not in ada:
                db['peraturan_topik'].append({'peraturan_id': pid, 'topik_id': t}); ada.add((pid, t)); n += 1
    return n


def perbaiki_berlaku(db):
    """Tanggal mulai berlaku utama dari kalimat penutup ('... ini mulai berlaku pada tanggal diundangkan'),
    bukan dari ketentuan bertahap; ketentuan bertahap disusun ulang. Peraturan yang ditinjau manual tidak disentuh."""
    n = 0
    for p in db['peraturan']:
        if p.get('ditinjau') is True: continue
        f = os.path.join(PASAL, f"{p['id']}.json")
        if not os.path.exists(f):
            if p.get('tgl_berlaku') and p.get('tgl_diundangkan') and p['tgl_berlaku'] < p['tgl_diundangkan']:
                # tanpa teks: tanggal berlaku metadata JDIH = tanggal penetapan; tidak mungkin berlaku sebelum diundangkan
                p['tgl_berlaku'] = p['tgl_diundangkan']; p['ket_berlaku'] = p.get('ket_berlaku') or 'diundangkan'; n += 1
            continue
        ps = json.load(open(f, encoding='utf8'))
        tgl, ket = TEKS.berlaku(ps)
        lama = (p.get('tgl_berlaku'), p.get('ket_berlaku'), p.get('berlaku_rinci'))
        aneh = p.get('tgl_berlaku') and p.get('tgl_diundangkan') and p['tgl_berlaku'] < p['tgl_diundangkan']
        if ket and (p.get('sumber_id') == 3 or not p.get('tgl_berlaku') or aneh):
            p['tgl_berlaku'] = tgl or TEKS.tgl_dari_ket(ket, p.get('tgl_ditetapkan'), p.get('tgl_diundangkan')) or p.get('tgl_berlaku'); p['ket_berlaku'] = ket
        elif aneh:
            # metadata JDIH kadang mengisi tanggal berlaku = tanggal penetapan; peraturan tidak berlaku sebelum diundangkan
            p['tgl_berlaku'] = p['tgl_diundangkan']; p['ket_berlaku'] = p.get('ket_berlaku') or 'diundangkan'
        p['berlaku_rinci'] = TEKS.berlaku_rinci(ps) or None
        if (p.get('tgl_berlaku'), p.get('ket_berlaku'), p.get('berlaku_rinci')) != lama: n += 1
    return n

DIKECUALIKAN = os.path.join(ROOT, 'data', 'dikecualikan.json')

def saring_publik(db):
    """Salinan db untuk aplikasi tanpa peraturan di data/dikecualikan.json (bukan aturan pajak/cukai/pabean).
    db_dasar.json tetap menyimpannya; menghapus nomor dari daftar itu mengembalikannya ke aplikasi."""
    nn = {re.sub(r'[^a-z0-9]', '', x['nomor'].lower()) for x in json.load(open(DIKECUALIKAN, encoding='utf8'))} if os.path.exists(DIKECUALIKAN) else set()
    buang = {p['id'] for p in db['peraturan'] if re.sub(r'[^a-z0-9]', '', (p.get('nomor_lengkap') or '').lower()) in nn}
    # Peraturan yang masih berlaku tetapi naskahnya belum ada (menunggu diunduh) belum ditayangkan: kartunya kosong.
    # Peraturan yang sudah tidak berlaku tetap tampil walau tanpa naskah (status & penggantinya tetap berguna).
    ada_isi = {x.get('peraturan_id') for t in ('pasal', 'lampiran', 'ringkasan') for x in db.get(t) or [] if isinstance(x, dict)}
    belum = {p['id'] for p in db['peraturan'] if p.get('status') != 'Dicabut' and p['id'] not in buang and p['id'] not in ada_isi
             and not os.path.exists(os.path.join(PASAL, f"{p['id']}.json"))}
    if belum: print(f'Belum ditayangkan (masih berlaku, naskah belum ada): {len(belum)}')
    buang |= belum
    if not buang: return db, set()
    pub = dict(db)
    pub['peraturan'] = [p for p in db['peraturan'] if p['id'] not in buang]
    for t, v in db.items():
        if t != 'peraturan' and isinstance(v, list) and v and isinstance(v[0], dict) and 'peraturan_id' in v[0]:
            pub[t] = [x for x in v if x.get('peraturan_id') not in buang]
    pub['relasi_peraturan'] = [r for r in db['relasi_peraturan'] if r['dari_id'] not in buang and r['ke_id'] not in buang]
    return pub, buang

TAHUKAH_MAKS = 165   # karakter; widget "Tahukah kamu" (4×2) harus selalu memuat seluruh kutipan tanpa terpotong

def tahukah(pub, singkat, n=180):
    """Kutipan untuk widget "Tahukah kamu": satu ayat utuh, apa adanya, dari peraturan yang berstatus Berlaku (bukan
    yang sudah diubah) dan teksnya dari naskah resmi (bukan OCR). Hanya ayat yang berdiri sendiri: pendek, berakhir
    titik, tanpa rujukan "sebagaimana dimaksud", tanpa daftar huruf/angka, bukan ketentuan penutup."""
    ft = os.path.join(ROOT, 'data', 'teks_tambahan.json')
    tamb = json.load(open(ft, encoding='utf8')) if os.path.exists(ft) else {}
    jk = {j['id']: j['kode'] for j in pub.get('jenis_peraturan', [])}
    buang = re.compile(r'dimaksud|tersebut|berikut|sebagai berikut|mulai berlaku|diundangkan|Agar setiap orang|dicabut|'
                       r'tidak berlaku|Lampiran|huruf [a-z]\b|angka \d|ayat \(\d|Pasal \d|[:;]|\.\.|  |\b\w \w\w\w', re.I)
    perlu = re.compile(r'pajak|\bPPh\b|\bPPN|PPnBM|bea masuk|bea keluar|cukai|penghasilan|faktur|restitusi|\bSPT\b|NPWP|'
                       r'kompensasi|pembebasan|penyusutan|pemotongan|pemungutan|keberatan|banding|imbalan bunga|kepabeanan', re.I)
    lain = re.compile(r'PNBP|Bukan Pajak|sesuai dengan ketentuan peraturan perundang-undangan|surat tugas|pengadaan|anggaran|\bDIPA\b|\bPTN\b|Peraturan Menteri ini|Peraturan Direktur Jenderal ini|'
                      r'Peraturan Pemerintah ini|Undang-Undang ini|Keputusan Menteri ini|Pasal ini', re.I)
    # kosakata dari naskah ketikan (html/htm): kata yang tidak pernah muncul di sana dianggap salah baca (OCR/PDF rusak)
    kata = collections.Counter()
    for p in pub['peraturan']:
        t = tamb.get(str(p['id'])) or {}
        if t.get('sumber') not in ('html', 'htm'): continue
        f = os.path.join(PASAL, f"{p['id']}.json")
        try:
            for x in json.load(open(f, encoding='utf8')): kata.update(w.lower() for w in re.findall(r'[A-Za-z]+', x.get('isi') or ''))
        except Exception: pass
    def bersih(k):
        if re.search(r'[A-Za-z][0-9\[\]][A-Za-z]|[A-Za-z]\]|\[[A-Za-z]|\b\w \w \w\b|\. \.|[\'`"]', k): return False
        return all(kata[w.lower()] >= 3 or w.isupper() for w in re.findall(r'[A-Za-z]+', k))
    calon = []
    for p in pub['peraturan']:
        if p.get('status') != 'Berlaku' or jk.get(p.get('jenis_id')) not in ('UU', 'PP', 'PMK', 'PER', 'KMK'): continue
        t = tamb.get(str(p['id'])) or {}
        if t.get('ocr') or t.get('salinan') or t.get('sumber') not in ('html', 'htm', 'pdf'): continue
        f = os.path.join(PASAL, f"{p['id']}.json")
        if not os.path.exists(f): continue
        try: ps = json.load(open(f, encoding='utf8'))
        except Exception: continue
        dari = 0
        for x in ps:
            if not re.fullmatch(r'\d+[A-Z]?', str(x.get('nomor_pasal') or '')): continue
            for m in re.finditer(r'(?:^|\n)\((\d+[a-z]?)\)\s*([A-Z][^\n]+)', x.get('isi') or ''):
                ay, k = m.group(1), ' '.join(m.group(2).split())
                if not (70 <= len(k) <= TAHUKAH_MAKS) or not k.endswith('.') or buang.search(k) or lain.search(k) \
                        or not perlu.search(k) or not bersih(k): continue
                calon.append((p['id'], f"{singkat(p)}, Pasal {x['nomor_pasal']} ayat ({ay})", k, p.get('tahun') or 0))
                dari += 1
                if dari >= 3: break
            if dari >= 3: break
    # data/tahukah.json (opsional): daftar kurasi sendiri [{"id":…, "ref":"PMK 81/2024, Pasal 25 ayat (1)", "teks":"…"}],
    # dipakai sebagai pengganti daftar otomatis bila ada; teks yang lebih panjang dari batas widget dilewati
    fk = os.path.join(ROOT, 'data', 'tahukah.json')
    if os.path.exists(fk):
        try:
            kur = [x for x in json.load(open(fk, encoding='utf8')) if x.get('teks') and len(x['teks']) <= TAHUKAH_MAKS]
            if kur: return kur
        except Exception: pass
    # urutan tetap tapi teracak (bergantung isi, bukan waktu), agar hari berturut-turut tidak dari peraturan yang sama
    import hashlib
    calon.sort(key=lambda c: hashlib.md5(c[2].encode()).hexdigest())
    return [{'id': i, 'ref': r, 'teks': k} for i, r, k, _ in calon[:n]]

def buat_widget(pub, n=8):
    """dist/widget.json: peraturan terbaru (urutan sama dengan kartu "Peraturan terbaru" di aplikasi) beserta ringkasan
    pendeknya, untuk widget layar utama Android. Kecil (±5 KB) agar widget cepat diperbarui walau sinyal lemah."""
    jk = {j['id']: j['kode'] for j in pub.get('jenis_peraturan', [])}
    rk = {r['peraturan_id']: r for r in pub.get('ringkasan') or []}
    tgl = lambda p: p.get('tgl_diundangkan') or p.get('tgl_ditetapkan') or p.get('tgl_berlaku') or (f"{p['tahun']}-01-01" if p.get('tahun') else '')
    def pendek(t, m=170):
        t = ' '.join((t or '').split())
        if len(t) <= m: return t
        k = t[:m]; i = max(k.rfind('. '), k.rfind('; '))
        return (k[:i + 1] if i > 80 else k[:k.rfind(' ')] + '…')
    def singkat(p):
        k = jk.get(p.get('jenis_id'), '')
        if p.get('singkatan') and k == 'UU': return f"UU {p['singkatan']}"
        return f"{k} {p.get('nomor') or ''}/{p.get('tahun') or ''}".strip().rstrip('/')
    semua = {p['id']: p for p in pub['peraturan']}
    ps = sorted(pub['peraturan'], key=lambda p: (tgl(p), p['id']), reverse=True)[:n]
    # riwayat (mengubah/mencabut, diubah/dicabut oleh) dan peraturan terkait (topik sama) untuk widget yang lapang
    KE = {'MENGUBAH': 'Mengubah', 'MENCABUT': 'Mencabut', 'MENCABUT_SEBAGIAN': 'Mencabut sebagian', 'MELAKSANAKAN': 'Melaksanakan'}
    OLEH = {'MENGUBAH': 'Diubah oleh', 'MENCABUT': 'Dicabut oleh', 'MENCABUT_SEBAGIAN': 'Dicabut sebagian oleh'}
    topik = collections.defaultdict(set); per_topik = collections.defaultdict(set)
    for r in pub.get('peraturan_topik') or []:
        topik[r['peraturan_id']].add(r['topik_id']); per_topik[r['topik_id']].add(r['peraturan_id'])
    def riwayat(p):
        hasil, lihat = [], {p['id']}
        for r in pub.get('relasi_peraturan') or []:
            if r['dari_id'] == p['id'] and r['jenis_relasi'] in KE and r['ke_id'] in semua:
                hasil.append({'jenis': KE[r['jenis_relasi']], 'kode': singkat(semua[r['ke_id']]), 'id': r['ke_id']}); lihat.add(r['ke_id'])
            elif r['ke_id'] == p['id'] and r['jenis_relasi'] in OLEH and r['dari_id'] in semua:
                hasil.append({'jenis': OLEH[r['jenis_relasi']], 'kode': singkat(semua[r['dari_id']]), 'id': r['dari_id']}); lihat.add(r['dari_id'])
        # peraturan yang dirujuk dalam judul dan batang tubuh (mis. "Peraturan Menteri Keuangan Nomor 165 Tahun 2023")
        teks = p.get('judul') or ''
        try:
            teks += ' ' + ' '.join(x.get('isi') or '' for x in json.load(open(os.path.join(DIST, 'pasal', f"{p['id']}.json"), encoding='utf8')))
        except Exception:
            pass
        hit = collections.Counter()
        ubah_id = None
        mj = RUJUK.search(p.get('judul') or '')
        if mj: ubah_id = idx.get((JENIS_RUJUK.get(' '.join(mj.group(1).split())), mj.group(2).split('/')[0].lstrip('0'), mj.group(3)))
        for m in RUJUK.finditer(teks):
            k = JENIS_RUJUK.get(' '.join(m.group(1).split()))
            q = idx.get((k, m.group(2).split('/')[0].lstrip('0'), m.group(3)))
            if q and q not in lihat: hit[q] += 1
        for q, _ in hit.most_common():
            if len(hasil) >= 4: break
            ubah = (p.get('judul') or '').lower().startswith('perubahan') and singkat(semua[q]) and q == ubah_id
            hasil.append({'jenis': 'Mengubah' if ubah else 'Merujuk', 'kode': singkat(semua[q]), 'id': q}); lihat.add(q)
        return hasil
    JENIS_RUJUK = {'Undang-Undang': 'UU', 'Peraturan Pemerintah': 'PP', 'Peraturan Menteri Keuangan': 'PMK',
                   'Keputusan Menteri Keuangan': 'KMK', 'Peraturan Direktur Jenderal Pajak': 'PER', 'Keputusan Direktur Jenderal Pajak': 'KEP',
                   'Peraturan Presiden': 'PERPRES', 'Peraturan Pemerintah Pengganti Undang-Undang': 'PERPPU'}
    RUJUK = re.compile(r'(Undang-Undang|Peraturan Pemerintah Pengganti Undang-Undang|Peraturan Pemerintah|Peraturan Presiden|Peraturan Menteri Keuangan|Keputusan Menteri Keuangan|Peraturan Direktur Jenderal Pajak|Keputusan Direktur Jenderal Pajak)\s+Nomor\s+([0-9A-Z./-]+?)\s+Tahun\s+(\d{4})')
    idx = {}
    for q in pub['peraturan']:
        num = re.match(r'0*(\d+)', str(q.get('nomor') or ''))
        if num and q.get('tahun'): idx.setdefault((jk.get(q.get('jenis_id')), num.group(1), str(q['tahun'])), q['id'])
    out = []
    for p in ps:
        r = rk.get(p['id']) or {}
        judul = re.sub(r'\s+', ' ', p.get('judul') or '').strip()
        out.append({'id': p['id'], 'kode': singkat(p), 'nomor': p.get('nomor_lengkap'), 'tgl': tgl(p), 'status': p.get('status'),
                    'judul': judul, 'ringkas': pendek(r.get('isi'), 360) or pendek(judul, 320), 'riwayat': riwayat(p)})   # widget memotong sendiri sesuai tinggi
    json.dump({'diperbarui': pub['info_db'].get('diperbarui'), 'peraturan': out, 'tahukah': tahukah(pub, singkat)},
              open(os.path.join(DIST, 'widget.json'), 'w', encoding='utf8'), ensure_ascii=False, separators=(',', ':'))

def main():
    db = json.load(open(DB, encoding='utf8'))
    jenis = {j['kode']: j['id'] for j in db['jenis_peraturan']}; jkode = {v: k for k, v in jenis.items()}
    def cari(kode, nomor, tahun):
        for p in db['peraturan']:
            if jkode.get(p['jenis_id']) == kode and str(p.get('nomor')) == str(nomor) and p.get('tahun') == tahun: return p
    nid = lambda tbl: max([x.get('id', 0) for x in db.get(tbl, [])] + [0]) + 1
    masuk = []
    sebelum = json.dumps(db, ensure_ascii=False, sort_keys=True)   # pembanding: ada perubahan nyata atau tidak
    for s in sorted(os.listdir(INBOX)) if os.path.isdir(INBOX) else []:
        f = os.path.join(INBOX, s, 'meta.json')
        if not os.path.exists(f): continue
        m = json.load(open(f, encoding='utf8'))
        if m.get('status') != 'setuju': continue
        p = cari(m['jenis_kode'], m['nomor'], m['tahun'])
        if not p:
            p = {'id': nid('peraturan')}; db['peraturan'].append(p)
        tambah_jenis(db, jenis, jkode, m['jenis_kode'])
        p.update({'jenis_id': jenis[m['jenis_kode']], 'nomor': m['nomor'], 'tahun': m['tahun'],
                  'nomor_lengkap': m.get('nomor_lengkap') or f"{m['jenis_kode']} {m['nomor']} Tahun {m['tahun']}", 'singkatan': p.get('singkatan', ''),
                  'judul': m.get('judul') or p.get('judul', ''), 'tgl_ditetapkan': m.get('tgl_ditetapkan'), 'tgl_diundangkan': m.get('tgl_diundangkan'),
                  'tgl_berlaku': m.get('tgl_berlaku'), 'ket_berlaku': m.get('ket_berlaku'), 'dimuat': m.get('dimuat'), 'instansi_id': KODE.instansi(m['jenis_kode'], m['nomor']), 'wilayah_id': None,
                  'url_sumber': m['url_sumber'], 'file_pdf': m.get('pdf'), 'sumber_id': 3 if m.get('sumber') == 'pajak.go.id' else 1, 'diperbarui': dt.date.today().isoformat(),
                  'sumber_naskah': m.get('Sumber'), 'halaman': m.get('halaman'),
                  'ditinjau': not m.get('otomatis'), 'status_jdih': m.get('Status'), 'pembaca': m.get('pembaca'), 'berlaku_rinci': m.get('berlaku_rinci') or None})
        db['peraturan_topik'] = [x for x in db['peraturan_topik'] if x['peraturan_id'] != p['id']] + [{'peraturan_id': p['id'], 'topik_id': t} for t in m.get('topik', [])]
        lf = os.path.join(INBOX, s, 'lampiran', 'lampiran.json')
        if os.path.exists(lf):
            tujuan = os.path.join(ROOT, 'lampiran', s)
            if os.path.exists(tujuan): shutil.rmtree(tujuan)
            shutil.copytree(os.path.join(INBOX, s, 'lampiran'), tujuan)
            db['lampiran'] = [x for x in db.get('lampiran', []) if x['peraturan_id'] != p['id']] + \
                [dict(x, peraturan_id=p['id'], file=f"lampiran/{s}/{os.path.basename(x['file'])}") for x in json.load(open(lf, encoding='utf8'))]
        pf = os.path.join(INBOX, s, 'pasal.json')
        if os.path.exists(pf):
            # teks pasal disimpan satu berkas per peraturan (data/pasal/<id>.json) supaya db.json tetap kecil
            ps = bersih_judul([dict(x, peraturan_id=p['id']) for x in json.load(open(pf, encoding='utf8'))])
            os.makedirs(PASAL, exist_ok=True)
            json.dump(ps, open(os.path.join(PASAL, f"{p['id']}.json"), 'w', encoding='utf8'), ensure_ascii=False, separators=(',', ':'))
            db['pasal'] = [x for x in db['pasal'] if x['peraturan_id'] != p['id']]
            p['n_pasal'] = len(ps)
        for r in m.get('relasi', []):
            k = kode_ke_kunci(r['kode'])
            if not k: continue
            kd, no, th, asli = k
            q = cari(kd, no, th)
            if not q:
                tambah_jenis(db, jenis, jkode, kd)
                q = {'id': nid('peraturan'), 'jenis_id': jenis[kd], 'nomor': int(no) if no.isdigit() else no, 'tahun': th,
                     'nomor_lengkap': asli or f'{kd} {no} Tahun {th}', 'singkatan': '', 'judul': r.get('judul', ''), 'instansi_id': KODE.instansi(kd, no),
                     'wilayah_id': None, 'url_sumber': ('https://www.pajak.go.id' + r['href']) if r.get('href') else 'https://jdih.kemenkeu.go.id', 'sumber_id': 3 if r.get('href') else 1}
                db['peraturan'].append(q)
            if not q: continue
            dari, ke = (p['id'], q['id']) if r['arah'] == 'keluar' else (q['id'], p['id'])
            if not any(x['dari_id'] == dari and x['ke_id'] == ke and x['jenis_relasi'] == r['jenis_relasi'] for x in db['relasi_peraturan']):
                db['relasi_peraturan'].append({'id': nid('relasi_peraturan'), 'dari_id': dari, 'ke_id': ke, 'jenis_relasi': r['jenis_relasi'], 'pasal_terkait': None, 'catatan': None})
        masuk.append((s, p['nomor_lengkap'], bool(m.get('otomatis'))))
    hari = dt.date.today()
    nh = hapus_keliru(db, jkode)
    nke = koreksi_entri(db, jkode)
    if nke: print(f'Entri dikoreksi (judul/nomor): {nke}')
    ng = gabung_ganda(db)
    npa, npg = per_tanpa_awalan(db, jenis)
    if npa: print(f'PER tanpa awalan dilabeli ulang: {npa} (digabung dengan entri ganda: {npg})')
    if ng: print(f'Entri ganda digabung: {ng}')
    if nh: print(f'Entri keliru dihapus: {nh}')
    ada = {p['nomor_lengkap'] for p in db['peraturan']}
    for x in masuk:
        if x[1] not in ada: shutil.rmtree(os.path.join(INBOX, x[0]), ignore_errors=True)
    masuk = [x for x in masuk if x[1] in ada]   # entri keliru yang terbaca ulang tidak dihitung sebagai peraturan baru
    terapkan_tambahan(db)
    # jumlah pasal untuk setiap berkas data/pasal/<id>.json, juga yang tidak tercatat di teks_tambahan.json
    # (tanpa n_pasal aplikasi menganggap teks belum ada dan kartunya kosong, mis. PMK 80 Tahun 2026)
    for p in db['peraturan']:
        f = os.path.join(PASAL, f"{p['id']}.json")
        if not p.get('n_pasal') and os.path.exists(f):
            try: p['n_pasal'] = len(json.load(open(f, encoding='utf8'))) or None
            except Exception: pass
    nt = terapkan_topik_tambahan(db)
    nr = terapkan_ringkasan_tulis(db)
    # Ringkasan hanya yang ditulis dan ditinjau manusia (data/ringkasan_tulis.json); ringkasan otomatis/ekstraktif tidak dipakai.
    nb = len(db.get('ringkasan', []))
    db['ringkasan'] = [r for r in db.get('ringkasan', []) if r.get('oleh') == 'tulis']
    if nb - len(db['ringkasan']): print(f'Ringkasan otomatis dibuang: {nb - len(db["ringkasan"])}')
    nf = terapkan_formulir(db)
    if nf: print(f'Formulir: {nf}')
    nl = terapkan_lampiran_tarif(db)
    if nl: print(f'Lampiran tabel tarif: {nl} naskah')
    if nr: print(f'Ringkasan tertulis: {nr} peraturan')
    if nt: print(f'Topik tambahan diterapkan: {nt} pasangan peraturan-topik')
    nk = koreksi_relasi(db, jkode)
    if nk: print(f'Relasi/status dikoreksi: {nk} peraturan')
    nj = terapkan_status_jdih(db)
    if nj: print(f'Status dari JDIH (dicabut): {nj} peraturan')
    njt = terapkan_judul_tambahan(db)
    if njt: print(f'Judul diisi dari data/judul_tambahan.json: {njt} peraturan')
    ntb = terapkan_tidak_berlaku(db)
    if ntb: print(f'Tidak berlaku tanpa dicabut (einmalig dll.): {ntb} peraturan')
    tetapkan_status(db)
    tandai_sebab(db)
    nu = usulan_pencabutan(db)
    if nu: print(f'Usulan pencabutan untuk ditinjau (data/usulan_pencabutan.json): {nu}')
    n = rapikan_semua_pasal(db)
    for p in db['peraturan']:   # jumlah pasal bisa berkurang (lampiran yang terbaca sebagai pasal dibuang)
        f = os.path.join(PASAL, f"{p['id']}.json")
        if p.get('n_pasal') and os.path.exists(f):
            try: p['n_pasal'] = len(json.load(open(f, encoding='utf8'))) or p['n_pasal']
            except Exception: pass
    grup = {}
    for x in db['pasal']: grup.setdefault(x['peraturan_id'], []).append(x)
    for g in grup.values(): bersih_judul(sorted(g, key=lambda x: x.get('urutan', 0)))
    if n: print(f'Judul BAB/Bagian terbawa dirapikan di {n} berkas pasal')
    nb = perbaiki_berlaku(db)
    if nb: print(f'Tanggal/ketentuan mulai berlaku diperbarui: {nb} peraturan')
    berubah = json.dumps(db, ensure_ascii=False, sort_keys=True) != sebelum
    if masuk or berubah or n:
        db['info_db'] = {'versi': dt.datetime.now(dt.timezone.utc).strftime('%Y.%m.%d.%H%M'), 'diperbarui': hari.isoformat(), 'catatan': (f'Ditambahkan {len(masuk)} peraturan: ' + ', '.join(x[1] for x in masuk[:20]) + (' …' if len(masuk) > 20 else '')) if masuk else 'Perbaikan data dan teks pasal'}
        json.dump(db, open(DB, 'w', encoding='utf8'), ensure_ascii=False, indent=1)
        os.makedirs(ARSIP, exist_ok=True)
        for s, _, oto in masuk:
            if oto:  # pengambilan massal: isinya sudah ada di database & data/pasal, folder inbox tidak perlu diarsip
                shutil.rmtree(os.path.join(INBOX, s), ignore_errors=True); continue
            tujuan = os.path.join(ARSIP, s)
            if os.path.exists(tujuan): shutil.rmtree(tujuan)
            shutil.move(os.path.join(INBOX, s), tujuan)
    os.makedirs(DIST, exist_ok=True)
    pub, dikec = saring_publik(db)
    # versi teks pasal per peraturan: aplikasi mengunduh ulang teks yang tersimpan di perangkat bila isinya berubah
    pub = dict(pub); pub['peraturan'] = [dict(p) for p in pub['peraturan']]
    for p in pub['peraturan']:
        f = os.path.join(PASAL, f"{p['id']}.json")
        if os.path.exists(f): p['pv'] = hashlib.sha1(open(f, 'rb').read()).hexdigest()[:8]
    if dikec: print(f'Dikecualikan dari aplikasi (data/dikecualikan.json): {len(dikec)}')
    data = json.dumps(pub, ensure_ascii=False, separators=(',', ':')).encode('utf8')
    open(os.path.join(DIST, 'db.json'), 'wb').write(data)
    iv, iu = buat_indeks(pub)
    json.dump({'versi': db['info_db']['versi'], 'diperbarui': db['info_db']['diperbarui'], 'jumlah_peraturan': len(pub['peraturan']),
               'url_db': 'db.json', 'ukuran': len(data), 'sha256': hashlib.sha256(data).hexdigest(),
               'url_indeks': 'indeks.json', 'indeks': iv, 'ukuran_indeks': iu},
              open(os.path.join(DIST, 'versi.json'), 'w', encoding='utf8'), ensure_ascii=False, indent=1)
    if os.path.isdir(PASAL):
        if os.path.exists(os.path.join(DIST, 'pasal')): shutil.rmtree(os.path.join(DIST, 'pasal'))
        shutil.copytree(PASAL, os.path.join(DIST, 'pasal'), ignore=shutil.ignore_patterns(*[f'{i}.json' for i in dikec]))
    # gambar & PDF formulir (folder lampiran/) TIDAK lagi ikut ke situs Pages (batas ukuran situs 1 GB):
    # aplikasi mengambilnya langsung dari repo lewat raw.githubusercontent.com. Set LAMPIRAN_DI_PAGES=1 untuk cara lama.
    if os.path.exists(os.path.join(DIST, 'lampiran')) and os.environ.get('LAMPIRAN_DI_PAGES') != '1':
        shutil.rmtree(os.path.join(DIST, 'lampiran'))
    if os.path.isdir(os.path.join(ROOT, 'lampiran')) and os.environ.get('LAMPIRAN_DI_PAGES') == '1':
        if os.path.exists(os.path.join(DIST, 'lampiran')): shutil.rmtree(os.path.join(DIST, 'lampiran'))
        shutil.copytree(os.path.join(ROOT, 'lampiran'), os.path.join(DIST, 'lampiran'), ignore=shutil.ignore_patterns('lampiran.json'))
    # lampiran tabel tarif yang disusun ulang dari PDF (scripts/tarif.py): diunduh aplikasi saat pasalnya dibuka
    trf = os.path.join(ROOT, 'data', 'tarif')
    if os.path.isdir(trf):
        if os.path.exists(os.path.join(DIST, 'tarif')): shutil.rmtree(os.path.join(DIST, 'tarif'))
        shutil.copytree(trf, os.path.join(DIST, 'tarif'))
    brt = os.path.join(ROOT, 'data', 'berita.json')
    if os.path.exists(brt):
        shutil.copyfile(brt, os.path.join(DIST, 'berita.json'))
    try:   # tarif bunga sanksi bulanan disusun dari KMK di database (scripts/sanksi.py)
        import sanksi; sanksi.main()
    except Exception as e: print('sanksi gagal:', e)
    snk = os.path.join(ROOT, 'data', 'sanksi.json')
    if os.path.exists(snk):
        shutil.copyfile(snk, os.path.join(DIST, 'sanksi.json'))
    buat_widget(pub)
    for nm in ('iklan.json',):   # pengaturan iklan AdMob (frekuensi, ID unit) — bisa diubah tanpa rilis ulang aplikasi
        sp = os.path.join(ROOT, 'data', nm)
        if os.path.exists(sp):
            shutil.copyfile(sp, os.path.join(DIST, nm))
    kam = os.path.join(ROOT, 'data', 'keamanan.json')   # sidik jari kunci APK resmi (aplikasi menolak salinan tidak resmi)
    if os.path.exists(kam):
        shutil.copyfile(kam, os.path.join(DIST, 'keamanan.json'))
    krs = os.path.join(ROOT, 'data', 'kurs.json')   # kurs pajak mingguan (scripts/kurs.py)
    if os.path.exists(krs):
        shutil.copyfile(krs, os.path.join(DIST, 'kurs.json'))
    app = os.path.join(ROOT, 'app', 'index.html')
    if os.path.exists(app):
        html = open(app, encoding='utf8').read()
        # Isi alamat sumber pembaruan (GitHub Pages repo ini) supaya aplikasi, termasuk APK yang dibangun
        # dari index.html hasil terbit, tahu ke mana harus mengecek versi.json.
        url = os.environ.get('PAGES_URL', '').strip()
        repo = os.environ.get('GITHUB_REPOSITORY', '')
        if not url and '/' in repo:
            pemilik, nama = repo.split('/', 1)
            url = f'https://{pemilik.lower()}.github.io/{nama}/'
        if url:
            html = html.replace("/*UPD_URL*/''", "/*UPD_URL*/" + json.dumps(url.rstrip('/') + '/'))
            print('Sumber pembaruan aplikasi:', url)
        open(os.path.join(DIST, 'index.html'), 'w', encoding='utf8').write(html)
    print(f'Diterbitkan versi {db["info_db"]["versi"]}: {len(masuk)} peraturan baru, total {len(db["peraturan"])}.')

if __name__ == '__main__':
    main()
