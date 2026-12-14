"""Pecah lampiran peraturan menjadi formulir siap pakai (PDF + gambar per halaman) untuk menu Formulir aplikasi.

Mengunduh PDF naskah resmi, mencari setiap "CONTOH FORMAT ..." di lampiran (pecah_lampiran.py), lalu menyimpan:
  lampiran/<slug>/NN.pdf, NN-p1.png, ...   dan   data/formulir/<id>.json (daftar formulir untuk terbitkan.py)

  python scripts/formulir.py --id 20          # PMK 81/2024 (Coretax)
  python scripts/formulir.py --id 20 --pdf naskah.pdf
"""
import argparse, json, os, re, shutil, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pecah_lampiran as PL

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB = os.path.join(ROOT, 'data', 'db_dasar.json'); KELUAR = os.path.join(ROOT, 'data', 'formulir')


def slug(p, jk):
    return re.sub(r'[^a-z0-9]+', '-', f"{jk.get(p['jenis_id'], 'per')}-{p['nomor']}-{p['tahun']}".lower()).strip('-')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--id', nargs='+', type=int, default=[20])
    ap.add_argument('--pdf')
    a = ap.parse_args()
    db = json.load(open(DB, encoding='utf8'))
    by = {p['id']: p for p in db['peraturan']}; jk = {j['id']: j['kode'] for j in db['jenis_peraturan']}
    os.makedirs(KELUAR, exist_ok=True); lap = []
    for pid in a.id:
        p = by.get(pid)
        if not p: print('! id tidak ada', pid); continue
        s = slug(p, jk); folder = os.path.join(ROOT, 'lampiran', s)
        print('•', pid, p.get('nomor_lengkap'), '→', folder)
        info = {'id': pid, 'peraturan': p.get('nomor_lengkap')}
        try:
            with tempfile.TemporaryDirectory() as td:
                pdf = a.pdf
                if not pdf:
                    import lengkapi, jdih
                    p['_kode'] = jk.get(p['jenis_id'])
                    url = lengkapi.url_pdf(p); info['pdf'] = url
                    if not url: raise ValueError('URL PDF tidak ditemukan')
                    r = jdih.ambil(url); r.raise_for_status()
                    if not r.content.startswith(b'%PDF'): raise ValueError('bukan PDF')
                    pdf = os.path.join(td, 'n.pdf'); open(pdf, 'wb').write(r.content)
                if os.path.isdir(folder): shutil.rmtree(folder)
                hasil = PL.pecah(pdf, folder, pid, f'lampiran/{s}/')
            for h in hasil: h['jenis'] = 'formulir'
            json.dump(hasil, open(os.path.join(KELUAR, f'{pid}.json'), 'w', encoding='utf8'), ensure_ascii=False, indent=0)
            info.update(ok=True, formulir=len(hasil), halaman=sum(h['gambar'] for h in hasil),
                        ukuran_kb=sum(h['ukuran'] for h in hasil) // 1024, contoh=[h['judul'][:120] for h in hasil[:30]])
            print(f'  ✓ {len(hasil)} formulir')
        except Exception as e:
            info.update(ok=False, galat=str(e)); print('  !', e)
        lap.append(info)
    json.dump(lap, open(os.path.join(KELUAR, '_laporan.json'), 'w', encoding='utf8'), ensure_ascii=False, indent=1)


if __name__ == '__main__':
    main()
