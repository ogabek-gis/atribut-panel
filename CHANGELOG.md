# O'zgarishlar tarixi

Format: [Keep a Changelog](https://keepachangelog.com/), versiyalar: [Semantic Versioning](https://semver.org/).

## [1.3.0] - 2026-12-17
### Tuzatildi
- Ctrl+Shift+V, Ctrl+F va Ctrl+1…9 QGIS'ning o'z yorliqlari bilan to'qnashib, ishlamay qolardi. Endi panel fokusda bo'lsa, ular panelga tegishli.
- 32 bitdan katta sonlarni (masalan, yangi OSM ID'lar) kiritib bo'lmasdi, juda katta sonlar esa aniqligini yo'qotardi.
- Butun son maydonida `1.7` jimgina `1` ga aylanardi; endi noto'g'ri qiymat deb ko'rsatiladi.
- Shablon yoki qo'yish faqat `sinf2` ni yozsa, `sinf1` eski holida qolib, mos kelmaydigan juftlik hosil bo'lardi.
- `01` kabi boshida nol bor kodlar `1` ga aylanib qolardi.
- Identifikator shablonida `{seq}` dan keyin maydon kelsa, xato chiqardi.
- Tahrirlash rejimi o'chirilganda, kutilayotgan qiymat uni qayta yoqib yuborardi.
- Qatlamda `--5` kabi matn bo'lsa, panel ochilmasdi.
- Yopiq guruh ichidagi maydonlar guruh sarlavhasi ustiga chiqib qolardi.
- Plagin o'chirilayotganda yozilib ulgurmagan qiymat yo'qolardi.
### O'zgardi
- `config.json` dagi xato endi panelda ko'rsatiladi (avval faqat jurnalga yozilardi).
- Daraxtdagi obyekt nomlari va saqlash tugmasi tahrirdan keyin darhol yangilanadi.
- Ro'yxat, JSON va BLOB maydonlari faqat o'qiladi.
- Sana turidagi `auto_now` maydoniga sana yoziladi.
### Qo'shildi
- Avtomatik testlar, GitHub Actions (QGIS 3.22–3.44) va teg bo'yicha ZIP reliz.
- GPL-2.0-or-later litsenziyasi.

## [1.2.0] - 2026-12-08
### O'zgardi
- Interfeys QGIS standartiga keltirildi: asboblar paneli, qatlam va obyektlar daraxti (ArcGIS Pro kabi), panel ichidagi xabarlar satri (QgsMessageBar).
- Bir nechta obyekt tahrirlanayotganda QGIS'ning standart holat belgisi (QgsMultiEditToolButton) ishlatiladi.
- Faqat o'qiladigan maydonlar odatdagidek o'chirilgan (kulrang) ko'rinadi.
- Ranglar QGIS mavzusidan olinadi, qorong'i mavzu ham qo'llab-quvvatlanadi.
### Olib tashlandi
- Qo'lda berilgan ranglar, rangli belgilar va maxsus belgilar.
- Maydonlardagi tozalash tugmalari.

## [1.1.0] - 2026-12-08
### Qo'shildi
- Avtomatik yozish (standart holatda yoqilgan): o'zgarishlar «Qo'llash»siz obyektga yoziladi.
- Qatlam saqlanayotganda, yozilib ulgurmagan qiymatlar avval obyektga yoziladi (beforeCommitChanges).
### O'zgardi
- Tanlov o'zgarganda so'rov oynasi chiqmaydi, o'zgarishlar jimgina yoziladi.
- Takrorlangan qiymat haqidagi ogohlantirish oynada emas, xabarlar satrida chiqadi.
- Yozish paytida kursor joyidan siljimaydi.

## [1.0.0] - 2026-12-08
### Qo'shildi
- O'ng tomondagi atribut paneli: bitta va bir nechta obyektni tahrirlash.
- Kod va nom juftligi uchun ro'yxatlar (sinf1, sinf2, zona), bog'liq ro'yxatlar.
- Shablonlar (Ctrl+1…9), atributlarni nusxalash va qo'yish.
- Maydon va perimetrni geometriyadan hisoblash, lu_id generatori.
- Takrorlanmaslik nazorati, updated_at ni avtomatik yangilash, Undo qo'llab-quvvatlashi.
- JSON sozlamalar profillari.
