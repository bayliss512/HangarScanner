# Hardware research: autonomous 3D scanning of an aircraft hangar (80 x 72 m floor, 24 m eaves)

Compiled 2026-12-17. Every number below cites its source. Each one is labelled as one of these:

- **[DS]**: manufacturer datasheet, manual or official product page (published value)
- **[3P]**: third-party source (reseller, review, news). The note says which kind.
- **[EST]**: engineering estimate, not a published value. The reasoning is given.

Prices are asking or list prices on the date shown, or the date the page was indexed. They are not quotes. Where a price came only from a search-engine snippet and the page could not be opened (HTTP 403/429), the entry says **(snippet, page not re-opened)**.

---

## 0. Summary table

| Item | Key performance (source-labelled) | New price (USD) | Used price | Notes |
|---|---|---|---|---|
| **Leica RTC360** TLS | 0.5–130 m; 2,000,000 pts/s; 360°x300°; 3D acc 1.9 mm @10 m / 2.9 mm @20 m [DS]. Full-dome scan time (scan only): **12 mm@10 m = 00:25, 6 mm = 00:50, 3 mm = 01:40**, + 01:00 HDR imaging [DS manual] | **$96,151.65** "starting at" (Leica shop table) | €37,000–41,500 ex VAT (2024 units, EU dealer) | 5.35 kg; IP54; -5 to +40 °C; 2x GEB361, ~4 h |
| **Leica RTC360 LT** | Same optics, 1,000,000 pts/s; 00:50 / 01:40 / 03:25 per setting [DS manual] | $82,796.65 "starting at" (Leica shop table) | – | Same accuracy and range as RTC360 |
| **Leica BLK360 (G2, 2022/23 model)** | 0.5–45 m; 680,000 pts/s; 360°x270°; 3D acc 4 mm @10 m, 8 mm @20 m [DS]. Scan time: **50 mm = 00:07, 25 mm = 00:13, 12 mm = 00:30, 6 mm = 01:15**, + LDR 00:06 / HDR 00:15 imaging [DS manual] | **$25,799** (FLT Geosystems dealer, snippet) to ~$31k for kits | €18,990 + tax (Leica CPO demo unit, 2024) | 0.85 kg incl. battery; IP54; 0 to +40 °C |
| **FARO Focus Premium (200 m)** | 0.5–200 m (white 90%); up to 2 MPts/s; 360°x300°; 3D acc 2 mm @10 m, 3.5 mm @25 m; range noise 0.1 mm @10 m (90%) [DS]. Typical scan: grey <1 min, HDR colour <1:15, Flash <30 s [DS] | **$52,500** "base price" (DiCarlo dealer comparison, 2025) | $38,699 (eBay, Premium 350, snippet) | 4.4 kg; IP54; +5 to +40 °C; ~4 h battery |
| **FARO Focus Core (100 m)** | 0.5–100 m; other optical specs as Premium; 8 MPx HDR camera [DS] | **$46,200** "base price" (DiCarlo dealer comparison, 2025) | – | Cheapest TLS of the four |
| **Boston Dynamics Spot** | 1.6 m/s; 14 kg payload; ~90 min runtime; 60–120 min recharge (sources differ); stairs; IP54 [DS] | $74,500 Explorer kit (2020 launch, TechCrunch); $111,700 Enterprise + Dock (RMUS reseller, snippet) | – | Configured systems $175k–300k (BD product director, via news) |
| **Clearpath Husky A300** | 2.0 m/s; 100 kg payload (config-dependent); 8/16/24 h runtime; 1 h45 to 15 h charge [DS] | ~$24k–30k: €22,500 ex VAT (Generation Robots); $30,000 (aggregator, unverified) | – | |
| **Crane positioning sensor SICK DL100-23AA2102** | 0.15–300 m on reflector; ±3 mm accuracy; 2 mm repeatability; 15 m/s max [DS] | ~£3,036–€3,365 ex VAT per sensor (UK/IE distributors, snippet, DL100 family) | – | |
| **Livox Mid-360** | 360°x59°; 40 m @10%, 70 m @80%; 200,000 pts/s; ≤2 cm @10 m [DS] | $749 (launch) / $979 (2026 list, news, snippet) | – | IP67; 265 g |
| **Ouster OS1 Rev7** | 360°x45°; 90 m @10%, 170 m @80%; 1.31–5.24 M pts/s; ±0.5–3 cm [DS] | €17,424 incl. tax (OS1-64, RobotShop EU, snippet); 2020 launch prices $6k–18k (OS0) | – | IP68/IP69K |
| **Sphere targets 145 mm (6-set)** | – | $549.95 (Tiger Supplies, snippet); €625 Standard / €875 PRO (Goecke) | – | Magnetic base included |
| **Leica 6" tilt & turn B&W target (793530)** | – | $415–430 (Tiger Supplies, snippet) | – | |
| **Leica GST120-9 tripod** | – | $424.95–547 (several dealers) | – | |

---

## 1. Terrestrial laser scanners

### 1.1 Leica RTC360 (and RTC360 LT)

- **Datasheet (current, image-only PDF):** https://leica-geosystems.com/-/media/files/leicageosystems/products/datasheets/leica%20rtc360%20ds%20872750%201025%20en%20lr.pdf
- **Datasheet (text version, Leica doc 872750en 06.18, hosted by Aalto University). Values below are from this one:** https://infrabooking.aalto.fi/kokvar/tilakuvat/aaltoinfra/210907101508_leicartc360ds.pdf
- **User manual (technical data pp. 44–47):** https://www.manualslib.com/manual/2569203/Leica-Rtc360.html?page=45 and ?page=46, ?page=47
- **Note:** In 2026 Leica's site also lists a new **RTC series (RTC300/500/700)**: https://leica-geosystems.com/products/laser-scanners/scanners/leica-rtc-series. The RTC360 is still listed and sold. Check whether the RTC series supersedes it before procurement.

| Spec | Value (as published) | Source |
|---|---|---|
| Range | "Min. 0.5 - up to 130 m" | [DS] datasheet |
| Range (manual) | Minimum range 0.3 m; maximum 130 m at 89% albedo. **High (3 mm) setting max range 65 m** | [DS] manual p.45–46 |
| Field of view | 360° (horizontal) / 300° (vertical) | [DS] datasheet |
| Measurement rate | "Up to 2,000,000 pts / sec" (RTC360 LT: up to 1,000,000 pts/sec) | [DS] datasheet; Leica shop table https://shop.leica-geosystems.com/sites/default/files/2024-11/Table_pdf_RTC360_0.pdf |
| Range accuracy | 1.0 mm + 10 ppm | [DS] datasheet |
| Angular accuracy | 18" | [DS] datasheet |
| 3D point accuracy | 1.9 mm @ 10 m; 2.9 mm @ 20 m; 5.3 mm @ 40 m (at 89% albedo, 68% confidence) | [DS] datasheet |
| 3D point accuracy by albedo (white 89% / grey 21% / black 8%) | 5 m: 1.4 / 1.5 / 1.6 mm; 10 m: 1.9 / 2.0 / 2.2 mm; 20 m: 2.9 / 3.2 / 3.4 mm; 40 m: 5.3 / 5.7 / 6.1 mm; 60 m: 7.8 / 8.2 / 8.8 mm | [DS] manual p.45. The extracted table layout was jumbled. The row assignment is inferred, and the 10/20/40 m white values match the datasheet. |
| Range noise (single shot) | Datasheet: 0.4 mm @ 10 m, 0.5 mm @ 20 m (89% albedo) | [DS] datasheet |
| Range noise by albedo (white 89% / grey 21% / black 8%) | 5 m: 0.3 / 0.4 / 0.5 mm; 10 m: 0.4 / 0.5 / 0.6 mm; 20 m: 0.5 / 0.6 / 0.7 mm; 40 m: 0.6 / 0.8 / 2.5 mm; 60 m: 1.0 / 2.0 / 5.0 mm | [DS] manual p.45 (same inference caveat) |
| Resolution settings | 3 user selectable settings (3/6/12 mm @ 10 m) | [DS] datasheet |
| Points per scan | Low (12 mm): 2083 x 5084; Medium (6 mm): 4166 x 10168; High (3 mm): 8333 x 20334 | [DS] manual p.46 |
| **Full-dome scan duration (scan only)** | **RTC360: 12 mm = 00:25; 6 mm = 00:50; 3 mm = 01:40.** RTC360 LT: 00:50 / 01:40 / 03:25 | [DS] manual p.46. Pairing is inferred from the extracted text order (00:25, 00:50, 00:50, 01:40, 01:40, 03:25). It is corroborated by the DiCarlo comparison (RTC360 B&W 12 mm = 25 s, LT 50 s) https://content.dicarlotech.com/hubfs/2025%20Leica%20RTC%20vs%20FARO%20Core%20100%20Premium%20200.pdf |
| HDR imaging time | "1 minute for full spherical HDR image at any light condition"; manual: image capture 01:00 per setting | [DS] datasheet; manual p.46 |
| Scan + HDR (headline) | "<2 mins for complete full dome scan and spherical HDR image at 6mm @ 10 m" | [DS] datasheet |
| Scan + HDR (dealer) | 12 mm colour 85 s (LT 110 s) | [3P] DiCarlo dealer comparison (URL above) |
| Scan + HDR (field report) | 3 mm with HDR: 2 min 42 s | [3P] IMAGINiT blog https://resources.imaginit.com/civil-solutions-blog/leica-rtc360-after-4-years |
| Double scan | Adds about 1 min | [3P] IMAGINiT blog (above) |
| Battery type | 2 x Leica GEB361 internal, rechargeable Li-Ion; 340 g per battery | [DS] datasheet |
| Battery life | "Typically up to 4 hours" (datasheet); "up to 60 setups per battery set, typical continuous use" (room temp, medium res, imaging/VIS on) | [DS] datasheet; manual p.47 |
| Charge time | "Typical charging time with charger GKL341 is 4-8 hours at room temperature" (up to 4 h for 1–2 batteries, up to 8 h for 3–4) | [DS] manual p.47 |
| Weight | 5.35 kg / 11.7 lbs, nominal (without batteries) | [DS] datasheet |
| Dimensions | 120 mm x 240 mm x 230 mm | [DS] datasheet |
| Operating temperature | -5 °C to +40 °C | [DS] datasheet |
| IP rating | IP54 (IEC 60529) | [DS] datasheet |
| Tilt / leveling | "IMU based, Accuracy: 3' for any tilt". No dual-axis compensator. Leica TLS chart: "IMU, 18 arcsec" | [DS] datasheet; Leica TLS comparison chart https://dr.leica-geosystems.com/-/media/files/leicageosystems/products/laser-scanner/tls%20comparison%20chart%201125%20en%20lr.pdf?sc_lang=en |
| VIS / IMU | Visual Inertial System (video-enhanced IMU) for real-time pre-registration; altimeter, compass, GNSS | [DS] datasheet |
| Mounting | Quick mounting on 5/8" stub on lightweight tripod / optional tribrach adapter | [DS] datasheet |
| Target-based registration | Supported. Cyclone REGISTER 360 PLUS supports black & white and sphere targets ("Target registration (black & white and sphere) is fully supported"). Cyclone FIELD 360 supports field target extraction for RTC360. | [DS] Cyclone REGISTER 360 PLUS datasheet https://cdn.shopify.com/s/files/1/0009/8726/7123/files/Leica_Cyclone_REGISTER_360_PLUS_DS_864328_0323_en.pdf (snippet); https://leica-geosystems.com/products/laser-scanners/software/leica-cyclone/leica-cyclone-field-360/target-extraction-rtc360-update |
| Target registration accuracy | **Not published.** [EST] 2–4 mm RMS per link at 10–20 m with 145 mm spheres or 6" B&W targets. Reasoning: target-centre precision is roughly the scanner's 3D point accuracy (1.9–2.9 mm at 10–20 m) divided by √(points on target), plus residual geometry. Field registration reports in this class typically land at a few mm. | – |

**RTC360 prices**

| Price | Type | Source |
|---|---|---|
| **$96,151.65** "Starting At" (RTC360); $82,796.65 (RTC360 LT) | Leica US shop price table (Nov 2024) | https://shop.leica-geosystems.com/sites/default/files/2024-11/Table_pdf_RTC360_0.pdf |
| $85,000 base price; $128,000 5-yr TCO incl. software and service | Dealer comparison sheet (DiCarlo, 2025) | https://content.dicarlotech.com/hubfs/2025%20Leica%20RTC%20vs%20FARO%20Core%20100%20Premium%20200.pdf |
| Used: €37,000 / €40,000 / €41,500 ex VAT (2024 units, 6-month warranty, 4 batteries + charger + case) | Used dealer listing (Global Geosystems, EU) | https://global-geosystems.com/en/used-leica-rtc360/ |
| Used: about $60,000–75,000 | eBay and US dealer listings (snippet, page not re-opened) | https://www.ebay.com/itm/334940966644 ; https://reach.dog/shop/datum-tech-solutions/products/used-leica-rtc360-3d-laser-scanner |

### 1.2 Leica BLK360 G2 (second-generation BLK360, launched 2022; Leica now calls it just "BLK360")

- **Spec sheet (doc 1040380en 02.26):** https://leica-geosystems.com/-/media/files/leicageosystems/products/datasheets/leica-blk360---specsheet.pdf
- **User manual (technical data pp. 34–37):** https://www.manualslib.com/manual/2556401/Leica-Blk360.html?page=35 (also ?page=34, 36, 37)
- **Product page:** https://leica-geosystems.com/products/laser-scanners/scanners/blk360

| Spec | Value (as published) | Source |
|---|---|---|
| Range | "Minimum 0.5 m - up to 45 m" (78% albedo) | [DS] spec sheet 02.26 |
| Range (manual) | min 0.5 m, max 50 m at 78% albedo. **The manual and the 2026 spec sheet differ. Use 45 m.** | [DS] manual p.35 |
| Field of view | 360° (horizontal) / 270° (vertical) | [DS] spec sheet |
| Measurement rate | Up to 680,000 pts/sec | [DS] spec sheet |
| Ranging accuracy | **Not published** separately. [EST] about 2–4 mm at 10 m. Reasoning: 3D accuracy is 4 mm @ 10 m, and angular error at 10 m (if similar to RTC360's 18") contributes about 0.9 mm, so range error dominates. | – |
| Angular accuracy | **Not published.** Leica TLS chart lists tilt as "IMU" only. | [DS] TLS chart |
| 3D point accuracy | **4 mm @ 10 m; 8 mm @ 20 m** (78% albedo, 1σ). The older manual says 6 mm @ 10 m, 8 mm @ 20 m. | [DS] spec sheet; TLS comparison chart; manual p.34 |
| Range noise | **Not published.** [EST] about 1–2 mm @ 10 m. Reasoning: 830 nm WFD unit with 4 mm 3D accuracy; noise is usually 1/3–1/2 of the 3D accuracy figure. | – |
| Resolution settings | 4 user selectable (6/12/25/50 mm @ 10 m) | [DS] spec sheet |
| **Full-dome scan duration (estimated by Leica)** | **Fast+ 50 mm = 00:07; Fast 25 mm = 00:13; Dense 12 mm = 00:30; Dense+ 6 mm = 01:15** | [DS] manual p.35 (also product page: "Four scan settings capture data in 7, 13, 30, or 75 seconds") |
| Imaging time | LDR 00:06; HDR 00:15. Headline: "< 20 sec. for complete full dome scan and spherical LDR image at 50 mm @ 10 m" | [DS] manual p.35; spec sheet |
| Points per scan | Fast+ 0.6 M; Fast 2.3 M; Dense 9.4 M; Dense+ 37.5 M | [DS] manual p.36 |
| Battery type | Internal, rechargeable Li-Ion (Leica GEB825); 7.4 V, 2.6 Ah | [DS] spec sheet; manual p.37 |
| Battery life | "> 40 setups per battery, typical continuous use (room temperature)" | [DS] manual p.37 |
| Charge time | "Typical charging time with charger GKL825 is 4-8 hours at room temperature" | [DS] manual p.37 |
| Power | about 10 W typical, 16 W max; 10–32 V DC external | [DS] manual p.37 |
| Weight | 0.75 kg (0.85 kg incl. battery) | [DS] spec sheet |
| Dimensions | Height 155 mm; diameter 80 mm | [DS] spec sheet |
| Operating temperature | 0 °C to +40 °C | [DS] spec sheet |
| IP rating | IP54 (IEC 60529) | [DS] spec sheet |
| Tilt / leveling | IMU only (no compensator) | [DS] TLS chart |
| VIS / IMU | Visual Inertial System for real-time pre-registration | [DS] spec sheet |
| Orientation | Upright and upside down | [DS] spec sheet |
| Target-based registration | Probably supported via Cyclone REGISTER 360 PLUS (B&W auto-extraction). A 2025.0 release-note snippet lists Cyclone FIELD 360 "targets and georeferencing" support for "RTC360, BLK360G1, and BLK230G2", which is probably a typo for BLK360 G2. **Not confirmed.** | [3P/DS snippet] https://rcdocs.leica-geosystems.com/cyclone-register-360/latest/auto-b-w-target |
| Target registration accuracy | **Not published.** [EST] 4–8 mm at 10–20 m. Reasoning: target fits are limited by the 4–8 mm 3D point accuracy. | – |

**BLK360 G2 prices**

| Price | Type | Source |
|---|---|---|
| **$25,799.00** single scanner | Authorized dealer "Your Price" (FLT Geosystems) (snippet, page 404 on re-open) | https://secure.fltgeosystems.com/laser-scanners-3d/leica-blk360-g2-laser-scanner-blk360-g2 |
| $26,558.13 full hardware kit; $28,012.74 kit (list $37,817.20) | Reseller (Aztek Computers) (snippet) | https://www.aztekcomputers.com/6018856-blk360-g2-full-hardware-kit-leica/p |
| $30,920.01 MSRP, G2 + RCS starter package | Reseller (SHI) (snippet) | https://www.shidirect.com/product/48685001/LEICA-BLK360-G2-WITH-RCS-STARTER-PACKAGE |
| Used: €18,990 + tax (2024 demo unit, 6-month warranty, 3 batteries, multicharger, tripod) | Leica Certified Pre-Owned (EU) | https://cpec.leica-geosystems.com/producto/blk360-g2-refurbished-unit/ |
| Used: £16,750 + tax | Leica CPO UK (snippet) | https://cpecuk.leica-geosystems.com/en/leica-blk360-gen-2-laser-scanner-2061237.html |

### 1.3 FARO Focus Premium (2024 lineup: Focus Core 100 / Focus Premium 200 / Focus Premium Max 400)

- **Tech sheet / brochure (FARO, revised 9/9/2024, hosted by dealer DiCarlo):** https://content.dicarlotech.com/hubfs/FocusPremiumMax_AECO_ENG_LT%20October%202024.pdf
- **Earlier Focus Premium (70/150/350) brochure, revised 3/9/2022, with the same optical specs:** https://content.dicarlotech.com/hubfs/FARO/Premium/Brochure-FocusPremium-ENG-0925.pdf
- **FARO spec sheet index:** https://knowledge.faro.com/Hardware/Focus/Focus/Technical_Specification_Sheet_for_the_Focus_Laser_Scanner

Values are shared across Core/Premium/Premium Max unless stated.

| Spec | Value (as published) | Source |
|---|---|---|
| Range, white 90% | Premium Max 0.5–400 m; **Premium 0.5–200 m; Core 0.5–100 m** | [DS] 2024 sheet |
| Range, dark-grey 10% | 0.5–150 m (Max, Premium); 0.5–100 m (Core) | [DS] 2024 sheet |
| Range, black 2% | 0.5–50 m (all) | [DS] 2024 sheet |
| Field of view | 300° vertical / 360° horizontal | [DS] 2022 sheet |
| Max speed | Up to 2 MPts/sec | [DS] 2024 sheet |
| Step size | 0.009° (40,960 pts on 360°) vertical and horizontal; max vertical scan speed 97 Hz | [DS] 2022/2024 sheets |
| Ranging error | ±1 mm (systematic, at about 10 m and 25 m) | [DS] |
| Angular accuracy | 19 arcsec | [DS] 2022 sheet |
| 3D accuracy | **2 mm @ 10 m, 3.5 mm @ 25 m** (add 0.1 mm/m beyond 25 m) | [DS] |
| Range noise (at 122 kPts/s) | White 90%: 0.1 mm @ 10 m, 0.2 mm @ 25 m; dark-grey 10%: 0.3 mm @ 10 m, 0.4 mm @ 25 m; black 2%: 0.7 mm @ 10 m, 1.2 mm @ 25 m | [DS] |
| Typical scan time (2024 sheet) | "From start until the scanner can be moved": Gray scale < 1 min; HDR Colored < 1:15; Colored Flash Scan < 30 seconds (Flash needs PanoCam and a subscription) | [DS] 2024 sheet |
| Dealer scan times (about 12 mm @ 10 m) | B&W 59 s; colour Flash 27 s / PanoCam 62 s ("time until next scan can be started"). Max resolution 1.6 mm @ 10 m | [3P] DiCarlo comparison (URL in 1.1) |
| Resolution / duration table | **Not published for Focus Premium.** Closest published table, for the previous-generation Focus S350 (976 kpts/s), from scan-service provider Laserscanning Europe. Greyscale, time from start button to end of scan: **1/4 res (6.1 mm @ 10 m) Q1x <01:30, Q2x <02:24, Q3x <04:11; 1/5 (7.7 mm) Q2x <01:45, Q3x <02:54; 1/8 (12.3 mm) Q2x <01:03, Q3x <01:30; 1/10 (15.3 mm) Q3x <01:11; 1/16 (24.5 mm) Q3x <00:50; 1/2 (3.1 mm) Q1x <04:11, Q2x <07:46**. Colour (RGB) adds about 2 min. | [3P] https://www.laserscanning-europe.com/en/news/scan-time-the-faro-focus-s-series (table image) |
| [EST] Focus Premium per-setting times | Divide the S350 greyscale times by about 1.5–2. Reasoning: FARO says the Premium is "Up to 50% Faster Scan Times", and the max rate rose from about 1 to 2 MPts/s. Example: 1/4 res Q2x (6.1 mm) ≈ 1:15–1:35; 1/8 Q2x (12.3 mm) ≈ 0:35–0:45 (the dealer says 59 s at about 12 mm). | – |
| Battery | 14.4 V internal battery; "Typical Battery Operation Time: About 4 hours" | [DS] |
| Power | 19 W idle, 32 W scanning, 72 W charging | [DS] |
| Charge time | **Not published.** [EST] about 3–4 h. Reasoning: 72 W charging power into a pack that runs about 4 h at 32 W (~130 Wh) gives roughly 2 h ideal; Li-ion CC/CV taper and charger overhead stretch that to 3–4 h. | – |
| Weight | 4.4 kg (including battery) | [DS] |
| Dimensions | 230 x 183 x 103 mm | [DS] |
| Operating temperature | +5 to +40 °C; extended -20 to +55 °C (low-temp start needs internal ≥15 °C; high temp needs Thermal Cover accessory) | [DS] |
| IP rating | IP54 | [DS] |
| Tilt / leveling | Dual Axis Compensator: "Performs a leveling of each scan with an accuracy of 19 arcsec valid within ±2°" | [DS] |
| Other sensors | Height sensor (barometer), compass, GNSS (GPS & GLONASS); inverse mounting: yes | [DS] |
| Cameras | Premium: 13 MPx HDR (2x/3x/5x brackets), up to 266 MPx colour. Core: 8 MPx, up to 165 MPx colour | [DS] 2024 sheet |
| VIS / IMU | No VIS. On-site pre-registration is done in the FARO Stream app (overview map). | [DS] |
| Target-based registration | Supported in FARO SCENE (spheres and checkerboards). FARO's spec sheet gives no target-registration figure. | [DS] (functionality); accuracy **not published** |
| Target registration accuracy | **Not published.** [EST] 1–3 mm RMS at ≤25 m with 145 mm spheres. Reasoning: 2 mm 3D accuracy @ 10 m and 0.1–0.3 mm range noise allow precise sphere fits. | – |

**FARO prices**

| Price | Type | Source |
|---|---|---|
| **Focus Premium: $52,500** base; $74,500 5-yr TCO | Dealer comparison (DiCarlo, 2025) | https://content.dicarlotech.com/hubfs/2025%20Leica%20RTC%20vs%20FARO%20Core%20100%20Premium%20200.pdf |
| **Focus Core: $46,200** base; $68,000 5-yr TCO | Dealer comparison (DiCarlo, 2025) | same |
| Used: Focus Premium 350 with accessories $38,699.10; Premium 70 + PanoCam $34,999 | eBay listings (snippet, page not re-opened) | https://www.ebay.com/itm/176376318552 ; https://www.ebay.com/itm/178009841923 |
| Rental: Focus Premium 350 bundle from $1,448.16/month | Rental marketplace (snippet) | https://www.kwipped.com/rentals/product/faro-focus-premium-350-scanner-rental-bundle/29269 |

---

## 2. Boston Dynamics Spot

- **Product page and specs:** https://bostondynamics.com/products/spot/
- **SDK "About Spot":** https://dev.bostondynamics.com/docs/concepts/about_spot
- **Spot Dock datasheet:** https://bostondynamics.com/wp-content/uploads/2020/10/spot-dock.pdf

| Spec | Value | Source |
|---|---|---|
| Max speed | 1.6 m/s | [DS] product page; SDK doc |
| Payload | Rated max **14 kg (30.9 lbs)** total, including the 8 kg Spot Arm if fitted (developer docs). The current support/product spec gives "20.43 kg (45 lb)" as a max *recommended* mass, with performance degrading as mass is added. **Use 14 kg for planning.** | [DS] https://dev.bostondynamics.com/docs/payload/payload_configuration_requirements ; https://bostondynamics.com/products/spot/ ; support article (snippet) |
| Payload mounting | 850 x 240 x 270 mm area; M5 T-slot rails; 2 x DB25 ports; unregulated 35–58.8 V DC, 150 W per port | [DS] product page |
| Battery | 564 Wh (product page) / 605 Wh, 58.8 V max (SDK doc) | [DS] both |
| Runtime | Average 90 min ("may vary depending on payloads"); standby 180 min | [DS] product page |
| Charge time (battery) | 60 min (product page); about 120 min at 400 W (SDK doc) | [DS] both. The sources differ, so plan for 1–2 h. |
| Spot Dock | 1140 x 414 x 403 mm, 22.9 kg; 90–277 VAC input, 58 V @ 12 A output; charge 2–3.5 h (25 °C: 80% in 50 min, 100% in 2 h; 35 °C: 2.5 h / 3.5 h); operating -20 to 35 °C, shelter required; Gigabit Ethernet passthrough; unique fiducial per dock | [DS] Spot Dock datasheet |
| Dimensions | L 1100 mm, W 500 mm; height walking 610 mm default (520–700), sitting 191 mm | [DS] product page |
| Weight | 33.8 kg incl. battery (battery 5.2 kg) | [DS] product page |
| Terrain | Slope ±30°; max step height 300 mm; stairs "that meet US building code standards, typically with 7 in. rise for 10-11 in. run"; auto stair detection (release 3.2) | [DS] product page; SDK doc; BD release notes https://dev.bostondynamics.com/docs/release_notes |
| IP / temperature | IP54; -20 °C to 55 °C | [DS] product page |
| Perception | "5 pairs of stereo cameras" (front-left, front-right, left, right, rear), 360° FOV; range 4 m (product page and SDK doc) vs "approximately 2 meters" (support spec page, snippet); lighting > 2 lux | [DS] SDK doc; product page; support article https://support.bostondynamics.com/articles/Knowledge/Spot-Specifications-49916 (snippet) |
| Autonomy | Autowalk records a route (GraphNav waypoints) and replays it autonomously with actions at waypoints; fiducials (AprilTags) for initialization and localization; autonomous docking on fiducial-marked Spot Dock; Orbit/Scout fleet software | [DS] https://dev.bostondynamics.com/docs/concepts/autonomy/graphnav_tech_summary ; Spot Dock datasheet |

**Spot prices**

| Price | Type | Source |
|---|---|---|
| **$74,500** Spot Explorer dev kit (robot, 2 batteries, charger, tablet, cases) | 2020 launch list price (news article) | https://techcrunch.com/2020/06/16/now-any-us-business-can-buy-boston-dynamics-spot-robot-for-74500 |
| Enterprise and academic: "different pricing", quote only | News article (2020) | same |
| **$111,700** "Spot – Enterprise with Docking Station" | Reseller listing (RMUS on reach.dog) (snippet; page now HTTP 410) | https://reach.dog/shop/rmus-unmanned-solutions-drone-robotics-sales-training-and-support/products/boston-dynamics-spot |
| $175,000–$300,000 configured commercial Spot | BD product director via Business Insider (Mar 2026), as summarized by a price aggregator | https://www.thepricer.org/how-much-does-a-boston-dynamics-robot-dog-cost/ |
| Spare battery $4,620; enhanced-autonomy package $34,570 (2020) | 2020 launch pricing (IEEE Spectrum, as summarized by aggregator) | same |
| ~$110,000 per robot "underlying robotic platform" (federal contract, 2026) | News (Boston Globe, as summarized by aggregator) | same |
| Payload / mount kit price | **Not published.** [EST] $5k–15k for a vendor scanner integration kit (mount, cabling, software licence). Reasoning: scale of the Spot battery and autonomy-option prices above; Leica sells the RTC360 kit through quote only. | – |

**Commercial scanner-on-Spot integrations (real products)**

| Product | What it is | Link |
|---|---|---|
| **Leica RTC360 with Boston Dynamics Spot** | Leica-sold installation kit: hardware, UAX Connect software, camera protective bar, cables, transport case. Scans are triggered along Spot routes. Announced Feb 2021. | https://cm.leica-geosystems.com/products/laser-scanners/scanners/leica-rtc360/leica-rtc360-boston-dynamics-spot ; press release https://dr.leica-geosystems.com/about-us/news-room/news-overview/2021/02/2021_02_22_boston_dynamics |
| **Leica BLK ARC on Spot** | "First certified reality capture device" for Spot (Sept 2024). Autowalk with laser scanning started from the Spot app, plus Orbit integration. Needs Spot CORE I/O. Price via sales (2021 blog: from about $46,000, unverified). | https://leica-geosystems.com/about-us/news-room/news-overview/2024/09/leica-blk-arc-now-the-first-certified-reality-capture-device-available-for-boston-dynamics-spot |
| **Trimble X7 + FieldLink on Spot** ("turnkey autonomous robotic scanning solution", Oct 2021) | X7 scanner, FieldLink software, rugged tablet, Spot Enterprise with self-charging dock. Sold via Trimble/BuildingPoint, price on quote. | https://news.trimble.com/2021-10-19-Trimble-Releases-Turnkey-Autonomous-Robotic-Scanning-Solution |

---

## 3. Clearpath Husky A300

- **Product page:** https://clearpathrobotics.com/husky-a300-unmanned-ground-vehicle-robot/
- **User manual:** https://docs.clearpathrobotics.com/docs_robots/outdoor_robots/husky/a300/user_manual_husky

| Spec | Value | Source |
|---|---|---|
| Max speed | 2.0 m/s; off-road 1.5 m/s unladen, 1.0 m/s with up to 50 kg | [DS] page; manual |
| Payload | "100 kg (220 lb)" max. Per battery option: 101.5 / 86.5 / 75 kg (40/80/120 Ah); all-terrain 51.5 / 36.5 / 25 kg | [DS] page; manual |
| Battery | LiFePO4, 1024 / 2048 / 3072 Wh | [DS] manual |
| Runtime | Average 8 / 16 / 24 h; standby 16 / 32 / 48 h | [DS] manual |
| Charge time | Standard NA charger 4 / 8 / 12 h; 650 W charger 1 h 45 / 3 h 30 / 5 h 15; 1200 W 2 h / 3 h (80/120 Ah only); wireless dock 2 / 2 / 3 h | [DS] manual |
| Dimensions / weight | 990 x 698 x 381 mm; 80 kg (78.5–105 kg by battery) | [DS] page; manual |
| IP / temperature | IP54; operating -20 to +40 °C, charging 0 to +40 °C | [DS] page; manual |
| Price | **Not published by Clearpath** ("Get a Quote"). Reseller: from **€22,500 ex VAT (€27,000 incl. VAT)** base | [3P] Generation Robots https://www.generationrobots.com/en/404267-husky-a300-ugv-mobile-base-1809.html |
| Price (2) | $30,000 (auto-generated aggregator page, unverified) | [3P] https://robotomated.com/explore/construction/clearpath-husky-a300 |
| [EST] configured price | $35k–60k with 120 Ah battery, dock, compute and lidar. Reasoning: base price plus options; no published list. | – |

Note: the Husky cannot climb stairs. Its 381 mm height plus a mast would carry a scanner at about 0.8–1.5 m.

---

## 4. Overhead bridge crane and crane positioning sensors

### 4.1 Crane speeds

| Item | Value | Source |
|---|---|---|
| Konecranes CXT (standard double-girder) capability | Lifting capacity up to 80 t; **span 30 m**; hoisting motor "2-speed default, stepless inverter option" | [DS] https://www.konecranes.com/sites/default/files/2024-04/brochure_cxt_cranes_2024.pdf |
| Konecranes CXT UNO speeds (2-speed) | Hoisting 4/0.7 or 5/0.8 m/min; trolley 20/5 or 24/6 m/min; bridge 32/8 or 40/10 m/min | [DS] CXT UNO tech specs 2017 (snippet; URL now redirects) https://lamong.konecranes.com/sites/default/files/download/cxt_uno_tech_specs_a4_en_konecranes_2017.pdf |
| US DoD hangar bridge crane guide spec (UFGS 41 22 13.55, Nov 2025) | Common max speeds: wire-rope hoist 5–12 m/min; trolley 9–30 m/min; bridge 15–45 m/min. Max travel speed for any function 48 m/min. Common min speed 1/10 of max. VFD on bridge and trolley with "infinitely variable" speed control. | [DS-standard] https://legacy.wbdg.org/FFC/DOD/UFGS/UFGS%2041%2022%2013.55.pdf |
| Wide hangars | An 80 m span exceeds a single CXT girder (30 m). Hangars use multi-point suspension / multi-span cranes: Konecranes says spans of "over 100 meters with multiple suspensions", and one example layout uses 4 spans totalling about 73 m. | [DS] https://www.konecranes.com/aviation/crane-systems-for-aircraft-production ; search snippet of Konecranes aircraft-maintenance brochure https://www.konecranes.com/sites/default/files/2025-08/brochure_aircraft_maintenance_and_painting_platforms_2025.pdf |
| Positioning accuracy with VFD | **Not published as a standard crane spec.** A vendor case study (Rockwell PowerFlex 755TR + anti-sway, autonomous crane) reports ±3 mm (snippet; page 403). | [3P] https://www.rockwellautomation.com/en-gb/company/news/case-studies/smart-autonomous-crane.html |
| [EST] for simulation | Open-loop VFD with pendant/encoder: ±20–50 mm. Closed loop on a laser distance sensor (below): ±5–10 mm at standstill. Reasoning: DL100 accuracy ±3 mm plus wheel slip, girder deflection and settling. Use 1–3 m/min creep speed for final approach (about 1/10 of max). | – |

### 4.2 Crane laser positioning sensors

| Product | Specs (as published) | Price | Source |
|---|---|---|---|
| **SICK DL100-23AA2102** (Dx100 family, PROFIBUS) | Measuring range 0.15–300 m on "diamond grade" reflective tape; repeatability 2 mm; accuracy ±3 mm; resolution down to 0.1 mm; response time 2 ms; output time 1 ms; max movement speed 15 m/s; laser class 2 (red); IP65; -20 to +55 °C (to +75 °C with cooling case); about 800 g | **Not on datasheet.** DL100 family at distributors: £3,035.71 ex VAT (DL100-22AA2101, 200 m); €3,365 ex VAT (Farnell IE) (snippets) | [DS] https://www.sick.com/media/pdf/0/50/250/dataSheet_DL100-23AA2102_1052698_en.pdf ; price [3P] https://ie.farnell.com/sick/dl100-22aa2101/long-range-distance-sensor-200m/dp/4391798 |
| Leuze AMS 300i 300 (heated "H" version for crane collision protection) | Range 200 … 300,000 mm; accuracy 5 mm; reproducibility (3σ) 3 mm | Not published | [DS] https://files.leuze.com/Volumes/Volume0/opasdata/d100001/medias/docus/52/$v22/DS_AMS-300i-300_eng_50113664.pdf (snippet) |
| Pepperl+Fuchs R1000 | Up to 300 m on reflector; < 1 mm repeat accuracy; two-axis crane positioning | Not published | [3P snippet] https://www.pepperl-fuchs.com/en/ga7042 |

Two sensors (bridge X, trolley Y) plus one hoist encoder per crane is typical: about $8k–10k in sensors per crane [EST, from the DL100 pricing above].

---

## 5. Registration targets

| Product | Spec | Price | Type | Source |
|---|---|---|---|---|
| 145 mm sphere set, 6 spheres, magnetic base (Tiger Supplies) | 145 mm, magnetic base | **$549.95** | Reseller list (snippet; page 429) | https://tigersupplies.com/products/6-scanning-spheres-145mm-diameter-with-magnetic-base |
| Goecke reference sphere set Standard (46-LZK6-S) | 6 x 145 mm, M8 thread, 40 mm magnetic base, case | **€625.00** | Distributor list | https://goecke.de/Products/EDM-Accessories/Target-for-laser-scanning/Target-characters-for-3D-laser-scanner--spherical-shape.html |
| Goecke reference sphere set PRO (46-LZK6-P) | 6 x 145 mm, "high-precision geometry" | **€875.00** | Distributor list | same |
| Goecke XXL sphere set PRO (46-LZK3-P200) | 3 x **200 mm**, magnetic base, case | **€716.00** | Distributor list | same |
| Leica HDS 6" Tilt & Turn Black & White Target (793530) | 6" planar B&W, 5/8" female thread; compatible with P20/P30/P40/RTC360 | **$415–430** | Reseller list (snippet) | https://tigersupplies.com/products/hds-6-tilt-turn-black-white-target-for-p30-p40-hds7000 |
| Checkerboard target set, large, 5 pcs, 5/8" adapter | Checkerboard | **€555.00 ex VAT** | Distributor list (snippet) | https://shop.laserscanning-europe.com/Large-laser-scanner-checkerboard-targets-as-a-set-5-8-adapter |
| Checkerboard target plate set, small, 5 pcs | Checkerboard | **£514.80** | Distributor list (snippet) | https://surveyequipment.com/target-plate-set-checkerboard-small |
| Berntsen RSL-X90M magnetic scanner target | 120 x 120 mm, magnetic base | **$77.85** (1–9 units) | Manufacturer list (snippet) | https://www.berntsen.com/Construction/Smart-Targets-Datums-Reflectors/Laser-Scanner-Targets/ctl/ViewProduct/mid/1612/itemID/1727 |
| Sphere/target accuracy | Manufacturers publish no sphere geometry tolerance or registration accuracy; Goecke only says "normal precision" vs "high-precision". [EST] For simulation use 2–4 mm (RTC360/FARO) and 4–8 mm (BLK360) per-target registration residual (reasoning in 1.1–1.3). | – | – | – |

Hangar note [EST]: at 24 m eaves and 80 m length, 145 mm spheres get few points beyond about 20–25 m at 6 mm @ 10 m resolution. 6 mm @ 10 m is 0.6 mrad, which gives about 15 mm spacing at 25 m, or roughly 70 points on a 145 mm sphere's visible disc. 200 mm spheres or large checkerboards are preferable for longer links.

---

## 6. Tripods and fixed mounts

| Product | Price | Type | Source |
|---|---|---|---|
| **Leica GST120-9** heavy-duty wooden tripod (P/N 667301) | **$424.95** (list $450.00) | Dealer price (FLT Geosystems) (snippet) | https://secure.fltgeosystems.com/tripods-bipods/wood-fiberglass-composite-surveying-tripods/leica-gst120-9-professional-5000-series-tripod-lca667301 |
| Leica GST120-9 | $485.00 | Dealer (Datum Tech, reach.dog) (snippet) | https://acceptance.reach.dog/shop/datum-tech-solutions/products/gst120-9-wooden-tripod-telescopic |
| Leica GST120-9 | $500.00 | Dealer (Karaco) (snippet) | https://www.karaco.com/products/leica-gst120-9-heavy-duty-wooden-tripod |
| Leica GST120-9 | $547.00 (list $656.40) | Dealer (Tiger Supplies) (snippet) | https://tigersupplies.com/products/5000-series-telescopic-wooden-survey-tripod-gst120-9-w-self-interlocking-feet |
| Mount interface | RTC360: 5/8" stub / tribrach adapter [DS RTC360 datasheet]. BLK360: upright or upside-down operation [DS], suitable for inverted mounting under catwalks. FARO Focus: "Inverse Mounting: Yes" [DS]. | – | see sections 1.1–1.3 |

**Fixed instrument bracket on a steel catwalk (tentative, [EST], no source):** about **$1,500–5,000 per location installed**. Breakdown:
- Fabricated galvanized steel bracket or cantilever arm with a 5/8" stub or tribrach plate, beam clamps (no hot work): $300–1,500 materials.
- 2 fitters x 4–8 h at height with a MEWP or harness at $80–120/h: $650–1,900.
- Engineering check of catwalk loading and vibration: $500–1,500, amortized over several brackets.

Vibration isolation from catwalk foot traffic matters. A scanner such as the RTC360, which has an IMU but no compensator, needs a rigid mount during the 25–100 s scan.

---

## 7. Low-cost fixed lidar for coarse search

| Spec | **Livox Mid-360** | **Ouster OS1 (Rev7)** | **Ouster OS0 (Rev7 / gen 7)** |
|---|---|---|---|
| Datasheet | https://www.livoxtech.com/mid-360/specs | https://cdn.shopify.com/s/files/1/0400/1752/6943/files/datasheet-rev7-v3p0-os1.pdf (rev 06/26/2023) | https://docs.clearpathrobotics.com/docs_robots/accessories/sensors/lidar_3d/ouster (integrator summary) |
| FOV | H 360°, V -7°~52° (59°) | V 45° (+22.5° to -22.5°), H 360° | V ±45° (90°), H 360° |
| Range | 40 m @ 10%, 70 m @ 80% (100 klx); min 0.1 m | 90 m @ 10%, 170 m @ 80% (>90% detection prob., 100 klx); min 0.5 m | Clearpath summary: 15 m @ 10%, 45 m @ 80%; min 0.3 m. A third-party summary says 35 m @ 10%; the sources conflict, so check Ouster's OS0 sheet. |
| Points/s | 200,000 (first return) | 1,310,720 (32 ch) / 2,621,440 (64 ch) / 5,242,880 (128 ch) | up to 5,242,880 (128 ch) per Rev7 sheet (snippet) |
| Range precision | ≤ 2 cm @ 10 m (1σ), ≤ 3 cm @ 0.2 m; angular < 0.15° | Min ±0.5 cm, max ±3 cm (1σ, 1024@10 Hz) | ±3 cm (Clearpath summary) |
| Other | 905 nm; IP67; 6.5 W; 265 g; 65x65x60 mm; built-in IMU (ICM40609); -20 to 55 °C | 865 nm, class 1; IP68/IP69K; 10/20 Hz | – |
| Price | **$749** launch price; **$979** Livox list (2026, news) (snippets) | **€17,424 incl. tax** OS1-64 Rev7 (RobotShop EU) (snippet) | **$18,000** OS0-128 / $6,000 OS0-32 (Jan 2020 launch press release) |
| Price source | https://dronexl.co/2026/09/21/livox-mid-360l-lidar-half-point-rate-robots/ ; https://livoxtech.com/mid-360 | https://eu.robotshop.com/products/ouster-os1-64-rev-6-mid-range-lidar-sensor | https://www.businesswire.com/news/home/20200106005289/en/Ouster-Releases-New-Ultra-Wide-View-OS0-Lidar |

Ouster now ships a Rev8 "native colour" OS family (https://ouster.com/rev7), so Rev7 prices may be clearance or legacy.

[EST] Coverage note: in an 80 x 72 x 24 m hangar, a Mid-360 at 40 m on 10% targets reaches the far wall only from near the centre. Its 2 cm noise is fine for coarse aircraft and obstacle localization but not for inspection-grade capture.

---

## Caveats

- Scan durations are full-dome, scan-only figures unless stated. Leica gives them as estimated MM:SS in its user manuals. FARO gives "time until the scanner can be moved". The two are not strictly comparable.
- The RTC360 manual table pairing (resolution to duration) and the albedo-row assignment were inferred from scrambled text extraction. Both are consistent with the datasheet and the dealer figures.
- Snippet-only prices (marked) came from search-engine extracts of pages that blocked re-fetching. Confirm them before use.
- Spot payload: 14 kg is the rated limit (developer docs); 20.43 kg is a "max recommended" figure in the current support spec. RTC360 (5.35 kg + 0.68 kg batteries) fits within 14 kg with its mount kit.
