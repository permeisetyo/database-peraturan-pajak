"""Ubah naskah yang ditempel dari halaman web (mis. salinan pengguna) menjadi data/pasal/<id>.json.

Bentuk masukan: baris judul pasal ("Pasal 1"), baris label sendiri ("(1)", "a.", "1.") yang diikuti teksnya
pada baris berikutnya. Tautan markdown [teks](url) dibuang, teksnya dipertahankan.
  python scripts/naskah_tempel.py <berkas.txt> "<nomor_lengkap>" [--sumber "..."]
"""
import json, os, re, sys, argparse
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

def bersih(t):
    t = re.sub(r'\[([^\]]+)\]\((?:https?://)[^)]*\)', r'\1', t)
    t = t.replace('\u00a0', ' ')
    t = re.sub(r'(?<=[a-z])I(?=[a-z\s.,])', 'l', t)          # OCR/ketik: "JenderaI" -> "Jenderal"
    t = re.sub(r'\bNomor\s*:\s*', 'Nomor ', t)
    for a, b in KETIK:
        t = re.sub(a, b, t)
    return re.sub(r'[ \t]+', ' ', t).strip()

KETIK = [(r'\bayal\b', 'ayat'), (r'\bdaiam\b', 'dalam'), (r'\bbe[ri]i?aku\b', 'berlaku'), (r'\bbedaku\b', 'berlaku'),
         (r'\bdinyalakan\b', 'dinyatakan'), (r'\bkepulusan\b', 'keputusan'), (r'\bmenenma\b', 'menerima'), (r'\blelah terjadi\b', 'telah terjadi'),
         (r'\bPelangganan\b', 'Pelanggaran'), (r'\bmulasi\b', 'mutasi'), (r'\balau\b', 'atau'), (r'\batasan penolakan\b', 'alasan penolakan'),
         (r'\bbenkut\b', 'berikut'), (r'\bdiberkan\b', 'diberikan'), (r'\bmembuai\b', 'membuat'), (r'\bKementenan\b', 'Kementerian'),
         (r'\bpenelitlan\b', 'penelitian'), (r'\bini ni\b', 'ini'), (r'(?<=Pajak) ni\b', ' ini'), (r'\bemai\b', 'email'), (r'\(2\}', '(2)'),
         (r'\bdan Peraturan Direktur Jenderal Pajak ini\.$', 'dari Peraturan Direktur Jenderal Pajak ini.'), (r'\bTala Cara\b', 'Tata Cara')]

LABEL = re.compile(r'^(\(\d+[a-z]?\)|[a-z]{1,2}\.|\d+\.)$')

def urai(teks):
    baris = [bersih(b) for b in teks.splitlines()]
    baris = [b for b in baris if b]
    pasal, cur, label, bab, ambil_bab = [], None, None, None, False
    for b in baris:
        if re.match(r'^BAB\s+[IVXLC]+$', b):
            bab, ambil_bab, cur = b, True, None; continue
        if ambil_bab and not b.startswith('Pasal'):
            bab = f'{bab} · {b.upper()}'; ambil_bab = False; continue
        ambil_bab = False
        m = re.match(r'^Pasal\s+(\d+[A-Z]?)$', b)
        if m:
            cur = {'bab': bab, 'nomor_pasal': m.group(1), 'urutan': len(pasal) + 1, 'isi': []}
            pasal.append(cur); label = None; continue
        if cur is None: continue
        if re.match(r'^(Ditetapkan di|Agar setiap orang mengetahuinya)', b):
            if b.startswith('Agar'): cur['isi'].append(b)
            cur = None; continue
        if LABEL.match(b): label = b; continue
        if label:
            jenis = 'ayat' if label.startswith('(') else ('huruf' if label[0].isalpha() else 'angka')
            lihat = cur.setdefault('_lihat', [])
            if jenis not in lihat: lihat.append(jenis)
            tingkat = lihat.index(jenis)
            cur['isi'].append('  ' * tingkat + f'{label} {b}'); label = None
        else:
            cur['isi'].append(b)
    for p in pasal: p['isi'] = '\n'.join(p['isi']); p.pop('_lihat', None)
    return pasal

def main():
    ap = argparse.ArgumentParser(); ap.add_argument('berkas'); ap.add_argument('nomor'); ap.add_argument('--sumber', default='salinan tempel')
    a = ap.parse_args()
    db = json.load(open(os.path.join(ROOT, 'data', 'db_dasar.json'), encoding='utf8'))
    p = next(x for x in db['peraturan'] if x['nomor_lengkap'] == a.nomor)
    ps = urai(open(a.berkas, encoding='utf8').read())
    for x in ps: x['peraturan_id'] = p['id']
    json.dump(ps, open(os.path.join(ROOT, 'data', 'pasal', f"{p['id']}.json"), 'w', encoding='utf8'), ensure_ascii=False, separators=(',', ':'))
    f = os.path.join(ROOT, 'data', 'teks_tambahan.json'); t = json.load(open(f, encoding='utf8'))
    t[str(p['id'])] = {'sumber': a.sumber, 'salinan': True}
    json.dump(t, open(f, 'w', encoding='utf8'), ensure_ascii=False, separators=(',', ':'))
    print(p['nomor_lengkap'], len(ps), 'pasal')
    for x in ps: print('--- Pasal', x['nomor_pasal']); print(x['isi'])

if __name__ == '__main__':
    main()
