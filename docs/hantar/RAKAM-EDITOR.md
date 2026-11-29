# Rakam klip OpenPLC Editor (untuk pemilik, ±20 min)

Tujuan: satu klip 30 hingga 60 saat yang menunjukkan OpenPLC Editor di Windows memuat naik program tangki ke
runtime yang berjalan atas QNX dalam QEMU di laptop kau, dan nilai hidupnya bergerak. Klip ini masuk video demo.
Prototaip pendidikan, bukan untuk mengawal jentera sebenar.

**Bila:** selepas autopilot memberitahu "runtime atas QNX sudah RUNNING" (makmal QNX mesti hidup dahulu).
Sebelum itu, langkah 1 dan 2 boleh dibuat bila-bila masa.

## Langkah

1. **Pasang Editor.** Muat turun `OpenPLC.Editor_4.3.5` untuk Windows (`.exe`) daripada keluaran rasmi:
   https://github.com/Autonomy-Logic/openplc-editor/releases/tag/v4.3.5 — pasang seperti biasa.
   Kalau Editor menawarkan "Update" ke versi lebih baharu, **tolak**: runtime kita dipin, versi 4.3.5 sudah diuji.
2. **Ambil projek tangki.** Unzip `openplc-qnx-tank-editor.zip` dari FILE DROP ke `Documents\tank-st`.
   (Sumber yang sama dalam repo: `demo/tank/editor/tank-st/`.)
3. **Pastikan makmal QNX hidup.** Laptop menyala, WSL berjalan, dan notis terakhir autopilot berkata runtime atas
   QNX `RUNNING`. Kalau ragu, taip «qnx status» dan tunggu jawapan.
4. **Buka projek.** Editor → *Open Project* → pilih folder `Documents\tank-st`. Program `tank` terbuka.
   *Yang patut kau lihat:* senarai pembolehubah `level`, `stop_input`, `pump`, `alarm`.
5. **Mula rakam.** Tekan **Win + Alt + R** (Xbox Game Bar). Rakam tetingkap Editor sahaja; tutup notifikasi lain.
6. **Sambung ke runtime.** Butang *Runtime* / *Connect* → alamat `localhost`, port `18443`
   (port makmal yang dihantar ke runtime atas QNX). Terima amaran sijil (sijil runtime ditandatangani sendiri).
7. **Log masuk.** Editor meminta pengguna: kalau runtime baru dipasang, cipta pengguna pertama dengan nama dan kata
   laluan pilihan kau sendiri. Jeda rakaman (Win + Alt + R) semasa menaip kata laluan, sambung selepas itu.
8. **Muat naik dan mula.** Tekan *Build* kemudian *Upload* (atau *Transfer*). Tunggu "compiled" → tekan *Start*.
   *Yang patut kau lihat:* status bertukar ke `RUNNING`.
9. **Tunjuk nilai hidup.** Buka paparan *Debug* / nilai hidup: `level` naik dan turun antara 300 dan 800,
   `pump` hidup dan mati. Biar 15 saat dalam rakaman.
10. **Henti rakam dan hantar.** Tekan **Win + Alt + R** lagi. Fail ada dalam `Videos\Captures`. Salin ke FILE DROP
    dengan nama `openplc-qnx-editor-klip.mp4`, kemudian taip «qnx klip siap».

## Kalau tersangkut

- Editor kata "runtime not reachable": makmal belum hidup (langkah 3) atau runtime belum dipasang — beritahu
  autopilot, jangan cuba port lain.
- Editor menolak *Build* dengan "located variables have no producer": projek yang dibuka bukan `tank-st` dari zip.
- Tiada masa: langkau. Video akan memakai klip Editor yang autopilot rakam di mesin rumah (PRD §8, lalai).
