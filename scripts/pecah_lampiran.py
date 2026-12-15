"""Pecah lampiran peraturan menjadi satu PDF per contoh formulir.

Mencari judul formulir per halaman (baris huruf kapital yang diawali "CONTOH FORMAT",
"CONTOH PERHITUNGAN" atau "CONTOH PENGHITUNGAN", boleh didahului nomor "3."), dan judul
kelompok seperti "C.4. CONTOH FORMAT DOKUMEN ...". Setiap formulir dimulai di halaman
judulnya dan berakhir sebelum judul formulir berikutnya.

Pemakaian:  python pecah_lampiran.py naskah.pdf folder_keluaran [peraturan_id]
Menulis folder_keluaran/NN.pdf dan folder_keluaran/lampiran.json
"""
import glob, json, os, re, subprocess, sys
from pypdf import PdfReader, PdfWriter

JUDUL = re.compile(r'^(?:((?:\d+|[A-Z]{1,4}|[IVXL]+)(?:\.\d+)*)\.\s+)?((?:CONTOH )?(?:FORMAT|BENTUK|FORMULIR)\b.*|CONTOH (?:PERHITUNGAN|PENGHITUNGAN|SURAT)\b.*)$')
STOP = re.compile(r'^(KEMENTERIAN|DIREKTORAT|KANTOR|KOP|NOMOR|SURAT KETERANGAN|\(|\[|YTH|PERIHAL|SIFAT|LAMPIRAN)')
KELOMPOK = re.compile(r'^([A-Z]\.\d+\.)\s+(CONTOH .*)$')

def ocr_atas(pdf, n):
    """Halaman hasil pindaian (tanpa lapisan teks): OCR bagian atas halaman saja, tempat judul formulir berada."""
    import shutil, tempfile
    if not shutil.which('tesseract'): return ''
    from PIL import Image
    with tempfile.TemporaryDirectory() as td:
        awal = os.path.join(td, 'h')
        subprocess.run(['pdftoppm', '-r', '150', '-gray', '-f', str(n), '-l', str(n), '-singlefile', '-png', pdf, awal], capture_output=True)
        if not os.path.exists(awal + '.png'): return ''
        im = Image.open(awal + '.png'); w, h = im.size
        im.crop((0, 0, w, int(h * .45))).save(awal + 'c.png')
        r = subprocess.run(['tesseract', awal + 'c.png', 'stdout', '-l', 'ind+eng', '--psm', '4'], capture_output=True, text=True)
        if r.returncode: r = subprocess.run(['tesseract', awal + 'c.png', 'stdout', '--psm', '4'], capture_output=True, text=True)
        return r.stdout

def teks_halaman(pdf, n):
    out = subprocess.run(['pdftotext', '-layout', '-f', str(n), '-l', str(n), pdf, '-'], capture_output=True, text=True).stdout
    if len(out.strip()) < 20: out = ocr_atas(pdf, n)
    return [re.sub(r'\s+', ' ', l).strip(' |_-—') for l in out.split('\n') if l.strip(' |_-—')]

def kapital(s):
    huruf = [c for c in s if c.isalpha()]
    return huruf and sum(c.isupper() for c in huruf) / len(huruf) > .9

def ambil_judul(baris, i):
    """Gabungkan judul yang terpotong ke beberapa baris (selama baris berikutnya huruf kapital)."""
    t = baris[i]
    for b in baris[i + 1:i + 14]:
        if not kapital(b) or JUDUL.match(b) or KELOMPOK.match(b) or re.match(r'^(\d+|[A-Z]{1,4})(\.\d+)*\.\s', b) or STOP.match(b): break
        t += ' ' + b
    return t

def baris_sebelum(bs, i): return bs[i - 1].strip().upper()

def cari(pdf, dari_awal=False):
    n = len(PdfReader(pdf).pages)
    mulai_lampiran = 1 if dari_awal else None; forms = []; kel = ''
    for h in range(1, n + 1):
        bs = teks_halaman(pdf, h)
        if mulai_lampiran is None:
            if any(re.match(r'^LAMPIRAN\b', b) for b in bs[:6]): mulai_lampiran = h
            else: continue
        for i, b in enumerate(bs[:30]):           # judul formulir selalu di bagian atas halaman
            m = KELOMPOK.match(b)
            # "C.4. CONTOH FORMAT DOKUMEN ..." adalah judul kelompok hanya bila di bawahnya ada judul formulir lain
            if m and any(JUDUL.match(x) and not KELOMPOK.match(x) for x in bs[i + 1:30]): kel = m.group(1).rstrip('.'); continue
            m = JUDUL.match(b)
            if m and re.fullmatch(r'(CONTOH )?(FORMAT|BENTUK|FORMULIR)( FORMULIR)?', m.group(2).strip()): continue   # judul bagian, bukan formulir
            if m and kapital(b) and not (i and baris_sebelum(bs, i) == 'PETUNJUK PENGISIAN'):
                judul = ambil_judul(bs, i)
                judul = JUDUL.match(judul).group(2)
                if forms and forms[-1]['hal_awal'] == h: break
                forms.append({'kelompok': kel, 'nomor': m.group(1), 'judul': judul, 'hal_awal': h}); break
    if not forms and not dari_awal and mulai_lampiran is None:
        return cari(pdf, True)   # berkas lampiran saja / hasil pindaian tanpa kata LAMPIRAN terbaca
    for i, f in enumerate(forms):
        f['hal_akhir'] = (forms[i + 1]['hal_awal'] - 1) if i + 1 < len(forms) else n
    return forms

def rapikan(j):
    j = re.sub(r'\s*/\s*', '/', j).strip(' .')
    return j[:1] + j[1:].lower().replace('surat ketetapan pajak', 'Surat Ketetapan Pajak').replace('surat tagihan pajak', 'Surat Tagihan Pajak') \
        .replace('pajak bumi dan bangunan', 'Pajak Bumi dan Bangunan').replace('surat pemberitahuan pajak terutang', 'Surat Pemberitahuan Pajak Terutang') \
        .replace('wajib pajak', 'Wajib Pajak').replace('direktur jenderal pajak', 'Direktur Jenderal Pajak')

def gambar(pdf, awal):
    """Render setiap halaman formulir menjadi PNG abu-abu 8 tingkat (±45 KB/halaman) untuk pratinjau di aplikasi:
    NN-p1.png, NN-p2.png, ... Pratinjau gambar dipakai karena WebView Android tidak bisa menampilkan PDF."""
    from PIL import Image
    subprocess.run(['pdftoppm', '-r', '110', '-gray', '-png', pdf, awal + '-tmp'], check=True)
    fs = sorted(glob.glob(awal + '-tmp-*.png'), key=lambda x: int(re.search(r'-(\d+)\.png$', x).group(1)))
    for k, fn in enumerate(fs, 1):
        Image.open(fn).convert('L').quantize(8).save(f'{awal}-p{k}.png', optimize=True); os.remove(fn)
    return len(fs)

def potong(pdf, rd, awal, akhir, keluar):
    """Salin halaman awal..akhir ke berkas baru. pypdf dulu; bila gagal (mis. gambar JBIG2 hasil pindaian), pakai qpdf
    atau pdfseparate+pdfunite dari poppler."""
    import shutil, tempfile
    try:
        w = PdfWriter()
        for h in range(awal, akhir + 1): w.add_page(rd.pages[h - 1])
        try: w.compress_identical_objects(remove_duplicates=True, remove_unreferenced=True)
        except Exception: pass
        with open(keluar, 'wb') as fh: w.write(fh)
        return
    except Exception as e:
        print('    pypdf gagal, pakai alat lain:', str(e)[:80])
    if shutil.which('qpdf'):
        subprocess.run(['qpdf', pdf, '--pages', pdf, f'{awal}-{akhir}', '--', keluar], check=True); return
    with tempfile.TemporaryDirectory() as td:
        subprocess.run(['pdfseparate', '-f', str(awal), '-l', str(akhir), pdf, os.path.join(td, 'h%d.pdf')], check=True)
        subprocess.run(['pdfunite'] + [os.path.join(td, f'h{h}.pdf') for h in range(awal, akhir + 1)] + [keluar], check=True)

def pecah(pdf, keluar, pid=None, awalan=''):
    os.makedirs(keluar, exist_ok=True)
    rd = PdfReader(pdf); hasil = []
    for i, f in enumerate(cari(pdf), 1):
        nama = f'{i:02d}.pdf'; p = os.path.join(keluar, nama)
        potong(pdf, rd, f['hal_awal'], f['hal_akhir'], p)
        n_img = gambar(p, os.path.join(keluar, nama[:-4]))
        hasil.append({'peraturan_id': pid, 'gambar': n_img, 'kelompok': f['kelompok'], 'nomor_form': f['nomor'], 'judul': rapikan(f['judul']),
                      'halaman': f"hlm. {f['hal_awal']}" + (f"–{f['hal_akhir']}" if f['hal_akhir'] > f['hal_awal'] else ''),
                      'file': awalan + nama, 'ukuran': os.path.getsize(p), 'url': None})
    json.dump(hasil, open(os.path.join(keluar, 'lampiran.json'), 'w', encoding='utf8'), ensure_ascii=False, indent=1)
    return hasil

if __name__ == '__main__':
    r = pecah(sys.argv[1], sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else None, sys.argv[4] if len(sys.argv) > 4 else '')
    print(f'{len(r)} formulir, total {sum(x["ukuran"] for x in r)//1024} KB')
