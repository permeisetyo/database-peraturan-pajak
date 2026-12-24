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


UNIT_PMK = ['03', '010', '04', '02', '05', '06', '01', '07', '08', '09', '011']

def slug_jdih(p):
    """Kemungkinan alamat /dok/<slug> JDIH Kemenkeu: Peraturan Dirjen (per-12pj2026, per-01-pj-2022) dan PMK lama
    berunit (114-pmk-03-2022). Untuk PMK yang unitnya tidak tercatat, beberapa unit yang lazim dicoba."""
    nl = (p.get('nomor_lengkap') or '').strip()
    m = re.match(r'^0*(\d+)/PMK\.(\d+)/(\d{4})$', nl, re.I)
    if m: return [f'{int(m.group(1))}-pmk-{m.group(2)}-{m.group(3)}']
    m = re.match(r'^PMK\s+0*(\d+)\s+Tahun\s+(\d{4})$', nl, re.I)
    if m and int(m.group(2)) <= 2022:   # sejak 2023 PMK tidak lagi memakai kode unit
        return [f'{int(m.group(1))}-pmk-{u}-{m.group(2)}' for u in UNIT_PMK]
    m = re.match(r'^PER[- ]?0*(\d+)/([A-Z.]+)/(\d{4})$', nl, re.I)
    if not m: return []
    n, u, y = int(m.group(1)), m.group(2).lower().replace('.', ''), m.group(3)
    out = [f'per-{n}{u}{y}', f'per-{n}-{u}-{y}', f'per-{n:02d}-{u}-{y}', f'per-{n:02d}{u}{y}']
    return list(dict.fromkeys(out))

def fulltext_jdih(p):
    """PMK lama (s.d. 2020) di JDIH Kemenkeu sering hanya tersedia di alamat 'fulltext',
    mis. api/download/fulltext/2017/107~PMK.03~2017Per.pdf. Unit dicoba bila tidak tercatat."""
    nl = (p.get('nomor_lengkap') or '').strip()
    m = re.match(r'^0*(\d+)/PMK\.(\d+)/(\d{4})$', nl, re.I) or re.match(r'^PMK\s+0*(\d+)\s+Tahun\s+(\d{4})$', nl, re.I)
    if not m: return []
    n = int(m.group(1)); y = m.group(m.lastindex)
    if int(y) > 2020: return []
    units = [m.group(2)] if m.lastindex == 3 else UNIT_PMK
    out = []
    for u in units:
        for akhir in ('Per.pdf', '.pdf'):
            out.append(f'https://jdih.kemenkeu.go.id/api/download/fulltext/{y}/{n}~PMK.{u}~{y}{akhir}')
    return out

def lampiran_djp(p):
    """Berkas lampiran PMK yang disimpan terpisah di pajak.go.id, mis. 'Lampiran 226PMK032021.pdf' atau
    'Lampiran PMK03PMK032022.pdf'. Hanya ditebak untuk PMK berunit 03/010 (bidang pajak)."""
    nl = (p.get('nomor_lengkap') or '').strip()
    m = re.match(r'^0*(\d+)/PMK\.(\d+)/(\d{4})$', nl, re.I) or re.match(r'^PMK\s+0*(\d+)\s+Tahun\s+(\d{4})$', nl, re.I)
    if not m: return []
    n = int(m.group(1)); y = m.group(m.lastindex)
    units = [m.group(2)] if m.lastindex == 3 else ['03', '010']
    out = []
    for u in units:
        for nama in (f'Lampiran {n}PMK{u}{y}.pdf', f'Lampiran PMK{n}PMK{u}{y}.pdf', f'Lampiran PMK{n:02d}PMK{u}{y}.pdf'):
            out.append('https://www.pajak.go.id/sites/default/files/' + nama)
    return list(dict.fromkeys(out))

def slug(p, jk):
    return re.sub(r'[^a-z0-9]+', '-', f"{jk.get(p['jenis_id'], 'per')}-{p['nomor']}-{p['tahun']}".lower()).strip('-')


# Tautan resmi yang ditemukan manual untuk peraturan yang tautan di database-nya sudah mati.
SUMBER_MANUAL = {
    3045: ['https://www.pajak.go.id/sites/default/files/LAMPIRAN%20PMK%2015%20TAHUN%202025.pdf',        # PMK 15/2025 Pemeriksaan Pajak: lampiran hlm. 52-204
           'https://jdih.kemenkeu.go.id/download/20fcc3b3-4425-4664-816c-e5dae731d52a/2025pmkeuangan015.pdf'],  # cadangan: naskah lengkap
    1804: ['https://www.pajak.go.id/sites/default/files/Lampiran_PER1PJ2024.pdf',            # PER-1/PJ/2024: lampiran saja
           'https://jdih.kemenkeu.go.id/api/download/5903a779-ab98-4695-8f36-6aa7d5151fdf/PER1PJ2024.pdf'],  # cadangan: naskah lengkap
    1864: ['https://pajak.go.id/sites/default/files/Lampiran_PER_10_PJ_2024.pdf'],                       # PER-10/PJ/2024: lampiran saja
    2446: ['https://www.pajak.go.id/sites/default/files/lampiran/PER06PJ2024.pdf'],                      # PER-6/PJ/2024: naskah + lampiran
    4044: ['https://jdih.kemenkeu.go.id/api/download/04d5ab92-ea05-4a1c-8fae-29cf98ef4477/2023pmkeuangan080.pdf'],  # PMK 80/2023
    3667: ['https://jdih.kemenkeu.go.id/api/download/ca01c2bc-8e46-4509-a7a5-a5ca13f84599/2025pmkeuangan037.pdf'],  # PMK 37/2025
    3270: ['https://jdih.kemenkeu.go.id/api/download/c3a1e914-b4c4-4cd2-84c0-bc3414336e2a/192~PMK.03~2018Per.pdf'],  # PMK 192/2018
    2640: ['https://jdih.kemenkeu.go.id/api/download/fulltext/2017/107~PMK.03~2017Per.pdf'],             # PMK 107/2017
    2113: ['https://jdih.kemenkeu.go.id/api/download/24202f43-6418-4c17-a8b2-f97092774bc6/PER-21_PJ_2025.pdf'],  # PER-21/PJ/2025
    2356: ['https://jdih.kemenkeu.go.id/api/download/d1ac538e-2d45-4a56-b8e0-3f98aba5056b/PER 4 2025 BT.pdf'],  # PER-4/PJ/2025 (alamat /download/ lama sudah 404)
    2183: ['https://www.pajak.go.id/sites/default/files/2021-06/PER26PJ2020.pdf',                        # PER-26/PJ/2020: naskah
           'https://pajak.go.id/sites/default/files/lampiran/Lampiran%20Peraturan%20Direktur%20Jenderal%20Pajak%20Nomor%20_%20PER-26_PJ_2020.pdf'],  # + lampiran
    2846: ['https://jdih.kemenkeu.go.id/api/download/fulltext/2019/128~PMK.010~2019Per.pdf'],            # PMK 128/2019
    3820: ['https://jdih.kemenkeu.go.id/api/download/4bb47206-0084-4f49-b241-a60f920e55ca/54~PMK.03~2021Per.pdf'],  # PMK 54/2021
}


def _pdf_dari(isi):
    """Ambil PDF dari isi unduhan: PDF biasa (boleh ada data sebelum %PDF-), atau ZIP berisi satu/lebih PDF
    (digabung sesuai urutan nama). None bila tidak ada PDF."""
    import io, zipfile
    from pypdf import PdfReader, PdfWriter
    if not isi: return None
    k = isi[:1024].find(b'%PDF-')
    if k >= 0: return isi[k:]
    if isi[:2] == b'PK':
        try:
            z = zipfile.ZipFile(io.BytesIO(isi))
            nama = sorted(n for n in z.namelist() if n.lower().endswith('.pdf'))
            if not nama: return None
            if len(nama) == 1: return z.read(nama[0])
            w = PdfWriter()
            for n in nama:
                for hal in PdfReader(io.BytesIO(z.read(n))).pages: w.add_page(hal)
            out = io.BytesIO(); w.write(out); return out.getvalue()
        except Exception as e:
            print('    ZIP tidak terbaca', str(e)[:100]); return None
    return None

def _unduh(url):
    """Unduh satu PDF dengan sesi yang cocok untuk situsnya; None bila gagal atau bukan PDF."""
    import djp, jdih, bpk
    from urllib.parse import quote
    url = quote(url, safe=':/?&=%~#+,;@!$\'()*')   # alamat dengan spasi (mis. "PER 4 2025 BT.pdf")
    mod = djp if 'pajak.go.id' in url else bpk if 'bpk.go.id' in url else jdih
    import time
    for k in range(3):   # pajak.go.id kadang memutus koneksi dari server GitHub: coba lagi sebentar kemudian
        try:
            r = mod.ambil(url)
            if r.status_code == 200:
                pdf = _pdf_dari(r.content)
                if pdf: return pdf
                print('    bukan PDF:', url, r.headers.get('content-type'), len(r.content), 'bita, awal', r.content[:40])
                return None
            print('    status', r.status_code, url)
            if r.status_code in (403, 404): return None
        except Exception as e:
            print('    gagal', url, str(e)[:120])
        time.sleep(4 * (k + 1))
    return None


def cari_pdf(p, td):
    """Cari naskah + lampiran resmi berurutan: halaman pajak.go.id (naskah dan berkas lampirannya), file_pdf di database,
    JDIH Kemenkeu, lalu JDIH BPK. Semua berkas dari satu sumber digabung menjadi satu PDF."""
    from pypdf import PdfReader, PdfWriter
    import djp, jdih, bpk
    coba = []
    nama = [str(p['id']), re.sub(r'[^a-z0-9]+', '-', str(p.get('nomor_lengkap') or '').lower()).strip('-')]
    lokal = next((os.path.join(ROOT, 'naskah', n + '.pdf') for n in nama if os.path.exists(os.path.join(ROOT, 'naskah', n + '.pdf'))), '')
    if lokal:   # PDF yang diunggah manual: naskah/<id>.pdf atau naskah/<nomor>.pdf, mis. naskah/se-1-pj-2024.pdf
        print('    sumber: naskah/ (unggahan manual)'); return lokal, 'naskah/' + os.path.basename(lokal), ['unggahan manual']
    def kandidat():
        for u in SUMBER_MANUAL.get(p['id'], []): yield 'tautan manual', [u]
        u = p.get('url_sumber') or ''
        if 'pajak.go.id' in u and '/peraturan/' in u:
            import time
            for k in range(3):
                try:
                    m = djp.baca(u) or {}
                    us = [x for x in [m.get('pdf')] + [l.get('url') for l in m.get('lampiran_url') or []] if x]
                    if us: yield 'pajak.go.id', us
                    break
                except Exception as e:
                    print('    halaman pajak.go.id gagal', str(e)[:120]); time.sleep(5 * (k + 1))
        if p.get('file_pdf'): yield 'file_pdf', [p['file_pdf']]
        try:
            m = jdih.baca(p['_kode'], p['nomor'], p['tahun']) if p.get('_kode') else None
            if m and m.get('pdf'): yield 'JDIH Kemenkeu', [m['pdf']]
            else:
                # Peraturan Dirjen di JDIH Kemenkeu memakai alamat seperti /dok/per-12pj2026 atau /dok/per-25-pj-2020
                for sl in slug_jdih(p):
                    try: m = jdih.baca_slug(sl)
                    except Exception: m = None
                    if m and m.get('pdf'):
                        yield f'JDIH Kemenkeu ({sl})', [m['pdf']]; break
        except Exception as e: print('    JDIH Kemenkeu gagal', e)
        for u in fulltext_jdih(p):
            yield 'JDIH Kemenkeu (fulltext)', [u]
        for u in lampiran_djp(p):
            yield 'lampiran pajak.go.id', [u]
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
    ap.add_argument('--id', nargs='+', default=['20'])   # ID angka atau nomor, mis. SE-1/PJ/2024
    ap.add_argument('--pdf')
    a = ap.parse_args()
    db = json.load(open(DB, encoding='utf8'))
    by = {p['id']: p for p in db['peraturan']}; jk = {j['id']: j['kode'] for j in db['jenis_peraturan']}
    os.makedirs(KELUAR, exist_ok=True); lap = []
    nk = lambda k: re.sub(r'[^a-z0-9]', '', str(k).lower())
    bykode = {nk(p.get('nomor_lengkap')): p['id'] for p in db['peraturan']}
    for x in a.id:
        pid = int(x) if str(x).isdigit() else bykode.get(nk(x))
        p = by.get(pid)
        if not p: print('! peraturan tidak ditemukan', x); continue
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
                tp = None
                try: tp = ' '.join((x.get('isi') or '') for x in json.load(open(os.path.join(ROOT, 'data', 'pasal', f'{pid}.json'), encoding='utf8')))
                except Exception: pass
                hasil = PL.pecah(pdf, folder, pid, f'lampiran/{s}/', tp)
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
