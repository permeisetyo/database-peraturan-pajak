"""Cek harian peraturan baru di JDIH Kemenkeu.

Cara kerja: nomor peraturan berurutan per tahun, jadi skrip menebak alamat berikutnya
(/dok/pmk-<n+1>-tahun-<tahun>, dst.) sampai beberapa nomor berturut-turut tidak ada.
Nomor yang terlewat (terbit belakangan) dicatat sebagai "lubang" dan dicek ulang selama 90 hari.
Peraturan yang relevan (pajak, bea masuk) diunduh PDF-nya, dipecah per pasal, dan ditaruh
di inbox/<kode>/ dengan status "tinjau". Anda memeriksa dan menyetujuinya; terbitkan.py
yang memasukkannya ke database.

Pemakaian:
  python scripts/cek_harian.py                      # cek rutin
  python scripts/cek_harian.py --inisialisasi       # pertama kali: catat nomor terakhir tanpa mengisi inbox
  python scripts/cek_harian.py --kode "PMK 71 TAHUN 2026"   # ambil satu peraturan tertentu
"""
import argparse, datetime as dt, json, os, re, shutil, subprocess, sys, tempfile
sys.path.insert(0, os.path.dirname(__file__))
import jdih, topik, notifikasi
from pecah_pasal import pecah
import pecah_lampiran, naskah_meta

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATUS = os.path.join(ROOT, 'data', 'status_cek.json')
DB = os.path.join(ROOT, 'data', 'db_dasar.json')
INBOX = os.path.join(ROOT, 'inbox'); CACHE = os.path.join(ROOT, '.cache')
JENIS = ['PMK', 'PP', 'UU']          # yang dipantau di JDIH Kemenkeu
CELAH = 6                            # berhenti setelah 6 nomor berturut-turut tidak ada
LUBANG_HARI = 90
REPO_URL = os.getenv('GITHUB_SERVER_URL', 'https://github.com') + '/' + os.getenv('GITHUB_REPOSITORY', '<repo>')

def muat(p, d):
    try: return json.load(open(p, encoding='utf8'))
    except FileNotFoundError: return d
def simpan(p, d):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    json.dump(d, open(p, 'w', encoding='utf8'), ensure_ascii=False, indent=1)

def sudah_ada(db, kode, nomor, tahun):
    j = {x['id']: x['kode'] for x in db['jenis_peraturan']}
    return any(j.get(p['jenis_id']) == kode and str(p.get('nomor')) == str(nomor) and p.get('tahun') == tahun for p in db['peraturan'])

def slug(kode, nomor, tahun): return re.sub(r'[^a-z0-9]+', '-', f'{kode}-{nomor}-{tahun}'.lower()).strip('-')

def proses(meta, db, catatan, lampiran=True):
    """Unduh PDF, pecah per pasal, tulis ke inbox. Kembalikan ringkasan satu baris."""
    s = slug(meta['jenis_kode'], meta['nomor'], meta['tahun']); folder = os.path.join(INBOX, s)
    if os.path.exists(os.path.join(folder, 'meta.json')): return None
    teks_cari = ' '.join(filter(None, [meta.get('judul'), meta.get('Subyek'), meta.get('Bidang')]))
    meta['topik_usulan'] = topik.usul(teks_cari); meta['topik'] = list(meta['topik_usulan'])
    meta['status'] = 'tinjau'; meta['diambil'] = dt.date.today().isoformat(); meta['pasal_terbaca'] = 0; meta['catatan_cek'] = []
    os.makedirs(folder, exist_ok=True)
    if not meta.get('judul'):
        meta['catatan_cek'].append('Metadata tidak terbaca dari halaman JDIH; HTML disimpan di artefak .cache untuk diperiksa.')
        os.makedirs(CACHE, exist_ok=True); open(os.path.join(CACHE, s + '.html'), 'w', encoding='utf8').write(meta.get('_html', ''))
    if meta.get('pdf'):
        try:
            r = jdih.ambil(meta['pdf']); r.raise_for_status()
            with tempfile.TemporaryDirectory() as td:
                pdf = os.path.join(td, 'n.pdf'); open(pdf, 'wb').write(r.content)
                txt = subprocess.run(['pdftotext', '-layout', pdf, '-'], capture_output=True, text=True, check=True).stdout
                hal = subprocess.run(['pdfinfo', pdf], capture_output=True, text=True).stdout
                try:
                    lp = pecah_lampiran.pecah(pdf, os.path.join(folder, 'lampiran')) if lampiran else []
                    meta['formulir_terbaca'] = len(lp)
                    if not lp: shutil.rmtree(os.path.join(folder, 'lampiran'), ignore_errors=True)
                except Exception as e:
                    meta['catatan_cek'].append(f'Pemecah lampiran gagal: {e}')
                m = re.search(r'Pages:\s+(\d+)', hal); meta['halaman'] = int(m.group(1)) if m else None
                try:  # tanggal & nomor BN dari naskah, bila halaman JDIH tidak memuatnya (stempel elektronik dibaca dengan OCR)
                    nm = naskah_meta.baca(pdf)
                    for k in ('tgl_ditetapkan', 'tgl_diundangkan', 'tgl_berlaku', 'ket_berlaku', 'dimuat'):
                        if nm.get(k) and not meta.get(k): meta[k] = nm[k]
                    if nm.get('_ocr'): meta['catatan_cek'].append('Tanggal pengundangan/nomor BN dibaca dengan OCR; cocokkan dengan naskah.')
                except Exception as e:
                    meta['catatan_cek'].append(f'Tanggal dari naskah tidak terbaca: {e}')
                if not meta.get('tgl_diundangkan'):
                    meta['catatan_cek'].append('Tanggal diundangkan belum terbaca; isi manual di meta.json sebelum disetujui.')
            if len(txt.strip()) < 200:
                meta['catatan_cek'].append('PDF tidak berisi teks (hasil pindai). Perlu OCR sebelum dipecah per pasal.')
            else:
                try:
                    ps = pecah(txt); simpan(os.path.join(folder, 'pasal.json'), ps); meta['pasal_terbaca'] = len(ps)
                except SystemExit as e:
                    meta['catatan_cek'].append(f'Pemecah pasal gagal: {e}')
        except Exception as e:
            meta['catatan_cek'].append(f'Gagal mengunduh/membaca PDF: {e}')
    else:
        meta['catatan_cek'].append('Tautan PDF tidak ditemukan di halaman JDIH.')
    meta.pop('_html', None); simpan(os.path.join(folder, 'meta.json'), meta)
    rel = '; '.join(f"{x['jenis_relasi'].lower().replace('_', ' ')} {'←' if x['arah'] == 'masuk' else '→'} {x['kode']}" for x in meta['relasi']) or 'tidak terdeteksi'
    nama_t = {t['id']: t['nama'] for t in db['topik']}
    return (f"• {meta['kode']} — {meta.get('judul') or '(judul tidak terbaca)'}\n"
            f"  Topik usulan: {', '.join(nama_t.get(t, str(t)) for t in meta['topik']) or '—'} · Pasal terbaca: {meta['pasal_terbaca']} · Formulir: {meta.get('formulir_terbaca', 0)}\n"
            f"  Relasi: {rel}\n  {meta['url_sumber']}" + ''.join(f'\n  ⚠ {c}' for c in meta['catatan_cek']))

def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--inisialisasi', action='store_true'); ap.add_argument('--kode', default='')
    a = ap.parse_args()
    db = muat(DB, None); st = muat(STATUS, {'terakhir': {}, 'lubang': [], 'riwayat': []})
    hari = dt.date.today(); baru, lain, catat = [], 0, []
    if a.kode.strip():
        # Satu atau banyak kode, dipisah koma / titik koma / baris baru.
        # Format yang diterima: "PMK 71 TAHUN 2026", "PMK 71/2026", "PP 55 2022".
        kosong = []
        for k in [x for x in re.split(r'[,;\n]+', a.kode) if x.strip()]:
            m = re.match(r'^\s*([A-Z]+)\s*(?:NOMOR\s*)?(\d+)\s*(?:TAHUN|/|\s)\s*(\d{4})\s*$', k.upper())
            if not m: print(f'Lewati, format tidak dikenali: {k.strip()}'); continue
            jk, no, th = m.group(1), int(m.group(2)), int(m.group(3))
            if sudah_ada(db, jk, no, th): print(f'Sudah ada di database: {jk} {no}/{th}'); continue
            meta = jdih.baca(jk, no, th)
            if not meta: kosong.append(f'{jk} {no}/{th}'); continue
            r = proses(meta, db, catat); baru += [r] if r else []
        if kosong: catat.append('Tidak ditemukan di JDIH Kemenkeu: ' + ', '.join(kosong))
    else:
        tahun_list = [hari.year] + ([hari.year - 1] if hari.month == 1 else [])
        # 1) cek ulang lubang
        sisa = []
        for l in st['lubang']:
            if (hari - dt.date.fromisoformat(l['sejak'])).days > LUBANG_HARI: continue
            meta = jdih.baca(l['kode'], l['nomor'], l['tahun'])
            if not meta: sisa.append(l); continue
            if topik.relevan(' '.join(filter(None, [meta.get('judul'), meta.get('Subyek')]))) and not sudah_ada(db, l['kode'], l['nomor'], l['tahun']):
                r = proses(meta, db, catat); baru += [r] if r else []
            else: lain += 1
        st['lubang'] = sisa
        # 2) maju dari nomor terakhir
        for kode in JENIS:
            for th in tahun_list:
                n = st['terakhir'].setdefault(kode, {}).get(str(th), 0); miss = []; i = n
                while len(miss) < CELAH:
                    i += 1
                    meta = jdih.baca(kode, i, th)
                    if not meta: miss.append(i); continue
                    for x in miss: st['lubang'].append({'kode': kode, 'nomor': x, 'tahun': th, 'sejak': hari.isoformat()})
                    miss = []; st['terakhir'][kode][str(th)] = i
                    if a.inisialisasi: continue
                    if topik.relevan(' '.join(filter(None, [meta.get('judul'), meta.get('Subyek')]))) and not sudah_ada(db, kode, i, th):
                        r = proses(meta, db, catat); baru += [r] if r else []
                    else: lain += 1
    st['riwayat'] = ([{'tanggal': hari.isoformat(), 'baru': len(baru), 'tidak_relevan': lain}] + st.get('riwayat', []))[:60]
    simpan(STATUS, st)
    if a.inisialisasi:
        print('Inisialisasi selesai:', json.dumps(st['terakhir'])); notifikasi.kirim('Database Peraturan Pajak: pemantauan aktif', 'Nomor terakhir yang tercatat: ' + json.dumps(st['terakhir']) + '\nMulai besok, peraturan baru di atas nomor ini akan dilaporkan.')
        return
    tambahan = ''.join(f'\n\n{c}' for c in catat if isinstance(c, str))
    if baru:
        notifikasi.kirim(f'{len(baru)} peraturan baru siap ditinjau', '\n\n'.join(baru) + f'\n\nTinjau di {REPO_URL}/tree/main/inbox lalu ubah "status": "setuju" di meta.json.' + tambahan)
    elif tambahan:
        notifikasi.kirim('Pengambilan peraturan: tidak ada yang baru', tambahan.strip())
    print(f'Selesai. Baru relevan: {len(baru)}, tidak relevan: {lain}')

if __name__ == '__main__':
    main()
