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


def _unduh(url):
    """Unduh satu PDF dengan sesi yang cocok untuk situsnya; None bila gagal atau bukan PDF."""
    import djp, jdih, bpk
    mod = djp if 'pajak.go.id' in url else bpk if 'bpk.go.id' in url else jdih
    try:
        r = mod.ambil(url)
        if r.status_code == 200 and r.content[:5] == b'%PDF-': return r.content
    except Exception as e:
        print('    gagal', url, e)
    return None


def cari_pdf(p, td):
    """Cari naskah + lampiran resmi berurutan: halaman pajak.go.id (naskah dan berkas lampirannya), file_pdf di database,
    JDIH Kemenkeu, lalu JDIH BPK. Semua berkas dari satu sumber digabung menjadi satu PDF."""
    from pypdf import PdfReader, PdfWriter
    import djp, jdih, bpk
    coba = []
    lokal = os.path.join(ROOT, 'naskah', f"{p['id']}.pdf")   # PDF yang diunggah manual: naskah/<id>.pdf
    if os.path.exists(lokal):
        print('    sumber: naskah/ (unggahan manual)'); return lokal, 'naskah/' + os.path.basename(lokal), ['unggahan manual']
    def kandidat():
        u = p.get('url_sumber') or ''
        if 'pajak.go.id' in u and '/peraturan/' in u:
            try:
                m = djp.baca(u) or {}
                us = [x for x in [m.get('pdf')] + [l.get('url') for l in m.get('lampiran_url') or []] if x]
                if us: yield 'pajak.go.id', us
            except Exception as e: print('    halaman pajak.go.id gagal', e)
        if p.get('file_pdf'): yield 'file_pdf', [p['file_pdf']]
        try:
            m = jdih.baca(p['_kode'], p['nomor'], p['tahun']) if p.get('_kode') else None
            if m and m.get('pdf'): yield 'JDIH Kemenkeu', [m['pdf']]
        except Exception as e: print('    JDIH Kemenkeu gagal', e)
        try:
            u = bpk.cari_pdf(p.get('_kode'), p.get('nomor'), p.get('tahun'))
            if u: yield 'JDIH BPK', [u]
        except Exception as e: print('    JDIH BPK gagal', e)
    for nama, urls in kandidat():
        isi = [c for c in (_unduh(u) for u in urls) if c]
        coba.append(f"{nama}: {len(isi)}/{len(urls)} berkas")
        if not isi: continue
        out = os.path.join(td, 'gabung.pdf')
        if len(isi) == 1: open(out, 'wb').write(isi[0])
        else:
            w = PdfWriter()
            for k, c in enumerate(isi):
                fn = os.path.join(td, f'b{k}.pdf'); open(fn, 'wb').write(c)
                for pg in PdfReader(fn).pages: w.add_page(pg)
            w.write(out)
        print(f'    sumber: {nama} ({len(isi)} berkas)')
        return out, urls[0], coba
    return None, None, coba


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
                    p['_kode'] = jk.get(p['jenis_id'])
                    pdf, info['pdf'], info['coba'] = cari_pdf(p, td)
                    if not pdf: raise ValueError('PDF tidak ditemukan di pajak.go.id, JDIH Kemenkeu, maupun JDIH BPK')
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
