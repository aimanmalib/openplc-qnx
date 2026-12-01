# Nota pemilik: OpenPLC atas QNX 8.0 (10 soal jawab)

Untuk kau sahaja: supaya kau boleh menjawab juri, rakan atau penganjur dengan jujur tanpa membuka kod. Setiap jawapan
merujuk fail dalam repo. Teks borang (Inggeris) ada dalam `docs/hantar/HANTAR.md`.

## 1. Apa itu PLC?

PLC (*programmable logic controller*) ialah komputer kecil yang mengawal mesin di kilang: ia membaca sensor (contoh paras
air), menjalankan program, dan menghidupkan atau mematikan keluaran (contoh pam) berulang kali dalam satu kitaran tetap.
OpenPLC ialah PLC sumber terbuka; program ditulis dalam OpenPLC Editor dan dimuat naik ke "runtime".

## 2. Apa itu QNX, dan kenapa PLC di atasnya?

QNX ialah sistem pengendalian masa nyata (RTOS) milik BlackBerry, dipakai dalam kereta dan mesin industri. PLC perlu
menjalankan kitarannya tepat pada masanya walaupun bahagian lain sibuk atau rosak. OpenPLC v4 sudah ditulis untuk
penjadual masa nyata, jadi QNX ialah rumah yang sesuai. Kita **tidak** menerbitkan sebarang angka masa (lesen QNX dan
QEMU ialah emulator).

## 3. Apa sebenarnya yang diport?

OpenPLC Runtime v4 (teg `v4.3.2`) kini dibina dan berjalan atas QNX 8.0: teras PLC dan program pengguna dikompil di
sasaran QNX sendiri, pelayan REST, muat naik program, Modbus TCP dan WebSocket nyahpepijat semuanya berjalan di sana.
Perubahannya hanya 8 tampalan kecil (`patches/`), setiap satu dari ralat sebenar di QNX. Senarai ciri:
`results/status-port.md`.

## 4. Apa itu `/dev/openplc`?

Satu "fail peranti" QNX. Plugin `qnx_resmgr` ialah *resource manager* QNX yang memaparkan input dan output PLC sebagai
fail. Contoh: `cat /dev/openplc/status` memberi `RUNNING`; `echo 450 > /dev/openplc/iw/0` menetapkan paras tangki. Jadi
mana-mana program, walaupun skrip shell, boleh menjadi sensor. Ini ciri khas QNX yang juri bonus "QNX-specific" cari.

## 5. Bagaimana kita tahu ia benar-benar berjalan atas QNX?

Setiap log dalam `results/qnx/` bermula dengan `uname -a` sasaran QNX. Ujian OpenPLC sendiri di sasaran: hujung ke
hujung 21/21 langkah, ujian C++ 6/6, pytest 466 daripada 489 yang terpakai (setiap kegagalan ada sebab bertulis; 21
daripadanya gagal juga pada Linux huluan). Jadual dakwaan → fail → baris: `EVIDENCE.md`.

## 6. Apa yang AI buat dan apa yang kau buat?

Claude Code (ejen AI Anthropic) menulis tampalan, skrip, plugin, demo, codelab, dek dan teks borang melalui SSH ke QNX
di laptop kau, mengikut peraturan `qnx/qnx-agent-skills`. Ejen penyemak berasingan menyemak setiap potongan. Kau
memutuskan skop, menetapkan peraturan, memasang QNX di laptop, dan meluluskan setiap langkah awam (repo dibuka,
YouTube, Submit). Suara dalam video ialah suara AI yang diklon dari suara kau, dan video menyebutnya. **Jangan kata**
kau menyemak setiap baris kod.

## 7. Apa yang tidak berfungsi atau belum diuji?

- Diuji hanya atas QSTI dalam QEMU (x86_64), bukan papan sebenar atau Raspberry Pi.
- OPC UA, S7comm dan EtherCAT dimatikan.
- Selepas pelayan REST dibunuh dengan `kill -9`, muat naik program seterusnya boleh tersangkut sehingga
  `openplc-ctl restart` (isu terbuka, `docs/decisions/0015-…`).
- Tiada CI awam, kerana lesen QNX tidak membenarkan QNX di pelayan atau cloud.
- Ia prototaip pendidikan, bukan untuk mengawal mesin sebenar.

## 8. Apa lesennya?

Kod kita GPL-3.0-only (sama keluarga dengan OpenPLC); teks codelab juga CC BY 4.0 (`NOTICE.md`). Repo hanya memegang
tampalan dan skrip kita; kod OpenPLC diambil dari URL huluan semasa pemasangan. QNX dipakai di bawah lesen percuma
Non-Commercial atas nama kau: tiada fail QNX dalam repo dan tiada QNX di pelayan.

## 9. Untuk siapa projek ini?

Pelajar dan pensyarah yang mula belajar QNX dan automasi, terutamanya kursus QNX Everywhere di UKM (universiti pertama
ASEAN yang memasukkannya ke kurikulum, kursus dijangka bermula hujung 2026). Mereka boleh berlatih PLC tanpa perkakasan
mahal. Sebab itu ada codelab Bahasa Melayu.

## 10. Apa langkah seterusnya?

Sumbangan yang sudah disediakan tetapi **belum dibuka** (menunggu keputusan kau): tiga resipi `aports`, tampalan pyserial
dan psutil untuk QNX, dan satu pelajaran untuk `qnx/qnx-agent-skills`. Selepas itu, uji atas perkakasan yang QNX sokong.
Langkah kau sebelum tutup (16 Dis 03:00 MYT): dengar video sekali, muat naik ke YouTube (Public, Not made for kids),
buka repo, isi borang dari `HANTAR.md`, jawab soalan "Financial or Preferential Support" sendiri, dan tekan Submit hampir
tutup.
