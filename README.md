# Atribut Paneli — QGIS plagini

[![Testlar](https://github.com/ogabek-gis/atribut-panel/actions/workflows/tests.yml/badge.svg)](https://github.com/ogabek-gis/atribut-panel/actions/workflows/tests.yml)
[![Litsenziya: GPL v2+](https://img.shields.io/badge/litsenziya-GPL--2.0--or--later-blue.svg)](LICENSE)

> **English:** a QGIS dock panel for fast attribute editing, modelled on the ArcGIS Pro *Attributes* pane. Edit one or many selected features at once, with linked code/name classifiers, presets, copy/paste, area and perimeter calculation and ID generation. The interface is in Uzbek.

ArcGIS Pro'dagi **Attributes** paneliga o'xshaydi: xaritada obyekt tanlaysiz, uning atributlari o'ng paneldagi formada chiqadi va o'sha joyning o'zida tahrirlanadi.

![Atribut paneli: land_use qatlamidagi kanal tahrirlanmoqda](docs/panel.png)

## O'rnatish

1. [Releases](https://github.com/ogabek-gis/atribut-panel/releases/latest) sahifasidan `atribut_panel.zip` faylini yuklab oling.
2. QGIS → **Plugins → Manage and Install Plugins… → Install from ZIP**
3. Yuklangan faylni tanlab **Install Plugin** tugmasini bosing.
4. Panel o'ng tomonda paydo bo'ladi. Yopsangiz, asboblar panelidagi belgi yoki **Vector → Atribut Paneli** orqali qayta ochiladi.

QGIS 3.22 yoki undan yangi 3.x versiyasi kerak. QGIS 4 (Qt6) hozircha qo'llab-quvvatlanmaydi.

## Imkoniyatlari

| | |
|---|---|
| **Bitta obyekt** | Tanlangan obyektning barcha maydonlari guruhlarga bo'lingan formada chiqadi |
| **Bir nechta obyekt** | Obyektlarda farq qiladigan qiymatlar «Turli qiymatlar» deb ko'rsatiladi. Faqat siz o'zgartirgan maydonlar hammasiga yoziladi |
| **Navigatsiya** | Daraxtda qatlam nomini bossangiz, hamma tanlangan obyekt birga tahrirlanadi; obyektni bossangiz, faqat o'sha. Alt+← / Alt+→ bilan obyektlar orasida yurasiz |
| **Tasnif ro'yxatlari** | `sinf1_kod`+`sinf1`, `sinf2_kod`+`sinf2`, `zona_kod`+`zona` bitta ro'yxatda turadi («42 - Kanallar»). Tanlasangiz, kod ham nom ham birga yoziladi |
| **Bog'liq ro'yxatlar** | `sinf1` tanlansa, `sinf2` ro'yxatida faqat unga tegishli kichik sinflar qoladi. `sinf2` tanlansa, `sinf1` o'zi to'ladi |
| **Takliflar** | Qiymatlari kam bo'lgan maydonlar (manba, usul, ishonch…) qatlamdagi mavjud qiymatlardan tuzilgan ro'yxat bo'lib chiqadi |
| **Shablonlar** | Ko'p ishlatiladigan qiymatlar to'plamini saqlab qo'yasiz va **Ctrl+1…9** bilan bir bosishda qo'llaysiz |
| **Nusxalash / qo'yish** | Bir obyekt atributlarini boshqasiga o'tkazish (**Ctrl+Shift+C / V**). Noyob identifikatorlar (`lu_id`, `osm_id`, `v07_fid`) ko'chirilmaydi |
| **Maydon/perimetr** | `maydon_ga` va `perimetr_m` geometriyadan ellipsoid bo'yicha hisoblanadi; bir nechta obyekt tanlansa, har biriga alohida hisoblanadi |
| **lu_id generatori** | `S_{sinf2_kod}_{tartib raqam}` ko'rinishida keyingi bo'sh raqamni beradi. Bir nechta obyekt tanlansa, faqat `lu_id` si bo'shlarga beriladi |
| **Nazorat** | Takrorlangan `lu_id` haqida ogohlantiradi, son maydonlariga noto'g'ri qiymat kiritilsa maydon qizil bo'ladi. `updated_at` avtomatik yangilanadi |
| **Undo** | Har bir «Qo'llash» QGIS'da bitta **Ctrl+Z** qadami bo'ladi |
| **Qidiruv** | **Ctrl+F**: maydonni nomi bo'yicha topish. Menyuda bo'sh maydonlarni yashirish ham bor |

Panel QGIS'ning o'z elementlari bilan qurilgan: tepada asboblar paneli, ostida qatlam va tanlangan obyektlar daraxti (ArcGIS'dagi kabi), xabarlar uchun QGIS xabar satri. Bir nechta obyekt tahrirlanayotganda har bir maydon yonida QGIS'ning standart holat belgisi turadi (bir xil / turli qiymatlar / o'zgargan). Uning menyusi orqali maydonni asl qiymatiga qaytarish mumkin.

**Avtomatik yozish (standart).** «Qo'llash»ni bosish shart emas: maydonni o'zgartirganingizdan bir lahzadan keyin, boshqa obyektni tanlaganingizda yoki qatlamni saqlaganingizda qiymat obyektga o'zi yoziladi. Hech qanday so'rov oynasi chiqmaydi. Bazaga yozilishi uchun qatlamni saqlang. Xato bo'lsa — Ctrl+Z. Bu rejimni ⚙ menyusida o'chirish mumkin.

**Tahrirlash rejimi.** Qatlam tahrirlash rejimida bo'lmasa, birinchi qiymat yozilganda bu rejim o'zi yoqiladi. O'zgarishlar QGIS tahrir buferiga yoziladi, ularni bazaga yozish uchun qatlamni saqlang (paneldagi 💾 tugmasi yoki odatdagidek QGIS orqali).

### Sozlamalar (⚙ menyusi)
- **O'zgarishlarni avtomatik yozish** (standart holatda yoqilgan): «Qo'llash»ni kutmasdan yozadi (ArcGIS'dagi *Auto Apply* kabi).
- **Tanlov o'zgarganda so'rash** (standart holatda o'chiq): faqat avtomatik yozish o'chirilganda ishlaydi. Bu ham o'chiq bo'lsa, o'zgarishlar so'ramasdan yoziladi.
- **Bo'sh (NULL) maydonlarni yashirish**: faqat to'ldirilgan maydonlar ko'rinadi.

## Klaviatura

| Tugma | Amal |
|---|---|
| Ctrl+Enter | Qo'llash |
| Esc | Bekor qilish |
| Alt+← / Alt+→ | Oldingi / keyingi obyekt |
| Ctrl+Shift+C / V | Atributlarni nusxalash / qo'yish |
| Ctrl+1 … 9 | Shablon |
| Ctrl+F | Maydon qidirish |

Bu tugmalar fokus panelda bo'lganda ishlaydi.

Panelni ochib-yopish uchun o'zingiz tugma biriktirishingiz mumkin: **Settings → Keyboard Shortcuts → «Atributlar paneli»**.

## Klassifikatorni to'ldirish (muhim)

Ro'yxatlar ikki manbadan yig'iladi: qatlamdagi mavjud qiymatlardan va sozlamalar faylidagi klassifikatordan. Shuning uchun qatlamda hali uchramagan sinflarni ham ro'yxatda ko'rish uchun to'liq klassifikatorni faylga yozib qo'ying:

⚙ → **Sozlamalar faylini ochish** (QGIS profilingizda `atribut_panel/config.json` yaratiladi):

```json
{
  "id": "sinf1", "code_field": "sinf1_kod", "name_field": "sinf1",
  "values": {
    "1": "Qishloq xo‘jaligi yerlari",
    "4": "Suv obyektlari va botqoqlar"
  }
},
{
  "id": "sinf2", "code_field": "sinf2_kod", "name_field": "sinf2",
  "parent": "sinf1", "parent_from_prefix": true,
  "values": {
    "41": "Daryolar",
    "42": "Kanallar",
    "43": {"name": "Ko‘llar", "parent": "4"}
  }
}
```

`parent_from_prefix: true` bo'lsa, kodning birinchi raqamlari ota-sinf deb olinadi: 42 → 4. Faylni saqlagach, ⚙ → **Sozlamalarni qayta yuklash** ni bosing. Faylda xato bo'lsa, panel uni ko'rsatadi va standart sozlama bilan ishlayveradi.

Fayldagi boshqa sozlamalar:
- `groups`: qaysi maydon qaysi guruhda turishi, `collapsed` — guruh yopiq holda ochiladimi
- `labels`: maydonlarning panelda ko'rinadigan nomlari
- `readonly`: tahrirlab bo'lmaydigan maydonlar
- `checkbox`: belgilash katakchasi sifatida ko'rsatiladigan maydonlar
- `multiline`: ko'p qatorli matn maydonlari
- `no_suggest`: taklif ro'yxati chiqmaydigan maydonlar
- `no_copy`: nusxalanmaydigan maydonlar
- `auto_now`: har saqlashda joriy vaqt yoziladigan maydonlar
- `decimals`: verguldan keyingi xonalar soni
- `id_generator.pattern`: identifikator shabloni, masalan `S_{sinf2_kod}_{seq:05d}`
- `unique`: takrorlanmasligi kerak bo'lgan maydonlar
- `match_fields`: profil qaysi qatlamga qo'llanishini belgilaydi (qatlamda shu maydonlarning hammasi bo'lishi kerak)

Boshqa qatlamlar uchun ham shu faylga yangi profil qo'shsangiz bo'ladi. Profilga mos kelmaydigan qatlamlar ham panelda ishlaydi: maydonlar turiga qarab avtomatik vidjet tanlanadi, QGIS'da sozlangan *Value Map* ro'yxatlari ham hisobga olinadi.

## Ishlab chiquvchilar uchun

```text
atribut_panel/   plagin kodi (ZIP'ga faqat shu papka va LICENSE kiradi)
tests/           oynasiz QGIS'da ishlaydigan testlar
```

Testlarni QGIS Python'i bilan ishga tushiring (Windows'da `python-qgis.bat`, Linux'da `python3`):

```bash
python3 tests/test_values.py
python3 tests/test_editing.py
python3 tests/test_tools.py
```

Yangi versiya chiqarish: `atribut_panel/metadata.txt` dagi `version` ni yangilang, `CHANGELOG.md` ga bo'lim qo'shing, so'ng `v1.3.0` ko'rinishidagi tegni yuboring. ZIP'ni GitHub Actions yasaydi.

Xato topsangiz yoki taklifingiz bo'lsa, [Issues](https://github.com/ogabek-gis/atribut-panel/issues) bo'limiga yozing.

## Litsenziya

[GPL-2.0-or-later](LICENSE)
