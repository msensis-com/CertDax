# Changelog

## v5.2.7 — 2026-08-08

### ✨ Features
- feat(ui): add english security patch tooltip message (8202885f5)
- feat(ui): show subtle security patch hint above update notice (b89521798)

### 🏗️ Chores & maintenance
- chore(email): migrate legacy update template wording (d3b13986e)
- chore(email): soften update alert wording in english (1d0448460)
- ci(queue): avoid pending deadlocks and exempt nightly checks (feedc6ed8)
- ci(security): keep nightly cve check green with alerting (fa2f27067)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v5.2.6...v5.2.7)

---


## v5.2.6 — 2026-08-08

### 🏗️ Chores & maintenance
- ci(security): auto-tag rebuild on nightly fixable CVEs (eed2ae92e)
- ci(security): add nightly hard-fail patch availability check (c50791a1f)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v4.0.7...v5.2.6)

---


## v4.0.7 — 2026-08-08

### 🏗️ Chores & maintenance
- ci(queue): clean up queue gate script (54b9d99b3)
- ci(queue): serialize pipelines with global wait gate (bd697a91d)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v4.0.6...v4.0.7)

---


## v4.0.3 — 2026-07-13

### 🏗️ Chores & maintenance
- ci(cve-scan): show canonical release tag in CVE report, not the retry rebuild tag (0e11d4ab6)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v4.0.2...v4.0.3)

---


## v4.0.2 — 2026-07-13

### 🐛 Fixes
- fix(openbao-activity): scope list and export to the last 24h (d06b41217)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v4.0.1...v4.0.2)

---


## v4.0.1 — 2026-07-13

### 🐛 Fixes
- fix(scheduler): reclaim expired distributed locks with naive timestamps (5eeeb6625)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v4.0.0...v4.0.1)

---


## v4.0.0 — 2026-07-10

### 🐛 Fixes
- fix(security): enforce group ownership on all cross-referenced resources (IDOR) (64fcab940)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v3.4.24...v4.0.0)

---


## v3.4.24 — 2026-07-10

### 🐛 Fixes
- fix(certificates): enforce group visibility on PEM and PFX downloads (5b7731cdb)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v3.4.23...v3.4.24)

---


## v3.4.23 — 2026-07-10

### 🐛 Fixes
- fix(version): derive backend version from APP_VERSION build-arg (a646420df)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v3.4.22...v3.4.23)

---


## v3.4.22 — 2026-07-10

### 🏗️ Chores & maintenance
- ci(helm): clean chart dir before packaging to stop re-uploading stale versions (ce5f7fa9e)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v3.4.21...v3.4.22)

---


## v3.4.21 — 2026-07-10

### 🔧 Other changes
- vex(cve): suppress perl-base + ecdsa CVEs by real CVE ID (ea5b66740)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v3.4.20...v3.4.21)

---


## v3.4.20 — 2026-07-10

### 🏗️ Chores & maintenance
- ci(cve): report-only gate + local OpenVEX suppression (0f42e71cf)
- build(backend): drop curl + libpq-dev from runtime image, python healthcheck (f49b56862)
- ci(scan): only block release on fixable CVEs; report unfixable ones (355968a95)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v3.4.19...v3.4.20)

---


## v3.4.14 — 2026-07-10

### 🐛 Fixes
- fix: show ARI timestamps in configured timezone (76aa5b18d)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v3.4.13...v3.4.14)

---


## v3.4.13 — 2026-07-10

### 🐛 Fixes
- fix: normalize ARI timestamps and lock acquisition (306276d8d)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v3.4.12...v3.4.13)

---


## v3.4.12 — 2026-07-10

### 🐛 Fixes
- fix: restore ARI diagnostics and certificate downloads (af6949277)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v3.4.11...v3.4.12)

---


## v3.4.11 — 2026-07-09

### 🔧 Other changes
- Return certificate subject fields from issued PEM in API (36207046e)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v3.4.10...v3.4.11)

---


## v3.4.10 — 2026-07-09

### 🔧 Other changes
- Hide DV subject fields not present in issued certificate (c983fc85c)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v3.4.9...v3.4.10)

---


## v3.4.9 — 2026-07-09

### 🔧 Other changes
- Fix ARI certID serial encoding for MSB-set serials (b93aba7bd)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v3.4.8...v3.4.9)

---


## v3.4.8 — 2026-07-09

### 🔧 Other changes
- Fix ARI lookup resiliency when CA support probe is stale (29875d03b)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v3.4.7...v3.4.8)

---


## v3.4.7 — 2026-07-09

### 🔧 Other changes
- Expose ARI sync diagnostics in API and UI (c03251c81)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v3.4.6...v3.4.7)

---


## v3.4.6 — 2026-07-09

### 🔧 Other changes
- Document ARI renewal window fields in API dashboard (238fea3e7)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v3.4.5...v3.4.6)

---


## v3.4.5 — 2026-07-09

### 🔧 Other changes
- Add persisted ARI jitter scheduling and preserve modified timestamps (cc631a415)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v3.4.4...v3.4.5)

---


## v3.4.4 — 2026-07-09

### 🔧 Other changes
- Persist ARI state in DB and add fast ARI sync job (71d5eb30a)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v3.4.3...v3.4.4)

---


## v3.4.3 — 2026-07-09

### 🔧 Other changes
- Move ARI lookups to background cache for faster page loads (32c39862e)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v3.4.2...v3.4.3)

---


## v3.4.2 — 2026-07-09

### 🔧 Other changes
- Hide auto-renew edit when ARI window is active (9a3b0ca00)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v3.4.1...v3.4.2)

---


## v3.4.1 — 2026-07-09

### 🔧 Other changes
- Enforce mandatory auto-renew for ARI-capable CAs (69f76fc9d)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v3.4.0...v3.4.1)

---


## v3.4.0 — 2026-07-09

### ✨ Features
- feat(acme): add ARI-compatible renewals and ARI visibility (c8c2afe7e)
- feat: notes on self-signed certs and certbot-style separate PEM deploy format (9db0180d2)
- feat(certificates): add notes with author attribution (b24cedc12)

### 🐛 Fixes
- fix(deployments): show deployed file paths for pem-files format (feab919c9)

### 🔧 Other changes
- Allow clearing renewal threshold field while editing (bde42a5e1)
- Use configured renewal threshold default in forms and scheduler (400543063)
- Fix JSX structure in Settings.tsx renewal threshold field (17d55bfb5)
- Add configurable certificate renewal threshold days setting (b354a7e39)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v3.0.6...v3.4.0)

---


## v3.3.1 — 2026-07-08

### 🐛 Fixes
- fix(deployments): show deployed file paths for pem-files format (feab919c9)

### 🔧 Other changes
- Set version to v3.3.0 [skip ci] (1a63d030a)

### 🏗️ Chores & maintenance
- docs(changelog): v3.3.0 [skip ci] (3b667a219)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v3.3.0...v3.3.1)

---


## v3.3.0 — 2026-07-08

### ✨ Features
- feat: notes on self-signed certs and certbot-style separate PEM deploy format (9db0180d2)

### 🔧 Other changes
- Set version to v3.2.0 [skip ci] (115782a74)

### 🏗️ Chores & maintenance
- docs(changelog): v3.2.0 [skip ci] (bfc1b2eef)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v3.2.0...v3.3.0)

---


## v3.2.0 — 2026-07-08

### ✨ Features
- feat(certificates): add notes with author attribution (b24cedc12)

### 🔧 Other changes
- Set version to v3.1.2 [skip ci] (5ecbb9267)

### 🏗️ Chores & maintenance
- docs(changelog): v3.1.2 [skip ci] (a4e1d0c84)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v3.1.2...v3.2.0)

---


## v3.1.2 — 2026-07-07

### 🔧 Other changes
- Allow clearing renewal threshold field while editing (bde42a5e1)
- Set version to v3.1.1 [skip ci] (0a2384f6b)

### 🏗️ Chores & maintenance
- docs(changelog): v3.1.1 [skip ci] (07b550866)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v3.1.1...v3.1.2)

---


## v3.1.1 — 2026-07-07

### 🔧 Other changes
- Use configured renewal threshold default in forms and scheduler (400543063)
- Set version to v3.1.0 [skip ci] (3be394c9d)

### 🏗️ Chores & maintenance
- docs(changelog): v3.1.0 [skip ci] (87f92c87f)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v3.1.0...v3.1.1)

---


## v3.1.0 — 2026-07-07

### 🔧 Other changes
- Fix JSX structure in Settings.tsx renewal threshold field (17d55bfb5)
- Add configurable certificate renewal threshold days setting (b354a7e39)
- Set version to v3.0.6 [skip ci] (db7fcd267)
- Set version to v3.0.5 [skip ci] (65f95af23)
- Set version to v3.0.4 [skip ci] (d862e4852)
- Set version to v3.0.3 [skip ci] (516ecbb9f)
- Set version to v3.0.2 [skip ci] (453e1041d)
- Set version to v3.0.1 [skip ci] (4a7201b55)
- Set version to v3.0.0 [skip ci] (7edf4a5e7)
- Set version to v2.48.10 [skip ci] (593cb01a4)
- Set version to v2.48.9 [skip ci] (f4f03b905)
- Set version to v2.48.8 [skip ci] (a43d8316d)
- Set version to v2.48.7 [skip ci] (3f108b520)
- Set version to v2.48.6 [skip ci] (4fc0a607c)
- Set version to v2.48.5 [skip ci] (fe09b7f77)
- Set version to v2.48.4 [skip ci] (fe76fbc3e)
- Set version to v2.48.3 [skip ci] (3e55fc412)
- Set version to v2.48.2 [skip ci] (d88e7acba)
- Set version to v2.48.1 [skip ci] (084e66271)
- Set version to v2.48.0 [skip ci] (addd52535)
- Set version to v2.47.5 [skip ci] (cd751cb9a)
- Set version to v2.47.4 [skip ci] (a1c60241a)
- Set version to v2.47.3 [skip ci] (b38c1b841)
- Set version to v2.47.2 [skip ci] (fd549017c)
- Set version to v2.47.1 [skip ci] (5c4cdcfa2)
- Set version to v2.47.0 [skip ci] (76257c9ff)
- Set version to v2.46.0 [skip ci] (e9e287712)
- Set version to v2.45.0 [skip ci] (03fe4d341)
- Set version to v2.44.0 [skip ci] (4d79fa192)
- Set version to v2.43.0 [skip ci] (0e0f8cbb6)
- Set version to v2.42.9 [skip ci] (b22d41704)
- Set version to v2.42.8 [skip ci] (a8f45ff14)
- Set version to v2.42.7 [skip ci] (542153187)
- Set version to v2.42.6 [skip ci] (f629395d4)
- Set version to v2.42.5 [skip ci] (998088d14)
- Set version to v2.42.4 [skip ci] (fd8cec00a)
- Set version to v2.42.3 [skip ci] (0a41cb013)
- Set version to v2.42.2 [skip ci] (3352f394a)
- Set version to v2.42.1 [skip ci] (d92a6750f)
- Set version to v2.42.0 [skip ci] (7956a814a)
- Set version to v2.41.2 [skip ci] (1b7bd92a7)
- Set version to v2.41.1 [skip ci] (a616fcb54)
- Set version to v2.41.0 [skip ci] (7d5ba3795)
- Set version to v1.1.10 [skip ci] (1f3c32d19)
- Set version to v0.1.1 [skip ci] (c3c8301da)
- Set version to v2.40.0 [skip ci] (27772ddc1)
- Set version to v2.39.0 [skip ci] (a51120919)
- Add new file (d68baf165)
- Set version to v2.38.2 [skip ci] (9e586cc45)
- Set version to v2.38.1 [skip ci] (6b05da249)
- Set version to v2.38.0 [skip ci] (91902d4b0)
- Set version to v2.37.0 [skip ci] (ff4351b51)
- Set version to v2.36.4 [skip ci] (c7d702dae)
- Set version to v2.36.3 [skip ci] (4c87fef14)
- Set version to v2.36.2 [skip ci] (c0f1e185a)
- Set version to v2.36.1 [skip ci] (811fb1d38)
- Set version to v2.36.0 [skip ci] (33d44c2c4)
- Set version to v2.35.0 [skip ci] (e18163fd8)
- Set version to v2.34.1 [skip ci] (2bae069fc)
- Set version to v2.34.0 [skip ci] (bc5a611a2)
- Set version to v2.33.0 [skip ci] (288a3eeac)
- Set version to v2.32.2 [skip ci] (301793940)
- Set version to v2.32.1 [skip ci] (681844666)
- Set version to v2.32.0 [skip ci] (6a03d1a30)
- Set version to v2.31.0 [skip ci] (cf543dfb7)
- Set version to v2.30.4 [skip ci] (9ed343c01)
- Set version to v2.30.3 [skip ci] (62cc36488)
- Set version to v2.30.2 [skip ci] (74b6fa085)
- Set version to v2.30.1 [skip ci] (13918f0eb)
- Set version to v2.30.0 [skip ci] (5d41701ef)
- Set version to v2.29.1 [skip ci] (f31fd345e)
- Set version to v2.29.0 [skip ci] (518b42061)
- Set version to v2.28.4 [skip ci] (07845f3ab)
- Set version to v2.28.3 [skip ci] (c2b53d1dd)
- Set version to v2.28.2 [skip ci] (b883030c2)
- Set version to v2.28.1 [skip ci] (dce9ce671)
- Set version to v2.28.0 [skip ci] (aff63c218)
- Set version to v2.27.3 [skip ci] (a1ba50f92)
- Set version to v2.27.2 [skip ci] (b1d68f9b1)
- Set version to v2.27.1 [skip ci] (111ccfbc1)
- Set version to v2.27.0 [skip ci] (90681766f)
- Set version to v2.26.8 [skip ci] (323a5cee6)
- Set version to v2.26.7 [skip ci] (5116c0245)
- Set version to v2.26.6 [skip ci] (b4538ae00)
- Set version to v2.26.5 [skip ci] (05b380518)
- Set version to v2.26.4 [skip ci] (34689c473)
- Set version to v2.26.3 [skip ci] (1b0081614)
- Set version to v2.26.2 [skip ci] (de96b2468)
- Set version to v2.26.1 [skip ci] (3ec6ef053)
- Set version to v2.26.0 [skip ci] (07dedfd4a)
- Set version to v2.25.0 [skip ci] (2430fa7ab)
- Set version to v2.24.0 [skip ci] (1483b33ac)
- Set version to v2.23.5 [skip ci] (78e12c9e0)
- Set version to v2.23.4 [skip ci] (1620d1724)
- Set version to v2.23.3 [skip ci] (ea576a690)
- Set version to v2.23.2 [skip ci] (3633610b9)
- Set version to v2.23.1 [skip ci] (fbe3d195e)
- Set version to v2.23.0 [skip ci] (c93287f68)
- Set version to v2.22.2 [skip ci] (bdd100696)
- Set version to v2.22.1 [skip ci] (d786bb162)
- Set version to v2.22.0 [skip ci] (a45629a15)
- Set version to v2.21.1 [skip ci] (baa962d36)
- Set version to v2.21.0 [skip ci] (15b24d750)
- Set version to v2.20.2 [skip ci] (1ffa7c2e1)
- Set version to v2.20.1 [skip ci] (4dd00cd68)
- Set version to v2.20.0 [skip ci] (9b90f4bad)
- Set version to v2.19.0 [skip ci] (f3f922c10)
- Set version to v2.18.3 [skip ci] (ec6ec172f)
- Set version to v2.18.2 [skip ci] (959ff6671)
- Set version to v2.18.1 [skip ci] (efabdb26d)
- Set version to v2.18.0 [skip ci] (b32728e41)
- Set version to v2.17.10 [skip ci] (1a4ac4a5d)
- Set version to v2.17.10 [skip ci] (c4b97d52d)
- Set version to v2.17.9 [skip ci] (f817b8868)
- Set version to v2.17.8 [skip ci] (698642f45)
- Set version to v2.17.7 [skip ci] (fbc76723f)
- Set version to v2.17.6 [skip ci] (0a51e35c6)
- Set version to v2.17.5 [skip ci] (3974c2bbb)
- Set version to v2.17.4 [skip ci] (01a633581)
- Set version to v2.17.3 [skip ci] (414b19010)
- Set version to v2.17.2 [skip ci] (1a2934a19)
- Set version to v2.17.1 [skip ci] (8050a2489)
- Set version to v2.17.0 [skip ci] (6809ab163)
- Set version to v2.16.0 [skip ci] (bf327d511)
- Set version to v2.15.1 [skip ci] (d8ddc142b)
- Set version to v2.15.0 [skip ci] (0634f4e03)
- Set version to v2.14.0 [skip ci] (4ac0b130b)
- Set version to v2.13.6 [skip ci] (921464000)
- Set version to v2.13.5 [skip ci] (cea452899)
- Set version to v2.13.4 [skip ci] (c72269bd4)
- Set version to v2.13.3 [skip ci] (ab8efb4e1)
- Set version to v2.13.2 [skip ci] (22c02b51a)
- Set version to v2.13.1 [skip ci] (823e08faf)
- Set version to v2.13.0 [skip ci] (108d1ac66)
- Set version to v2.12.1 [skip ci] (4af2a2dfe)
- Set version to v2.12.0 [skip ci] (43d840928)
- Set version to v2.11.0 [skip ci] (507bf8aab)
- Set version to v2.10.3 [skip ci] (baedae4eb)
- Set version to v2.10.2 [skip ci] (96b2ba11c)
- Set version to v2.10.1 [skip ci] (cb67c5db6)
- Set version to v2.10.0 [skip ci] (58511efb5)
- Set version to v2.9.3 [skip ci] (829d19ba1)
- Set version to v2.9.2 [skip ci] (4f6866d89)
- Set version to v2.9.1 [skip ci] (dd06e776d)
- Set version to v2.9.0 [skip ci] (0dc3b1332)
- Set version to v2.8.3 [skip ci] (5d5045e6c)

### 🏗️ Chores & maintenance
- docs(changelog): v3.0.6 [skip ci] (2b5c26125)
- docs(changelog): v3.0.5 [skip ci] (0444bf198)
- docs(changelog): v3.0.4 [skip ci] (c27ec6216)
- docs(changelog): v3.0.3 [skip ci] (7f8607ac6)
- docs(changelog): v3.0.2 [skip ci] (cdb1be599)
- docs(changelog): v3.0.1 [skip ci] (aae13401a)
- docs(changelog): v3.0.0 [skip ci] (25262328c)
- chore(go): weekly dependency + builder bump for kubernetes-operator [skip ci] (3c22615a2)
- chore(go): weekly dependency + builder bump for kubernetes-operator certdax-acme-server [skip ci] (93ea8a71c)
- chore(go): weekly dependency + builder bump for kubernetes-operator certdax-acme-server [skip ci] (6cb01cdb9)
- docs(changelog): v2.48.10 [skip ci] (8c5968348)
- docs(changelog): v2.48.9 [skip ci] (3d2dfdb85)
- docs(changelog): v2.48.8 [skip ci] (3af16df50)
- docs(changelog): v2.48.7 [skip ci] (cf5bff94d)
- docs(changelog): v2.48.6 [skip ci] (610a99981)
- docs(changelog): v2.48.5 [skip ci] (fc76c09ba)
- docs(changelog): v2.48.4 [skip ci] (c1f2a6600)
- docs(changelog): v2.48.3 [skip ci] (48bf43d7d)
- docs(changelog): v2.48.2 [skip ci] (18a03d2d9)
- chore(go): weekly dependency + builder bump for kubernetes-operator agent certdax-acme-server [skip ci] (585e9b292)
- docs(changelog): v2.48.1 [skip ci] (9f32e7429)
- chore(go): weekly dependency + builder bump for kubernetes-operator [skip ci] (7c3bfa245)
- docs(changelog): v2.48.0 [skip ci] (bf053ba88)
- docs(changelog): v2.47.5 [skip ci] (8f7750b10)
- docs(changelog): v2.47.4 [skip ci] (2893615b3)
- docs(changelog): v2.47.3 [skip ci] (bf4cd1772)
- docs(changelog): v2.47.2 [skip ci] (94a2598ce)
- docs(changelog): v2.47.1 [skip ci] (a7b427e39)
- docs(changelog): v2.47.0 [skip ci] (37f1ca570)
- docs(changelog): v2.46.0 [skip ci] (86d20a14e)
- docs(changelog): v2.45.0 [skip ci] (75359819a)
- docs(changelog): v2.44.0 [skip ci] (866da4b98)
- docs(changelog): v2.43.0 [skip ci] (4f74b5233)
- docs(changelog): v2.42.9 [skip ci] (2d48b2133)
- docs(changelog): v2.42.8 [skip ci] (30b89c69a)
- docs(changelog): v2.42.7 [skip ci] (06c89b23d)
- docs(changelog): v2.42.6 [skip ci] (845787983)
- docs(changelog): v2.42.5 [skip ci] (355a998ec)
- docs(changelog): v2.42.4 [skip ci] (66ec7a5ae)
- docs(changelog): v2.42.3 [skip ci] (c41bfbf9b)
- docs(changelog): v2.42.2 [skip ci] (051ec85fb)
- docs(changelog): v2.42.1 [skip ci] (71e976e93)
- docs(changelog): v2.42.0 [skip ci] (1918c8802)
- chore(go): weekly dependency + builder bump for kubernetes-operator [skip ci] (32db59b05)
- chore(go): weekly dependency + builder bump for kubernetes-operator agent certdax-acme-server [skip ci] (986c52baf)
- chore(go): weekly dependency + builder bump for kubernetes-operator [skip ci] (a175d93d2)
- docs(changelog): v2.41.2 [skip ci] (caf3c0570)
- chore(go): weekly dependency + builder bump for kubernetes-operator agent certdax-acme-server [skip ci] (66782eaa7)
- docs(changelog): v2.41.1 [skip ci] (94b094a34)
- docs(changelog): v2.41.0 [skip ci] (ece0a20cb)
- docs(changelog): v2.40.0 [skip ci] (4865db260)
- docs(changelog): v2.39.0 [skip ci] (955301166)
- docs(changelog): v2.38.2 [skip ci] (21535a623)
- docs(changelog): v2.38.1 [skip ci] (04e068a0c)
- docs(changelog): v2.38.0 [skip ci] (dbf5a2dcf)
- docs(changelog): v2.37.0 [skip ci] (3c01ef792)
- docs(changelog): v2.36.4 [skip ci] (1bd7d368f)
- docs(changelog): v2.36.3 [skip ci] (86ee51976)
- docs(changelog): v2.36.2 [skip ci] (da722a047)
- docs(changelog): v2.36.1 [skip ci] (d9aeeb66f)
- docs(changelog): v2.36.0 [skip ci] (1dab73642)
- docs(changelog): v2.35.0 [skip ci] (53a55fc7f)
- docs(changelog): v2.34.1 [skip ci] (e25f9b8fa)
- docs(changelog): v2.34.0 [skip ci] (4c4f15dc3)
- docs(changelog): v2.33.0 [skip ci] (a6d720045)
- docs(changelog): v2.32.2 [skip ci] (ea8fd2f46)
- docs(changelog): v2.32.1 [skip ci] (a0407e524)
- docs(changelog): v2.32.0 [skip ci] (02ff407db)
- docs(changelog): v2.31.0 [skip ci] (7b8b07a89)
- docs(changelog): v2.30.4 [skip ci] (67b9234c2)
- docs(changelog): v2.30.3 [skip ci] (d81104350)
- docs(changelog): v2.30.2 [skip ci] (157144021)
- docs(changelog): v2.30.1 [skip ci] (855dc161e)
- docs(changelog): v2.30.0 [skip ci] (12aa20efc)
- docs(changelog): v2.29.1 [skip ci] (5d9d40619)
- docs(changelog): v2.29.0 [skip ci] (1528090d0)
- docs(changelog): v2.28.4 [skip ci] (a5d775762)
- docs(changelog): v2.28.3 [skip ci] (098968a11)
- docs(changelog): v2.28.2 [skip ci] (b37ce7842)
- docs(changelog): v2.28.1 [skip ci] (582e31655)
- docs(changelog): v2.28.0 [skip ci] (73af849cb)
- docs(changelog): v2.27.3 [skip ci] (1a099ed46)
- docs(changelog): v2.27.2 [skip ci] (d659008dd)
- docs(changelog): v2.27.1 [skip ci] (aed301305)
- docs(changelog): v2.27.0 [skip ci] (824072dad)
- docs(changelog): v2.26.8 [skip ci] (21856519e)
- docs(changelog): v2.26.7 [skip ci] (d8a1f642d)
- docs(changelog): v2.26.6 [skip ci] (471127b46)
- docs(changelog): v2.26.5 [skip ci] (b6b404ddd)
- docs(changelog): v2.26.4 [skip ci] (4378bdd99)
- docs(changelog): v2.26.3 [skip ci] (44db188af)
- docs(changelog): v2.26.2 [skip ci] (87ff2eb53)
- docs(changelog): v2.26.1 [skip ci] (8701e7a2f)
- docs(changelog): v2.26.0 [skip ci] (b0ac6a0f7)
- docs(changelog): v2.25.0 [skip ci] (3e7cd05e3)
- docs(changelog): v2.24.0 [skip ci] (d2ca00cbf)
- docs(changelog): v2.23.5 [skip ci] (14137a048)
- docs(changelog): v2.23.4 [skip ci] (bcba664ff)
- docs(changelog): v2.23.3 [skip ci] (412c235dd)
- docs(changelog): v2.23.2 [skip ci] (bf05171a4)
- docs(changelog): v2.23.1 [skip ci] (9e4c42fbd)
- docs(changelog): v2.23.0 [skip ci] (1e6042900)
- docs(changelog): v2.22.2 [skip ci] (d7d216e4b)
- docs(changelog): v2.22.1 [skip ci] (40f4d76c3)
- docs(changelog): v2.22.0 [skip ci] (2736704f1)
- docs(changelog): v2.21.1 [skip ci] (c1fed5f4d)
- docs(changelog): v2.21.0 [skip ci] (7dfb4700c)
- docs(changelog): v2.20.2 [skip ci] (0257e66dc)
- docs(changelog): v2.20.1 [skip ci] (c62d4acd1)
- docs(changelog): v2.20.0 [skip ci] (529d5e2e4)
- docs(changelog): v2.19.0 [skip ci] (1c51b1a81)
- docs(changelog): v2.18.3 [skip ci] (d40ae4f95)
- docs(changelog): v2.18.2 [skip ci] (4e213b040)
- docs(changelog): v2.18.1 [skip ci] (636179cf1)
- docs(changelog): v2.18.0 [skip ci] (fb7b9c129)
- docs(changelog): v2.17.10 [skip ci] (d993cc253)
- docs(changelog): v2.17.10 [skip ci] (7d3760bdb)
- docs(changelog): v2.17.9 [skip ci] (e40c0672b)
- docs(changelog): v2.17.8 [skip ci] (a7001c955)
- docs(changelog): v2.17.7 [skip ci] (b224b7bea)
- docs(changelog): v2.17.6 [skip ci] (dbb04413d)
- docs(changelog): v2.17.5 [skip ci] (088bc14c9)
- docs(changelog): v2.17.4 [skip ci] (3aca92784)
- docs(changelog): v2.17.3 [skip ci] (785b21b9c)
- docs(changelog): v2.17.2 [skip ci] (fee9bc93f)
- docs(changelog): v2.17.1 [skip ci] (8c1e69bc5)
- docs(changelog): v2.17.0 [skip ci] (d4dc26222)
- docs(changelog): v2.16.0 [skip ci] (3a6aeb552)
- docs(changelog): v2.15.1 [skip ci] (f50892f6d)
- docs(changelog): v2.15.0 [skip ci] (1f3e4cdfc)
- docs(changelog): v2.14.0 [skip ci] (84f9ae942)
- docs(changelog): v2.13.6 [skip ci] (b414323ce)
- docs(changelog): v2.13.5 [skip ci] (f0318b00d)
- docs(changelog): v2.13.4 [skip ci] (0dc0aea36)
- docs(changelog): v2.13.3 [skip ci] (addef1287)
- docs(changelog): v2.13.2 [skip ci] (9b42d4bb6)
- docs(changelog): v2.13.1 [skip ci] (3505e24cf)
- docs(changelog): v2.13.0 [skip ci] (4d2403537)
- docs(changelog): v2.12.1 [skip ci] (0b1d24674)
- docs(changelog): v2.12.0 [skip ci] (6ea47e20c)
- docs(changelog): v2.11.0 [skip ci] (4fa94d7a8)
- docs(changelog): v2.10.3 [skip ci] (4d9bbed45)
- docs(changelog): v2.10.2 [skip ci] (3cec6ad34)
- docs(changelog): v2.10.1 [skip ci] (e8da4ded8)
- docs(changelog): v2.10.0 [skip ci] (db8f0ad0f)
- docs(changelog): v2.9.3 [skip ci] (cf13fa9cd)
- docs(changelog): v2.9.2 [skip ci] (a5b0c1ca6)
- docs(changelog): v2.9.1 [skip ci] (b0423dad3)
- docs(changelog): v2.9.0 [skip ci] (a949b649d)
- docs(changelog): v2.8.3 [skip ci] (d614b8bae)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v3.0.6...v3.1.0)

---


## v3.0.6 — 2026-07-07

### ✨ Features
- feat: add operator-friendly hints to RFC 2136 UPDATE errors (cf3021b49)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v3.0.5...v3.0.6)

---


## v3.0.5 — 2026-07-07

### 🐛 Fixes
- fix: unpack udp_with_fallback tuple in RFC 2136 provider (9eb3c92e2)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v3.0.4...v3.0.5)

---


## v3.0.4 — 2026-07-07

### 🐛 Fixes
- fix: resolve RFC 2136 nameserver hostname to IP before UDP query (bd2116137)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v3.0.3...v3.0.4)

---


## v3.0.3 — 2026-07-07

### 🐛 Fixes
- fix: use dns.tsigkeyring.from_text for RFC 2136 TSIG signing (709debcb7)
- fix: correct TSIG keyring usage in RFC 2136 provider (c07db02e5)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v3.0.2...v3.0.3)

---


## v3.0.2 — 2026-07-07

### 🐛 Fixes
- fix: restrict domain ownership verification to external acme-dns only (74bff5898)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v3.0.1...v3.0.2)

---


## v3.0.1 — 2026-07-07

### 🐛 Fixes
- fix: disable password manager auto-fill on DNS provider secret fields (91aead580)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v3.0.0...v3.0.1)

---


## v3.0.0 — 2026-07-07

### ✨ Features
- feat: add Technitium DNS and generic RFC 2136 (nsupdate/TSIG) DNS providers (fac6b31bb)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.48.10...v3.0.0)

---


## v2.48.10 — 2026-06-11

### 🔧 Other changes
- Make heartbeat the single source of connectivity state (6d3d12239)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.48.9...v2.48.10)

---


## v2.48.9 — 2026-06-11

### 🔧 Other changes
- Debounce agent connectivity warnings after 3 failures (5d6949396)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.48.8...v2.48.9)

---


## v2.48.8 — 2026-06-11

### 🔧 Other changes
- Add time, agent, and type filters to Agent Logs (6960e7fa9)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.48.7...v2.48.8)

---


## v2.48.7 — 2026-06-11

### 🔧 Other changes
- Simplify Agent Logs agent search with inline suggestions (82517b30b)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.48.6...v2.48.7)

---


## v2.48.6 — 2026-06-11

### 🔧 Other changes
- Polish Agent Logs agent picker and responsive layout (563f5c601)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.48.5...v2.48.6)

---


## v2.48.5 — 2026-06-11

### 🔧 Other changes
- Improve Agent Logs sorting and add show-all toggle (36b4c0791)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.48.4...v2.48.5)

---


## v2.48.4 — 2026-06-11

### 🔧 Other changes
- Improve cve-scan with one-time rebuild and rescan (dc1f68c58)
- Add all-agent highlights mode and English copy for Agent Logs (41e7a1a29)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.48.3...v2.48.4)

---


## v2.48.3 — 2026-06-11

### 🔧 Other changes
- Fix Vault lookup-self method to match read ACL (770c09d5e)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.48.2...v2.48.3)

---


## v2.48.2 — 2026-06-11

### 🔧 Other changes
- Add Agent Logs dashboard and extend backend log retention (e5cb12102)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.48.1...v2.48.2)

---


## v2.48.1 — 2026-06-11

### 🔧 Other changes
- Harden agent Vault token renewal and migrate to periodic tokens (a47670324)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.48.0...v2.48.1)

---


## v2.48.0 — 2026-06-07

### ✨ Features
- feat(oidc): fetch and set profile picture from external IDP (Microsoft Entra, Keycloak, Authentik) (6d1ac7466)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.47.5...v2.48.0)

---


## v2.47.5 — 2026-06-07

### 🐛 Fixes
- fix(users): remove stray hover background on user row (195dcb962)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.47.4...v2.47.5)

---


## v2.47.4 — 2026-06-07

### 🐛 Fixes
- fix(users): make user details columns open profile (3a0ed12d8)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.47.3...v2.47.4)

---


## v2.47.3 — 2026-06-07

### 🐛 Fixes
- fix(users): keep avatar position fixed by absolutely positioning hover button (f45a43f93)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.47.2...v2.47.3)

---


## v2.47.2 — 2026-06-07

### 🐛 Fixes
- fix(frontend): mobile UX polish for users and agent groups (1299cb201)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.47.1...v2.47.2)

---


## v2.47.1 — 2026-06-07

### 🐛 Fixes
- fix(users): improve profile panel trigger and remove bio hover tooltip (f0ddadef3)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.47.0...v2.47.1)

---


## v2.47.0 — 2026-06-07

### ✨ Features
- feat(users,auth): admin passkey reset, SSO MFA bypass, user detail panel (689b7b574)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.46.0...v2.47.0)

---


## v2.46.0 — 2026-06-07

### ✨ Features
- feat(users): show user bio to admins (0c60bb766)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.45.0...v2.46.0)

---


## v2.45.0 — 2026-06-07

### ✨ Features
- feat(auth): passwordless passkey login, fix totp_pending token, hide passkey UI over HTTP (373a50107)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.44.0...v2.45.0)

---


## v2.44.0 — 2026-06-07

### ✨ Features
- feat(profile): bio/about-me field, group display and Gravatar avatar (0110cb63b)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.43.0...v2.44.0)

---


## v2.43.0 — 2026-06-07

### ✨ Features
- feat(auth): optional passkey/WebAuthn login alongside TOTP (70fe91060)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.42.9...v2.43.0)

---


## v2.42.9 — 2026-06-07

### 🐛 Fixes
- fix(vault): prevent token-renewal deadlock and self-heal on 403 (bc87ac869)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.42.8...v2.42.9)

---


## v2.42.8 — 2026-06-04

### 🐛 Fixes
- fix(agent-enrolment): re-allow ttl param in Vault issue policy (cca9becbc)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.42.7...v2.42.8)

---


## v2.42.7 — 2026-06-04

### 🐛 Fixes
- fix(agent-install): clear stale state before re-enrol on upgrade (ab5a19e5e)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.42.6...v2.42.7)

---


## v2.42.6 — 2026-06-04

### 🐛 Fixes
- fix(auth): make TOTP verification window configurable (3a0eab28d)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.42.5...v2.42.6)

---


## v2.42.5 — 2026-06-04

### 🐛 Fixes
- fix(windows-agent): make service upgrade start more reliable (bd832515e)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.42.4...v2.42.5)

---


## v2.42.4 — 2026-06-04

### 🐛 Fixes
- fix(agent-logs): flush update logs before self-restart (2a8f765a7)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.42.3...v2.42.4)

---


## v2.42.3 — 2026-06-04

### 🐛 Fixes
- fix(agent-logs): refresh 48h history on tab switch (63cc476fc)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.42.2...v2.42.3)

---


## v2.42.2 — 2026-06-04

### ✨ Features
- feat(agent-logs): add 48h browser history with live default (75429b077)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.42.1...v2.42.2)

---


## v2.42.1 — 2026-06-04

### 🐛 Fixes
- fix(reports,agent): tighten report periods and relax agent cert ttl policy (3c9c3471f)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.42.0...v2.42.1)

---


## v2.42.0 — 2026-06-04

### 🐛 Fixes
- fix(auth): clear legacy pre-OpenBao TOTP enrolments so users re-enrol (848b202b4)
- fix(compose): drop deploy.restart_policy so backend actually restarts on reboot (9217e4f86)
- fix(openbao): drop mode option from audit stanza so existing installs can unseal (5630a5275)
- fix(openbao): don't abort the unseal supervisor on a single failed share (0caed3d2c)
- fix(openbao): auto-unseal after host reboot so the backend comes back online (d150c2792)

### 🏗️ Chores & maintenance
- docs: add Let's Encrypt via CertDax acme-dns (joohoi UUID mode) guide (fc20dbeaf)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.41.1...v2.42.0)

---


## v2.41.2 — 2026-05-11

### 🐛 Fixes
- fix(compose): drop deploy.restart_policy so backend actually restarts on reboot (9217e4f86)
- fix(openbao): drop mode option from audit stanza so existing installs can unseal (5630a5275)
- fix(openbao): don't abort the unseal supervisor on a single failed share (0caed3d2c)
- fix(openbao): auto-unseal after host reboot so the backend comes back online (d150c2792)

### 🔧 Other changes
- Set version to v2.41.1 [skip ci] (a616fcb54)
- Set version to v2.41.0 [skip ci] (7d5ba3795)
- Set version to v1.1.10 [skip ci] (1f3c32d19)
- Set version to v0.1.1 [skip ci] (c3c8301da)
- Set version to v2.40.0 [skip ci] (27772ddc1)
- Set version to v2.39.0 [skip ci] (a51120919)
- Add new file (d68baf165)
- Set version to v2.38.2 [skip ci] (9e586cc45)
- Set version to v2.38.1 [skip ci] (6b05da249)
- Set version to v2.38.0 [skip ci] (91902d4b0)
- Set version to v2.37.0 [skip ci] (ff4351b51)
- Set version to v2.36.4 [skip ci] (c7d702dae)
- Set version to v2.36.3 [skip ci] (4c87fef14)
- Set version to v2.36.2 [skip ci] (c0f1e185a)
- Set version to v2.36.1 [skip ci] (811fb1d38)
- Set version to v2.36.0 [skip ci] (33d44c2c4)
- Set version to v2.35.0 [skip ci] (e18163fd8)
- Set version to v2.34.1 [skip ci] (2bae069fc)
- Set version to v2.34.0 [skip ci] (bc5a611a2)
- Set version to v2.33.0 [skip ci] (288a3eeac)
- Set version to v2.32.2 [skip ci] (301793940)
- Set version to v2.32.1 [skip ci] (681844666)
- Set version to v2.32.0 [skip ci] (6a03d1a30)
- Set version to v2.31.0 [skip ci] (cf543dfb7)
- Set version to v2.30.4 [skip ci] (9ed343c01)
- Set version to v2.30.3 [skip ci] (62cc36488)
- Set version to v2.30.2 [skip ci] (74b6fa085)
- Set version to v2.30.1 [skip ci] (13918f0eb)
- Set version to v2.30.0 [skip ci] (5d41701ef)
- Set version to v2.29.1 [skip ci] (f31fd345e)
- Set version to v2.29.0 [skip ci] (518b42061)
- Set version to v2.28.4 [skip ci] (07845f3ab)
- Set version to v2.28.3 [skip ci] (c2b53d1dd)
- Set version to v2.28.2 [skip ci] (b883030c2)
- Set version to v2.28.1 [skip ci] (dce9ce671)
- Set version to v2.28.0 [skip ci] (aff63c218)
- Set version to v2.27.3 [skip ci] (a1ba50f92)
- Set version to v2.27.2 [skip ci] (b1d68f9b1)
- Set version to v2.27.1 [skip ci] (111ccfbc1)
- Set version to v2.27.0 [skip ci] (90681766f)
- Set version to v2.26.8 [skip ci] (323a5cee6)
- Set version to v2.26.7 [skip ci] (5116c0245)
- Set version to v2.26.6 [skip ci] (b4538ae00)
- Set version to v2.26.5 [skip ci] (05b380518)
- Set version to v2.26.4 [skip ci] (34689c473)
- Set version to v2.26.3 [skip ci] (1b0081614)
- Set version to v2.26.2 [skip ci] (de96b2468)
- Set version to v2.26.1 [skip ci] (3ec6ef053)
- Set version to v2.26.0 [skip ci] (07dedfd4a)
- Set version to v2.25.0 [skip ci] (2430fa7ab)
- Set version to v2.24.0 [skip ci] (1483b33ac)
- Set version to v2.23.5 [skip ci] (78e12c9e0)
- Set version to v2.23.4 [skip ci] (1620d1724)
- Set version to v2.23.3 [skip ci] (ea576a690)
- Set version to v2.23.2 [skip ci] (3633610b9)
- Set version to v2.23.1 [skip ci] (fbe3d195e)
- Set version to v2.23.0 [skip ci] (c93287f68)
- Set version to v2.22.2 [skip ci] (bdd100696)
- Set version to v2.22.1 [skip ci] (d786bb162)
- Set version to v2.22.0 [skip ci] (a45629a15)
- Set version to v2.21.1 [skip ci] (baa962d36)
- Set version to v2.21.0 [skip ci] (15b24d750)
- Set version to v2.20.2 [skip ci] (1ffa7c2e1)
- Set version to v2.20.1 [skip ci] (4dd00cd68)
- Set version to v2.20.0 [skip ci] (9b90f4bad)
- Set version to v2.19.0 [skip ci] (f3f922c10)
- Set version to v2.18.3 [skip ci] (ec6ec172f)
- Set version to v2.18.2 [skip ci] (959ff6671)
- Set version to v2.18.1 [skip ci] (efabdb26d)
- Set version to v2.18.0 [skip ci] (b32728e41)
- Set version to v2.17.10 [skip ci] (1a4ac4a5d)
- Set version to v2.17.10 [skip ci] (c4b97d52d)
- Set version to v2.17.9 [skip ci] (f817b8868)
- Set version to v2.17.8 [skip ci] (698642f45)
- Set version to v2.17.7 [skip ci] (fbc76723f)
- Set version to v2.17.6 [skip ci] (0a51e35c6)
- Set version to v2.17.5 [skip ci] (3974c2bbb)
- Set version to v2.17.4 [skip ci] (01a633581)
- Set version to v2.17.3 [skip ci] (414b19010)
- Set version to v2.17.2 [skip ci] (1a2934a19)
- Set version to v2.17.1 [skip ci] (8050a2489)
- Set version to v2.17.0 [skip ci] (6809ab163)
- Set version to v2.16.0 [skip ci] (bf327d511)
- Set version to v2.15.1 [skip ci] (d8ddc142b)
- Set version to v2.15.0 [skip ci] (0634f4e03)
- Set version to v2.14.0 [skip ci] (4ac0b130b)
- Set version to v2.13.6 [skip ci] (921464000)
- Set version to v2.13.5 [skip ci] (cea452899)
- Set version to v2.13.4 [skip ci] (c72269bd4)
- Set version to v2.13.3 [skip ci] (ab8efb4e1)
- Set version to v2.13.2 [skip ci] (22c02b51a)
- Set version to v2.13.1 [skip ci] (823e08faf)
- Set version to v2.13.0 [skip ci] (108d1ac66)
- Set version to v2.12.1 [skip ci] (4af2a2dfe)
- Set version to v2.12.0 [skip ci] (43d840928)
- Set version to v2.11.0 [skip ci] (507bf8aab)
- Set version to v2.10.3 [skip ci] (baedae4eb)
- Set version to v2.10.2 [skip ci] (96b2ba11c)
- Set version to v2.10.1 [skip ci] (cb67c5db6)
- Set version to v2.10.0 [skip ci] (58511efb5)
- Set version to v2.9.3 [skip ci] (829d19ba1)
- Set version to v2.9.2 [skip ci] (4f6866d89)
- Set version to v2.9.1 [skip ci] (dd06e776d)
- Set version to v2.9.0 [skip ci] (0dc3b1332)
- Set version to v2.8.3 [skip ci] (5d5045e6c)

### 🏗️ Chores & maintenance
- chore(go): weekly dependency + builder bump for kubernetes-operator agent certdax-acme-server [skip ci] (66782eaa7)
- docs: add Let's Encrypt via CertDax acme-dns (joohoi UUID mode) guide (fc20dbeaf)
- docs(changelog): v2.41.1 [skip ci] (94b094a34)
- docs(changelog): v2.41.0 [skip ci] (ece0a20cb)
- docs(changelog): v2.40.0 [skip ci] (4865db260)
- docs(changelog): v2.39.0 [skip ci] (955301166)
- docs(changelog): v2.38.2 [skip ci] (21535a623)
- docs(changelog): v2.38.1 [skip ci] (04e068a0c)
- docs(changelog): v2.38.0 [skip ci] (dbf5a2dcf)
- docs(changelog): v2.37.0 [skip ci] (3c01ef792)
- docs(changelog): v2.36.4 [skip ci] (1bd7d368f)
- docs(changelog): v2.36.3 [skip ci] (86ee51976)
- docs(changelog): v2.36.2 [skip ci] (da722a047)
- docs(changelog): v2.36.1 [skip ci] (d9aeeb66f)
- docs(changelog): v2.36.0 [skip ci] (1dab73642)
- docs(changelog): v2.35.0 [skip ci] (53a55fc7f)
- docs(changelog): v2.34.1 [skip ci] (e25f9b8fa)
- docs(changelog): v2.34.0 [skip ci] (4c4f15dc3)
- docs(changelog): v2.33.0 [skip ci] (a6d720045)
- docs(changelog): v2.32.2 [skip ci] (ea8fd2f46)
- docs(changelog): v2.32.1 [skip ci] (a0407e524)
- docs(changelog): v2.32.0 [skip ci] (02ff407db)
- docs(changelog): v2.31.0 [skip ci] (7b8b07a89)
- docs(changelog): v2.30.4 [skip ci] (67b9234c2)
- docs(changelog): v2.30.3 [skip ci] (d81104350)
- docs(changelog): v2.30.2 [skip ci] (157144021)
- docs(changelog): v2.30.1 [skip ci] (855dc161e)
- docs(changelog): v2.30.0 [skip ci] (12aa20efc)
- docs(changelog): v2.29.1 [skip ci] (5d9d40619)
- docs(changelog): v2.29.0 [skip ci] (1528090d0)
- docs(changelog): v2.28.4 [skip ci] (a5d775762)
- docs(changelog): v2.28.3 [skip ci] (098968a11)
- docs(changelog): v2.28.2 [skip ci] (b37ce7842)
- docs(changelog): v2.28.1 [skip ci] (582e31655)
- docs(changelog): v2.28.0 [skip ci] (73af849cb)
- docs(changelog): v2.27.3 [skip ci] (1a099ed46)
- docs(changelog): v2.27.2 [skip ci] (d659008dd)
- docs(changelog): v2.27.1 [skip ci] (aed301305)
- docs(changelog): v2.27.0 [skip ci] (824072dad)
- docs(changelog): v2.26.8 [skip ci] (21856519e)
- docs(changelog): v2.26.7 [skip ci] (d8a1f642d)
- docs(changelog): v2.26.6 [skip ci] (471127b46)
- docs(changelog): v2.26.5 [skip ci] (b6b404ddd)
- docs(changelog): v2.26.4 [skip ci] (4378bdd99)
- docs(changelog): v2.26.3 [skip ci] (44db188af)
- docs(changelog): v2.26.2 [skip ci] (87ff2eb53)
- docs(changelog): v2.26.1 [skip ci] (8701e7a2f)
- docs(changelog): v2.26.0 [skip ci] (b0ac6a0f7)
- docs(changelog): v2.25.0 [skip ci] (3e7cd05e3)
- docs(changelog): v2.24.0 [skip ci] (d2ca00cbf)
- docs(changelog): v2.23.5 [skip ci] (14137a048)
- docs(changelog): v2.23.4 [skip ci] (bcba664ff)
- docs(changelog): v2.23.3 [skip ci] (412c235dd)
- docs(changelog): v2.23.2 [skip ci] (bf05171a4)
- docs(changelog): v2.23.1 [skip ci] (9e4c42fbd)
- docs(changelog): v2.23.0 [skip ci] (1e6042900)
- docs(changelog): v2.22.2 [skip ci] (d7d216e4b)
- docs(changelog): v2.22.1 [skip ci] (40f4d76c3)
- docs(changelog): v2.22.0 [skip ci] (2736704f1)
- docs(changelog): v2.21.1 [skip ci] (c1fed5f4d)
- docs(changelog): v2.21.0 [skip ci] (7dfb4700c)
- docs(changelog): v2.20.2 [skip ci] (0257e66dc)
- docs(changelog): v2.20.1 [skip ci] (c62d4acd1)
- docs(changelog): v2.20.0 [skip ci] (529d5e2e4)
- docs(changelog): v2.19.0 [skip ci] (1c51b1a81)
- docs(changelog): v2.18.3 [skip ci] (d40ae4f95)
- docs(changelog): v2.18.2 [skip ci] (4e213b040)
- docs(changelog): v2.18.1 [skip ci] (636179cf1)
- docs(changelog): v2.18.0 [skip ci] (fb7b9c129)
- docs(changelog): v2.17.10 [skip ci] (d993cc253)
- docs(changelog): v2.17.10 [skip ci] (7d3760bdb)
- docs(changelog): v2.17.9 [skip ci] (e40c0672b)
- docs(changelog): v2.17.8 [skip ci] (a7001c955)
- docs(changelog): v2.17.7 [skip ci] (b224b7bea)
- docs(changelog): v2.17.6 [skip ci] (dbb04413d)
- docs(changelog): v2.17.5 [skip ci] (088bc14c9)
- docs(changelog): v2.17.4 [skip ci] (3aca92784)
- docs(changelog): v2.17.3 [skip ci] (785b21b9c)
- docs(changelog): v2.17.2 [skip ci] (fee9bc93f)
- docs(changelog): v2.17.1 [skip ci] (8c1e69bc5)
- docs(changelog): v2.17.0 [skip ci] (d4dc26222)
- docs(changelog): v2.16.0 [skip ci] (3a6aeb552)
- docs(changelog): v2.15.1 [skip ci] (f50892f6d)
- docs(changelog): v2.15.0 [skip ci] (1f3e4cdfc)
- docs(changelog): v2.14.0 [skip ci] (84f9ae942)
- docs(changelog): v2.13.6 [skip ci] (b414323ce)
- docs(changelog): v2.13.5 [skip ci] (f0318b00d)
- docs(changelog): v2.13.4 [skip ci] (0dc0aea36)
- docs(changelog): v2.13.3 [skip ci] (addef1287)
- docs(changelog): v2.13.2 [skip ci] (9b42d4bb6)
- docs(changelog): v2.13.1 [skip ci] (3505e24cf)
- docs(changelog): v2.13.0 [skip ci] (4d2403537)
- docs(changelog): v2.12.1 [skip ci] (0b1d24674)
- docs(changelog): v2.12.0 [skip ci] (6ea47e20c)
- docs(changelog): v2.11.0 [skip ci] (4fa94d7a8)
- docs(changelog): v2.10.3 [skip ci] (4d9bbed45)
- docs(changelog): v2.10.2 [skip ci] (3cec6ad34)
- docs(changelog): v2.10.1 [skip ci] (e8da4ded8)
- docs(changelog): v2.10.0 [skip ci] (db8f0ad0f)
- docs(changelog): v2.9.3 [skip ci] (cf13fa9cd)
- docs(changelog): v2.9.2 [skip ci] (a5b0c1ca6)
- docs(changelog): v2.9.1 [skip ci] (b0423dad3)
- docs(changelog): v2.9.0 [skip ci] (a949b649d)
- docs(changelog): v2.8.3 [skip ci] (d614b8bae)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.41.1...v2.41.2)

---


## v2.41.1 — 2026-05-10

### 🏗️ Chores & maintenance
- docs: align lego/certbot/cert-manager examples with actual API paths (4b5b88a58)
- docs: rename lego storage file to acme-dns.json (8ef8e218b)
- docs: fix lego acme-dns storage file requirement and deprecated --dns.disable-cp flag (f7ef4241b)
- docs: add internal ACME Server client-side usage guide (lego, certbot, cert-manager) (7a3fc51c6)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.41.0...v2.41.1)

---


## v2.41.0 — 2026-05-10

### ✨ Features
- feat: add mTLS Helm example config to docs + commit Helm chart changes (88ae20b67)

### 🏗️ Chores & maintenance
- docs: clarify role_id and wrap_token in ACME server mTLS Helm example (9d05dbb8f)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.40.0...v2.41.0)

---


## v2.40.0 — 2026-05-10

### ✨ Features
- feat: implement mTLS Phase 2 for certdax-acme-server (RFC 0002) (b20398a25)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.39.0...v2.40.0)

---


## v2.39.0 — 2026-05-10

### ✨ Features
- feat: migrate acme-dns password hashing to argon2id (1cee0d473)

### 🔧 Other changes
- Changed Status of RCF's (12aad1ca6)
- Changed .github to .gitlab (0e3aaa3f1)

### 🏗️ Chores & maintenance
- docs(readme): document audit log, internal DNS/ACME, auto-grouping and persistent agent log (c1e93d0d1)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.38.2...v2.39.0)

---


## v2.38.2 — 2026-05-09

### 🐛 Fixes
- fix(self-signed): allow clearing the validity (days) input (371a3dacd)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.38.1...v2.38.2)

---


## v2.38.1 — 2026-05-09

### 🐛 Fixes
- fix(profile): suppress password-manager autofill on profile fields (f57868496)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.38.0...v2.38.1)

---


## v2.38.0 — 2026-05-09

### ✨ Features
- feat(deployments): add filter bar matching the Agents page (510425020)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.37.0...v2.38.0)

---


## v2.37.0 — 2026-05-09

### ✨ Features
- feat: 1h session cap + dark-mode chevron + self-signed icon consistency (9736f1b79)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.36.4...v2.37.0)

---


## v2.36.4 — 2026-05-09

### 🐛 Fixes
- fix: silence renewal warnings while offline + bigger clickable timeline rows (b6f8590bf)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.36.3...v2.36.4)

---


## v2.36.3 — 2026-05-08

### 🐛 Fixes
- fix(layout): remove sub-pixel ghost line on left edge of sidebar (402019148)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.36.2...v2.36.3)

---


## v2.36.2 — 2026-05-08

### ✨ Features
- feat(dashboard): cap recent certificates at 10 with Show more toggle (acac39812)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.36.1...v2.36.2)

---


## v2.36.1 — 2026-05-08

### 🐛 Fixes
- fix(dashboard): bigger timeline chevron + Show all domains button (a8a787b75)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.36.0...v2.36.1)

---


## v2.36.0 — 2026-05-08

### ✨ Features
- feat(dashboard): redesign expiry timeline + recent certificates (b73ccbe34)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.35.0...v2.36.0)

---


## v2.35.0 — 2026-05-08

### ✨ Features
- feat(dashboard): focus mode for expiry timeline + recent certificates (fbf654e6d)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.34.1...v2.35.0)

---


## v2.34.1 — 2026-05-08

### 🐛 Fixes
- fix(self-signed): move grouping computation past loading early-return to avoid hook order mismatch (763aae735)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.34.0...v2.34.1)

---


## v2.34.0 — 2026-05-08

### ✨ Features
- feat(self-signed): add auto-group by registered domain (b5a061d60)

### 🐛 Fixes
- fix(certificates): persist auto-group state in URL so back-navigation restores stack view (08de65241)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.33.0...v2.34.0)

---


## v2.33.0 — 2026-05-08

### ✨ Features
- feat(certificates): auto-group certificates by registered domain (44140732e)
- feat(dashboard): apex bar shows apex cert + soonest expiry drives parent color (b0d880038)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.32.2...v2.33.0)

---


## v2.32.2 — 2026-05-08

### 🐛 Fixes
- fix(dashboard): cleaner timeline visuals for expanded subdomains (d07412282)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.32.1...v2.32.2)

---


## v2.32.1 — 2026-05-08

### 🐛 Fixes
- fix(dashboard): timeline click expand + dark-mode axis colors (18b94eb92)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.32.0...v2.32.1)

---


## v2.32.0 — 2026-05-08

### ✨ Features
- feat(agent): persistent on-disk log with weekly Sunday 02:00 rotation (a7cf2197d)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.31.0...v2.32.0)

---


## v2.31.0 — 2026-05-08

### ✨ Features
- feat(dashboard): expandable per-subdomain expiry timeline (08c3d8eb5)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.30.4...v2.31.0)

---


## v2.30.4 — 2026-05-08

### 🏗️ Chores & maintenance
- chore(agent): drop one-shot heartbeat diagnostic log now that root cause is fixed (707d7a629)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.30.3...v2.30.4)

---


## v2.30.3 — 2026-05-08

### 🐛 Fixes
- fix(backend): import settings in agent api so bundled-version lookup actually works (35f924962)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.30.2...v2.30.3)

---


## v2.30.2 — 2026-05-08

### 🐛 Fixes
- fix(vault): two-stage AppRole rotation to prevent stranded agents (7c492fbe7)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.30.1...v2.30.2)

---


## v2.30.1 — 2026-05-08

### 🐛 Fixes
- fix(agent): recover when Vault AppRole was deleted + log heartbeat update signal (04e9346a6)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.30.0...v2.30.1)

---


## v2.30.0 — 2026-05-08

### ✨ Features
- feat(audit): password-gated audit log with 5-min idle relock (9bcd2c136)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.29.1...v2.30.0)

---


## v2.29.1 — 2026-05-08

### 🐛 Fixes
- fix(audit): mobile portrait layout for audit log preview (8ad3ec123)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.29.0...v2.29.1)

---


## v2.29.0 — 2026-05-08

### ✨ Features
- feat(agent): heartbeat-driven self-update + mTLS token recovery + offline duration UI (e9bfb13fa)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.28.4...v2.29.0)

---


## v2.28.4 — 2026-05-08

### 🐛 Fixes
- fix(settings): scroll to top when switching settings section (7454a620f)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.28.3...v2.28.4)

---


## v2.28.3 — 2026-05-08

### 🐛 Fixes
- fix(ui): prevent icon containers from shrinking in narrow viewports (09b7514ba)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.28.2...v2.28.3)

---


## v2.28.2 — 2026-05-07

### 🐛 Fixes
- fix(ui): use FontAwesome brand icons for Linux/Windows OS badges (a79b1b8ce)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.28.1...v2.28.2)

---


## v2.28.1 — 2026-05-07

### 🐛 Fixes
- fix(ui): improve dark-mode hover and accent backgrounds (1f51142e5)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.28.0...v2.28.1)

---


## v2.28.0 — 2026-05-07

### ✨ Features
- feat(dns): add master enable/disable toggle for internal DNS server (23a32e030)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.27.3...v2.28.0)

---


## v2.27.3 — 2026-05-07

### 🐛 Fixes
- fix(certificates): inline subtle Edit pill next to auto-renewal text (1d73f8126)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.27.2...v2.27.3)

---


## v2.27.2 — 2026-05-07

### 🐛 Fixes
- fix(certificates): stack certificate detail rows vertically (ff8b0b83e)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.27.1...v2.27.2)

---


## v2.27.1 — 2026-05-07

### 🐛 Fixes
- fix(certificates): render DNS provider name row in certificate details (c5e8c83ec)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v1.26.9...v2.27.1)

---


## v2.27.0 — 2026-05-07

### ✨ Features
- feat(settings): hide revoked EAB credentials by default with toggle (203712524)

### 🔧 Other changes
- Set version to v2.26.8 [skip ci] (323a5cee6)

### 🏗️ Chores & maintenance
- docs(changelog): v2.26.8 [skip ci] (21856519e)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.26.8...v2.27.0)

---


## v2.26.8 — 2026-05-07

### 🐛 Fixes
- fix(frontend): add 'Back to settings' link on DNS management page (24c60edf6)
- fix(frontend): follow OS color scheme live; only persist explicit user override (8c75ed41c)

### 🔧 Other changes
- Set version to v2.26.7 [skip ci] (5116c0245)

### 🏗️ Chores & maintenance
- docs(changelog): v2.26.7 [skip ci] (d8a1f642d)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.26.7...v2.26.8)

---


## v2.26.7 — 2026-05-07

### 🔧 Other changes
- Set version to v2.26.6 [skip ci] (b4538ae00)

### 🏗️ Chores & maintenance
- refactor(frontend): move DNS management from main nav into Settings overview (978a789ee)
- docs(changelog): v2.26.6 [skip ci] (471127b46)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.26.6...v2.26.7)

---


## v2.26.6 — 2026-05-07

### 🐛 Fixes
- fix(acme-server): dispatch /update on subdomain shape, not X-Api-User, so joohoi-style usernames route correctly (1d6ece350)
- fix(providers): return 409 when deleting a DNS provider still referenced by certificates (58edd2067)

### 🔧 Other changes
- Set version to v2.26.5 [skip ci] (05b380518)

### 🏗️ Chores & maintenance
- docs(changelog): v2.26.5 [skip ci] (b6b404ddd)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.26.5...v2.26.6)

---


## v2.26.5 — 2026-05-07

### 🐛 Fixes
- fix(backend): widen certificates.status to VARCHAR(32) for awaiting_dns_ownership (b717f8248)

### 🔧 Other changes
- Set version to v2.26.4 [skip ci] (34689c473)
- Set version to v2.26.3 [skip ci] (1b0081614)
- Set version to v2.26.2 [skip ci] (de96b2468)
- Set version to v2.26.1 [skip ci] (3ec6ef053)
- Set version to v2.26.0 [skip ci] (07dedfd4a)
- Set version to v2.25.0 [skip ci] (2430fa7ab)
- Set version to v2.24.0 [skip ci] (1483b33ac)
- Set version to v2.23.5 [skip ci] (78e12c9e0)
- Set version to v2.23.4 [skip ci] (1620d1724)
- Set version to v2.23.3 [skip ci] (ea576a690)
- Set version to v2.23.2 [skip ci] (3633610b9)
- Set version to v2.23.1 [skip ci] (fbe3d195e)
- Set version to v2.23.0 [skip ci] (c93287f68)
- Set version to v2.22.2 [skip ci] (bdd100696)
- Set version to v2.22.1 [skip ci] (d786bb162)
- Set version to v2.22.0 [skip ci] (a45629a15)
- Set version to v2.21.1 [skip ci] (baa962d36)
- Set version to v2.21.0 [skip ci] (15b24d750)
- Set version to v2.20.2 [skip ci] (1ffa7c2e1)
- Set version to v2.20.1 [skip ci] (4dd00cd68)
- Set version to v2.20.0 [skip ci] (9b90f4bad)
- Set version to v2.19.0 [skip ci] (f3f922c10)
- Set version to v2.18.3 [skip ci] (ec6ec172f)
- Set version to v2.18.2 [skip ci] (959ff6671)
- Set version to v2.18.1 [skip ci] (efabdb26d)
- Set version to v2.18.0 [skip ci] (b32728e41)
- Set version to v2.17.10 [skip ci] (1a4ac4a5d)
- Set version to v2.17.10 [skip ci] (c4b97d52d)
- Set version to v2.17.9 [skip ci] (f817b8868)
- Set version to v2.17.8 [skip ci] (698642f45)
- Set version to v2.17.7 [skip ci] (fbc76723f)
- Set version to v2.17.6 [skip ci] (0a51e35c6)
- Set version to v2.17.5 [skip ci] (3974c2bbb)
- Set version to v2.17.4 [skip ci] (01a633581)
- Set version to v2.17.3 [skip ci] (414b19010)
- Set version to v2.17.2 [skip ci] (1a2934a19)
- Set version to v2.17.1 [skip ci] (8050a2489)
- Set version to v2.17.0 [skip ci] (6809ab163)
- Set version to v2.16.0 [skip ci] (bf327d511)
- Set version to v2.15.1 [skip ci] (d8ddc142b)
- Set version to v2.15.0 [skip ci] (0634f4e03)
- Set version to v2.14.0 [skip ci] (4ac0b130b)
- Set version to v2.13.6 [skip ci] (921464000)
- Set version to v2.13.5 [skip ci] (cea452899)
- Set version to v2.13.4 [skip ci] (c72269bd4)
- Set version to v2.13.3 [skip ci] (ab8efb4e1)
- Set version to v2.13.2 [skip ci] (22c02b51a)
- Set version to v2.13.1 [skip ci] (823e08faf)
- Set version to v2.13.0 [skip ci] (108d1ac66)
- Set version to v2.12.1 [skip ci] (4af2a2dfe)
- Set version to v2.12.0 [skip ci] (43d840928)
- Set version to v2.11.0 [skip ci] (507bf8aab)
- Set version to v2.10.3 [skip ci] (baedae4eb)
- Set version to v2.10.2 [skip ci] (96b2ba11c)
- Set version to v2.10.1 [skip ci] (cb67c5db6)
- Set version to v2.10.0 [skip ci] (58511efb5)
- Set version to v2.9.3 [skip ci] (829d19ba1)
- Set version to v2.9.2 [skip ci] (4f6866d89)
- Set version to v2.9.1 [skip ci] (dd06e776d)
- Set version to v2.9.0 [skip ci] (0dc3b1332)
- Set version to v2.8.3 [skip ci] (5d5045e6c)

### 🏗️ Chores & maintenance
- docs(changelog): v2.26.4 [skip ci] (4378bdd99)
- docs(changelog): v2.26.3 [skip ci] (44db188af)
- docs(changelog): v2.26.2 [skip ci] (87ff2eb53)
- docs(changelog): v2.26.1 [skip ci] (8701e7a2f)
- docs(changelog): v2.26.0 [skip ci] (b0ac6a0f7)
- docs(changelog): v2.25.0 [skip ci] (3e7cd05e3)
- docs(changelog): v2.24.0 [skip ci] (d2ca00cbf)
- docs(changelog): v2.23.5 [skip ci] (14137a048)
- docs(changelog): v2.23.4 [skip ci] (bcba664ff)
- docs(changelog): v2.23.3 [skip ci] (412c235dd)
- docs(changelog): v2.23.2 [skip ci] (bf05171a4)
- docs(changelog): v2.23.1 [skip ci] (9e4c42fbd)
- docs(changelog): v2.23.0 [skip ci] (1e6042900)
- docs(changelog): v2.22.2 [skip ci] (d7d216e4b)
- docs(changelog): v2.22.1 [skip ci] (40f4d76c3)
- docs(changelog): v2.22.0 [skip ci] (2736704f1)
- docs(changelog): v2.21.1 [skip ci] (c1fed5f4d)
- docs(changelog): v2.21.0 [skip ci] (7dfb4700c)
- docs(changelog): v2.20.2 [skip ci] (0257e66dc)
- docs(changelog): v2.20.1 [skip ci] (c62d4acd1)
- docs(changelog): v2.20.0 [skip ci] (529d5e2e4)
- docs(changelog): v2.19.0 [skip ci] (1c51b1a81)
- docs(changelog): v2.18.3 [skip ci] (d40ae4f95)
- docs(changelog): v2.18.2 [skip ci] (4e213b040)
- docs(changelog): v2.18.1 [skip ci] (636179cf1)
- docs(changelog): v2.18.0 [skip ci] (fb7b9c129)
- docs(changelog): v2.17.10 [skip ci] (d993cc253)
- docs(changelog): v2.17.10 [skip ci] (7d3760bdb)
- docs(changelog): v2.17.9 [skip ci] (e40c0672b)
- docs(changelog): v2.17.8 [skip ci] (a7001c955)
- docs(changelog): v2.17.7 [skip ci] (b224b7bea)
- docs(changelog): v2.17.6 [skip ci] (dbb04413d)
- docs(changelog): v2.17.5 [skip ci] (088bc14c9)
- docs(changelog): v2.17.4 [skip ci] (3aca92784)
- docs(changelog): v2.17.3 [skip ci] (785b21b9c)
- docs(changelog): v2.17.2 [skip ci] (fee9bc93f)
- docs(changelog): v2.17.1 [skip ci] (8c1e69bc5)
- docs(changelog): v2.17.0 [skip ci] (d4dc26222)
- docs(changelog): v2.16.0 [skip ci] (3a6aeb552)
- docs(changelog): v2.15.1 [skip ci] (f50892f6d)
- docs(changelog): v2.15.0 [skip ci] (1f3e4cdfc)
- docs(changelog): v2.14.0 [skip ci] (84f9ae942)
- docs(changelog): v2.13.6 [skip ci] (b414323ce)
- docs(changelog): v2.13.5 [skip ci] (f0318b00d)
- docs(changelog): v2.13.4 [skip ci] (0dc0aea36)
- docs(changelog): v2.13.3 [skip ci] (addef1287)
- docs(changelog): v2.13.2 [skip ci] (9b42d4bb6)
- docs(changelog): v2.13.1 [skip ci] (3505e24cf)
- docs(changelog): v2.13.0 [skip ci] (4d2403537)
- docs(changelog): v2.12.1 [skip ci] (0b1d24674)
- docs(changelog): v2.12.0 [skip ci] (6ea47e20c)
- docs(changelog): v2.11.0 [skip ci] (4fa94d7a8)
- docs(changelog): v2.10.3 [skip ci] (4d9bbed45)
- docs(changelog): v2.10.2 [skip ci] (3cec6ad34)
- docs(changelog): v2.10.1 [skip ci] (e8da4ded8)
- docs(changelog): v2.10.0 [skip ci] (db8f0ad0f)
- docs(changelog): v2.9.3 [skip ci] (cf13fa9cd)
- docs(changelog): v2.9.2 [skip ci] (a5b0c1ca6)
- docs(changelog): v2.9.1 [skip ci] (b0423dad3)
- docs(changelog): v2.9.0 [skip ci] (a949b649d)
- docs(changelog): v2.8.3 [skip ci] (d614b8bae)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.26.4...v2.26.5)

---


## v2.26.4 — 2026-05-07

### 🐛 Fixes
- fix(frontend): dark-mode hover for back buttons and chips (7f8650eb2)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.26.3...v2.26.4)

---


## v2.26.3 — 2026-05-07

### 🐛 Fixes
- fix(frontend): dark-mode badges and mobile layout in Settings (2f62d33ca)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.26.2...v2.26.3)

---


## v2.26.2 — 2026-05-06

### 🐛 Fixes
- fix(dns): drop opacity-tinted bg on system records so dark mode renders cleanly (aba7c637c)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.26.1...v2.26.2)

---


## v2.26.1 — 2026-05-06

### 🐛 Fixes
- fix(acmedns): detect bundled host via X-Forwarded-Host for /register (f88d9acc8)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.26.0...v2.26.1)

---


## v2.26.0 — 2026-05-06

### ✨ Features
- feat(acmedns): joohoi-mode for public Let's Encrypt via dns-01 (RFC 0003) (172054095)

### 🏗️ Chores & maintenance
- docs(rfc): RFC 0003 -- joohoi-mode for certdax-acme-server (79174607e)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.25.0...v2.26.0)

---


## v2.25.0 — 2026-05-06

### ✨ Features
- feat(certificates): pre-flight domain-ownership TXT check for manual & external acme-dns (f1946d004)
- feat(providers): add joohoi acme-dns /register proxy and Register button (41f6e2612)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.24.0...v2.25.0)

---


## v2.24.0 — 2026-05-06

### ✨ Features
- feat(bootstrap): interactive picker for CERTDAX_ACME_RESOLVER_IP (624e6faa7)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.23.5...v2.24.0)

---


## v2.23.5 — 2026-05-06

### 🐛 Fixes
- fix(acme): use correct bundled resolver hostname per deployment (671c3626f)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.23.4...v2.23.5)

---


## v2.23.4 — 2026-05-06

### 🐛 Fixes
- fix(acme): close dns_resolver IP-drift window with pre-flight check on EAB mint (2dc5603a8)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.23.3...v2.23.4)

---


## v2.23.3 — 2026-05-06

### ✨ Features
- feat(acme): self-heal OpenBao dns_resolver across IP changes (f46bb0f1e)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.23.2...v2.23.3)

---


## v2.23.2 — 2026-05-06

### 🐛 Fixes
- fix(acme): resolve dns_resolver host to IP before writing OpenBao config (fcb835f8b)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.23.1...v2.23.2)

---


## v2.23.1 — 2026-05-06

### 🐛 Fixes
- fix(acme): default OpenBao's dns_resolver to the bundled acme-server (b7bfcf4f4)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.23.0...v2.23.1)

---


## v2.23.0 — 2026-05-06

### ✨ Features
- feat(acme-server): synthesize in-zone NS glue so lego pre-check works (b22c430bf)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.22.2...v2.23.0)

---


## v2.22.2 — 2026-05-06

### 🐛 Fixes
- fix(dashboard): use solid grid lines on expiry chart (e8aad4aa0)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.22.1...v2.22.2)

---


## v2.22.1 — 2026-05-06

### 🐛 Fixes
- fix(dashboard): hide recharts default tooltip cursor on expiry chart (d750fc3d2)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.22.0...v2.22.1)

---


## v2.22.0 — 2026-05-06

### ✨ Features
- feat(dns): surface SOA, NS and _acme-challenge as auto-managed rows (f68f5adef)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.21.1...v2.22.0)

---


## v2.21.1 — 2026-05-06

### 🏗️ Chores & maintenance
- docs(frontend): point operators at resolv.conf for the cleanest lego setup (f6e84d49b)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.21.0...v2.21.1)

---


## v2.21.0 — 2026-05-06

### ✨ Features
- feat(dns): authoritative SOA/NS for dashboard zones + lego --dns.resolvers wiring (96d70b290)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.20.2...v2.21.0)

---


## v2.20.2 — 2026-05-06

### 🐛 Fixes
- fix(dns): allow '@' as CNAME target shorthand for zone apex (7fe7109c2)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.20.1...v2.20.2)

---


## v2.20.1 — 2026-05-06

### 🐛 Fixes
- fix(lego): skip SOA pre-check for private TLDs (033832559)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.20.0...v2.20.1)

---


## v2.20.0 — 2026-05-06

### ✨ Features
- feat(tools): add certdaxctl CLI for EAB + acme-dns.json provisioning (60ee9cc11)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.19.0...v2.20.0)

---


## v2.19.0 — 2026-05-06

### ✨ Features
- feat(frontend): generate acme-dns.json from configured DNS zones (3a17fc60f)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.18.3...v2.19.0)

---


## v2.18.3 — 2026-05-06

### 🐛 Fixes
- fix(frontend): document acme-dns storage-file pre-population for lego (6b91428a5)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.18.2...v2.18.3)

---


## v2.18.2 — 2026-05-06

### 🐛 Fixes
- fix(frontend): drop X-Api-User/X-Api-Key gate on /acme-dns/register (0bde55da6)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.18.1...v2.18.2)

---


## v2.18.1 — 2026-05-06

### 🐛 Fixes
- fix(frontend): use configured acme_dns_api_base in lego example (800707a89)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.18.0...v2.18.1)

---


## v2.18.0 — 2026-05-06

### 🐛 Fixes
- fix(frontend): subtle pastel pills in dark mode (mirror light theme) (76cb9458f)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.17.10...v2.18.0)

---


## v2.17.10 — 2026-05-06

### 🐛 Fixes
- fix(frontend): white text for -600 pill combinations + visible table headers (7c3ed99e6)
- fix(frontend): make table headers visible in dark mode (43340686a)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.17.9...v2.17.10)

---


## v2.17.10 — 2026-05-06

### 🐛 Fixes
- fix(frontend): white text for -600 pill combinations + visible table headers (7c3ed99e6)
- fix(frontend): make table headers visible in dark mode (43340686a)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.17.9...v2.17.10)

---


## v2.17.9 — 2026-05-06

### 🐛 Fixes
- fix(frontend): dark-mode tint for unread notification rows (73060deab)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.17.8...v2.17.9)

---


## v2.17.8 — 2026-05-06

### 🐛 Fixes
- fix(frontend): brighten muted icons + clean autofill on enabled inputs (9b26b6f99)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.17.7...v2.17.8)

---


## v2.17.7 — 2026-05-06

### 🐛 Fixes
- fix(frontend): suppress webkit autofill yellow + light email preview (91ebccfdf)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.17.6...v2.17.7)

---


## v2.17.6 — 2026-05-06

### 🐛 Fixes
- fix(frontend): lighten violet/purple info panels in dark mode (3a716b6d6)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.17.5...v2.17.6)

---


## v2.17.5 — 2026-05-06

### 🐛 Fixes
- fix(frontend): brighten dark-mode pill backgrounds to -700/-800 (692718345)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.17.4...v2.17.5)

---


## v2.17.4 — 2026-05-06

### 🐛 Fixes
- fix(frontend): force pill text to white in dark mode (f2db1bba9)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.17.3...v2.17.4)

---


## v2.17.3 — 2026-05-06

### 🐛 Fixes
- fix(frontend): replace translucent dark accents with solid -900/-950 hues (e2ce886bb)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.17.2...v2.17.3)

---


## v2.17.2 — 2026-05-06

### ✨ Features
- feat: serve acme-dns API on dashboard host + brighten dark accents (692ce8b91)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.17.1...v2.17.2)

---


## v2.17.1 — 2026-05-06

### 🐛 Fixes
- fix(frontend): brighten dark-mode page bg + accent pills (4620b8192)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.17.0...v2.17.1)

---


## v2.17.0 — 2026-05-06

### ✨ Features
- feat: OpenBao audit polish + activity PDF export + dark-mode fixes (9772830ce)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.16.0...v2.17.0)

---


## v2.16.0 — 2026-05-06

### ✨ Features
- feat(frontend): site-wide light/dark theme with toggle in topbar + route-based code splitting (170aa5b56)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.15.1...v2.16.0)

---


## v2.15.1 — 2026-05-06

### 🐛 Fixes
- fix(frontend): align Dns and OpenBao activity styling with the rest of the dashboard (900c9cacc)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.15.0...v2.15.1)

---


## v2.15.0 — 2026-05-06

### ✨ Features
- feat: openbao activity dashboard + dns-01 lego example (f968073ef)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.14.0...v2.15.0)

---


## v2.14.0 — 2026-05-06

### ✨ Features
- feat(dns): operator-managed authoritative zones + 2-slot forwarder mode (ef80a33af)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.13.6...v2.14.0)

---


## v2.13.6 — 2026-05-06

### 🐛 Fixes
- fix(nginx): expose pki_acme on reverse-proxy HTTP listener so lego against the public dashboard host gets the JSON directory instead of the SPA (f6b7905dc)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.13.5...v2.13.6)

---


## v2.13.5 — 2026-05-06

### 🐛 Fixes
- fix(nginx): expose ACME endpoints on dashboard listener (9c1984483)

### 🏗️ Chores & maintenance
- docs(internal-acme): rewrite for v2.13.x architecture (c399c6e78)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.13.4...v2.13.5)

---


## v2.13.4 — 2026-05-06

### 🐛 Fixes
- fix(nginx): disable buffering for ACME activity SSE endpoint (2c1778d0e)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.13.3...v2.13.4)

---


## v2.13.3 — 2026-05-06

### ✨ Features
- feat(settings): auto-default ACME domain to dashboard host (fbc41c8c8)

### 🏗️ Chores & maintenance
- chore(acme-server): retry backend probe with backoff (0b051be05)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.13.2...v2.13.3)

---


## v2.13.2 — 2026-05-06

### ✨ Features
- feat(dns): acme-dns-protocol DNS provider + drop redundant resolver field (32c7a9b15)

### 🐛 Fixes
- fix(security): bump Go builder to 1.26-alpine (stdlib CVE-2026-25679/32280/32281/32283) (bb050531b)

### 🏗️ Chores & maintenance
- ci: extend weekly Go patch round to agent + acme-server (e1c1067d3)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.13.1...v2.13.2)

---


## v2.13.1 — 2026-05-06

### 🐛 Fixes
- fix(acme-server): run by default in Compose, soft-degrade without token (a0734ebff)

### 🏗️ Chores & maintenance
- chore(acme-server): ignore local build output, drop accidentally committed binary (94e8cb55b)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.13.0...v2.13.1)

---


## v2.13.0 — 2026-05-06

### ✨ Features
- feat: certdax-acme-server companion service (RFC 0002 phases 2-4) (cf580ffc4)
- feat(backend): add certdax-acme-server backend phase 1 (46cf0c613)

### 🏗️ Chores & maintenance
- docs(rfc): add 0002 certdax-acme-server (4d52e2bad)
- docs(acme): switch self-built acme-dns example to Postgres (f8ee08717)
- docs(acme): build acme-dns from source for native multi-arch (33ffdffa7)
- docs(acme): clarify internal-only acme-dns setup (a0a93f748)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.12.1...v2.13.0)

---


## v2.12.1 — 2026-05-05

### 🏗️ Chores & maintenance
- docs(acme): default to lego in examples, fix acme-dns API port (9b95e233)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.12.0...v2.12.1)

---


## v2.12.0 — 2026-05-05

### ✨ Features
- feat(acme): custom DNS resolver field + acme-dns guide (b7cc8915)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.11.0...v2.12.0)

---


## v2.11.0 — 2026-05-05

### ✨ Features
- feat(acme): default to tls-alpn-01 only for internal ACME challenges (0e9f753c)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.10.3...v2.11.0)

---


## v2.10.3 — 2026-05-05

### 🐛 Fixes
- fix(acme): grant backend policy access to default-directory new-eab (3c819ba8)

### 🏗️ Chores & maintenance
- docs(acme): fix regex for CA bundle locations in nginx examples (42928ca2)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.10.2...v2.10.3)

---


## v2.10.2 — 2026-05-05

### 🐛 Fixes
- fix(acme): tune Replay-Nonce headers and use default directory for EAB (8ab3c13f)
- fix(acme): pre-create runtime dir as appuser so named volume inherits perms (2b32f47c)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.10.1...v2.10.2)

---


## v2.10.1 — 2026-05-05

### 🐛 Fixes
- fix(acme): return absolute directory URL in EAB response (3b69a66f)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.10.0...v2.10.1)

---


## v2.10.0 — 2026-05-05

### ✨ Features
- feat(acme): dedicated ACME listener on host port 10430 with toggle gate (4bf480d2)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.9.3...v2.10.0)

---


## v2.9.3 — 2026-05-05

### 🐛 Fixes
- fix(acme): grant backend policy access to role-scoped EAB endpoints (67b5228b)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.9.2...v2.9.3)

---


## v2.9.2 — 2026-05-05

### ✨ Features
- feat(acme): apply enable/disable toggle instantly with domain validation (f6ca818d)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.9.1...v2.9.2)

---


## v2.9.1 — 2026-05-05

### 🐛 Fixes
- fix(acme): use write_data() to avoid path= kwarg collision (b5a7d6f)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.9.0...v2.9.1)

---


## v2.9.0 — 2026-05-05

### ✨ Features
- feat(acme): internal ACME server with EAB-protected enrolment (e3bf3ca)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.8.3...v2.9.0)

---


## v2.8.3 — 2026-05-05

### 🐛 Fixes
- fix(acme): raise descriptive AcmeError instead of KeyError on bad ACME responses (196687ff6)

### 🔧 Other changes
- Set version to v2.8.2 [skip ci] (09ec3155d)

### 🏗️ Chores & maintenance
- docs(changelog): v2.8.2 [skip ci] (aa47d5543)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.8.2...v2.8.3)

---


## v2.8.2 — 2026-05-05

### 🐛 Fixes
- fix(agent): use wall-clock scheduling so suspended laptops still renew (8c4aeaa95)

### 🔧 Other changes
- Set version to v2.8.1 [skip ci] (4a570fcf0)
- Set version to v2.8.1 [skip ci] (4a2d859aa)
- Set version to v2.8.0 [skip ci] (92c0d082b)

### 🏗️ Chores & maintenance
- docs(changelog): v2.8.1 [skip ci] (fb97bdfeb)
- docs(changelog): v2.8.1 [skip ci] (689cf4dcb)
- docs(changelog): v2.8.0 [skip ci] (cb2cd10fe)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.8.1...v2.8.2)

---


## v2.8.1 — 2026-05-05

### 🐛 Fixes
- fix(agent): refresh ca.pem on every issuance and keep Vault token alive (103c3dcc2)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.8.0...v2.8.1)

---


## v2.8.1 — 2026-05-05

### 🐛 Fixes
- fix(agent): refresh ca.pem on every issuance and keep Vault token alive (103c3dcc2)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.8.0...v2.8.1)

---


## v2.8.0 — 2026-05-04

### ✨ Features
- feat(agent): add --uninstall and --logs CLI flags on Linux & Windows (36f77d234)

### 🔧 Other changes
- Set version to v2.7.4 [skip ci] (def7954d2)

### 🏗️ Chores & maintenance
- docs(changelog): v2.7.4 [skip ci] (00be3349a)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.7.4...v2.8.0)

---


## v2.7.4 — 2026-05-04

### 🐛 Fixes
- fix(self-signed): default to ECDSA P-256 instead of P-384 (7c3660662)

### 🔧 Other changes
- Set version to v2.7.3 [skip ci] (f6c100829)

### 🏗️ Chores & maintenance
- docs(changelog): v2.7.3 [skip ci] (7aae047e3)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.7.3...v2.7.4)

---


## v2.7.3 — 2026-05-04

### ✨ Features
- feat(self-signed): default to ECDSA P-384 in dashboard form (eb195da21)

### 🔧 Other changes
- Set version to v2.7.2 [skip ci] (039995a9b)

### 🏗️ Chores & maintenance
- docs(readme): reflect ECDSA defaults in features and self-signed API examples (410ae5510)
- docs(changelog): v2.7.2 [skip ci] (8c972bcd2)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.7.2...v2.7.3)

---


## v2.7.2 — 2026-05-04

### 🐛 Fixes
- fix(agent): route Windows chain certs to correct store (5a7c85056)

### 🔧 Other changes
- Set version to v2.7.1 [skip ci] (aa6901e3d)

### 🏗️ Chores & maintenance
- docs(changelog): v2.7.1 [skip ci] (fdec062be)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.7.1...v2.7.2)

---


## v2.7.1 — 2026-05-04

### ✨ Features
- feat(pki): generate internal Root CA as ECDSA P-384 (350ac878)

### 🔧 Other changes
- Set version to v2.7.0 [skip ci] (d99a12d2)

### 🏗️ Chores & maintenance
- docs(changelog): v2.7.0 [skip ci] (9c507082)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.7.0...v2.7.1)

---


## v2.7.0 — 2026-05-04

### ✨ Features
- feat(certs): add ECDSA support to ACME issuance with RSA fallback (d9f541de)

### 🔧 Other changes
- Set version to v2.6.0 [skip ci] (58129184)
- Set version to v2.6.0 [skip ci] (b80b0771)

### 🏗️ Chores & maintenance
- docs(changelog): v2.6.0 [skip ci] (55bc47f8)
- docs(changelog): v2.6.0 [skip ci] (5a0aaed9)
- ci: install latest stable Go on shell runner for go-deps job (b2dc87ff)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.6.0...v2.7.0)

---


## v2.6.0 — 2026-05-04

### ✨ Features
- feat(frontend)!: harden 10443 mTLS listener — default to ssl_verify_client on, drop dashboard paths (44a64ac3)

### 🔧 Other changes
- Set version to v2.5.22 [skip ci] (de1e3fe8)

### 🏗️ Chores & maintenance
- ci(cve-scan): rename badges branch to cve-report for clarity (945cc93e)
- ci(cve-scan): point tracker issue REPORT_URL to https://cve.certdax.com/ (0a9c9a69)
- docs(changelog): v2.5.22 [skip ci] (52ab866d)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.5.22...v2.6.0)

---


## v2.6.0 — 2026-05-04

### ✨ Features
- feat(frontend)!: harden 10443 mTLS listener — default to ssl_verify_client on, drop dashboard paths (44a64ac3)

### 🔧 Other changes
- Set version to v2.5.22 [skip ci] (de1e3fe8)

### 🏗️ Chores & maintenance
- ci(cve-scan): rename badges branch to cve-report for clarity (945cc93e)
- ci(cve-scan): point tracker issue REPORT_URL to https://cve.certdax.com/ (0a9c9a69)
- docs(changelog): v2.5.22 [skip ci] (52ab866d)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.5.22...v2.6.0)

---


## v2.5.22 — 2026-05-04

### 🔧 Other changes
- Set version to v2.5.22 [skip ci] (65c14f9b)
- Set version to v2.5.22 [skip ci] (b98cc773)
- Set version to v2.5.21 [skip ci] (360562f4)

### 🏗️ Chores & maintenance
- ci: trigger pipeline for v2.5.22 (09839bdc)
- docs(changelog): v2.5.22 [skip ci] (78faf4da)
- ci(pages): publish cve-badge.svg + cve-report.html via GitLab Pages for proper MIME types (1ca0073e)
- docs(changelog): v2.5.22 [skip ci] (829f7e15)
- ci(release): make create-release idempotent (POST then PUT on 409) (8637dd2d)
- ci(cve-scan): replace heredoc with echo to fix YAML parse error (ff84f69e)
- ci(security): apt/apk upgrade, scheduled rebuild, dep updates, tracker issue, clean CVE table; bump agent-builder to go1.26 and purge build deps (3f314f00)
- docs(changelog): v2.5.21 [skip ci] (a62b3c16)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.5.21...v2.5.22)

---


## v2.5.22 — 2026-05-04

### 🔧 Other changes
- Set version to v2.5.21 [skip ci] (360562f4)

### 🏗️ Chores & maintenance
- ci(pages): publish cve-badge.svg + cve-report.html via GitLab Pages for proper MIME types (1ca0073e)
- ci(release): make create-release idempotent (POST then PUT on 409) (8637dd2d)
- ci(cve-scan): replace heredoc with echo to fix YAML parse error (ff84f69e)
- ci(security): apt/apk upgrade, scheduled rebuild, dep updates, tracker issue, clean CVE table; bump agent-builder to go1.26 and purge build deps (3f314f00)
- docs(changelog): v2.5.21 [skip ci] (a62b3c16)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.5.21...v2.5.22)

---


## v2.5.22 — 2026-05-04

### 🔧 Other changes
- Set version to v2.5.21 [skip ci] (360562f4)

### 🏗️ Chores & maintenance
- ci(release): make create-release idempotent (POST then PUT on 409) (8637dd2d)
- ci(cve-scan): replace heredoc with echo to fix YAML parse error (ff84f69e)
- ci(security): apt/apk upgrade, scheduled rebuild, dep updates, tracker issue, clean CVE table; bump agent-builder to go1.26 and purge build deps (3f314f00)
- docs(changelog): v2.5.21 [skip ci] (a62b3c16)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.5.21...v2.5.22)

---


## v2.5.21 — 2026-05-04

### 🔧 Other changes
- Set version to v2.5.20 [skip ci] (eea63a04)

### 🏗️ Chores & maintenance
- ci(cve-scan): publish badge + report to dedicated 'badges' branch for inline rendering (ed33de55)
- docs(changelog): v2.5.20 [skip ci] (b1020490)
- ci(cve-scan): generate HTML report and host on Generic Package Registry (069b1b29)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.5.20...v2.5.21)

---


## v2.5.20 — 2026-05-04

### 🔧 Other changes
- Set version to v2.5.19 [skip ci] (8e1dc122)

### 🏗️ Chores & maintenance
- ci(cve-scan): avoid SIGPIPE when resolving latest trivy version (319ca98d)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.5.19...v2.5.20)

---


## v2.5.18 — 2026-05-04

### 🔧 Other changes
- Set version to v2.5.17 [skip ci] (203d5dc5)

### 🏗️ Chores & maintenance
- ci(go-deps): install latest Go + auto-sync operator Dockerfile to go.mod version (435473a4)
- build(operator): bump builder image to golang:1.26-alpine (f9d19ac6)
- chore(operator): update Go dependencies [skip ci] (2fa4f5ec)
- docs(changelog): v2.5.17 [skip ci] (5a2e0463)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.5.17...v2.5.18)

---


## v2.5.17 — 2026-05-03

### 🐛 Fixes
- fix(selfsigned): CA-rollover invalid signature on Windows agents (ba2d1a6a)

### 🔧 Other changes
- Set version to v2.5.16 [skip ci] (41b130fe)
- Set version to v2.5.15 [skip ci] (5bfdd2c6)

### 🏗️ Chores & maintenance
- docs(changelog): v2.5.16 [skip ci] (01c258dc)
- docs(changelog): v2.5.15 [skip ci] (63fe43ef)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.5.16...v2.5.17)

---


## v2.5.16 — 2026-05-03

### ✨ Features
- feat(frontend): pre-fill --set certdax.mtlsApiUrl in operator install command (ad6177db)

### 🐛 Fixes
- fix(operator): send mTLS heartbeat to dedicated mTLS endpoint (4bbe2565)

### 🔧 Other changes
- Set version to v2.5.14 [skip ci] (e7380035)
- Set version to v2.5.13 [skip ci] (3b368941)

### 🏗️ Chores & maintenance
- docs(changelog): v2.5.14 [skip ci] (44b6474d)
- docs(changelog): v2.5.13 [skip ci] (8af42917)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.5.15...v2.5.16)

---


## v2.5.15 — 2026-05-03

### 🐛 Fixes
- fix(operator): send mTLS heartbeat to dedicated mTLS endpoint (31847402)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.5.14...v2.5.15)

---


## v2.5.14 — 2026-05-03

### ✨ Features
- feat(frontend): split operator setup into Install + Usage guides (d6832c1e)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.5.13...v2.5.14)

---


## v2.5.13 — 2026-05-03

### ✨ Features
- feat(openbao): user-friendly CLI recovery export/restore (1f18d75b)

### 🐛 Fixes
- fix(operator): trust system CAs for OpenBao TLS (a1a10a34)
- fix(recovery): label the keys volume so docker compose adopts it (cb584d8b)

### 🔧 Other changes
- Set version to v2.5.12 [skip ci] (fbe2116e)

### 🏗️ Chores & maintenance
- docs(recovery): point post-export hint at make recovery-restore (89ff4b64)
- docs(readme): clone into /opt/certdax for parity with openbao docs (2a02132b)
- docs: add openbao recovery export/restore for Helm chart (84529a77)
- docs(readme): document recovery export/restore (8427d836)
- docs(changelog): v2.5.12 [skip ci] (eded5421)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.5.12...v2.5.13)

---


## v2.5.12 — 2026-05-03

### 🐛 Fixes
- fix(openbao): audit stanza takes two labels (type, path) (50125028)
- fix(openbao): nest audit file_path under options block (cc0b8ff9)
- fix(openbao): add path to audit stanza (a50d2298)
- fix(openbao): add explicit type to audit stanza (a4f82a30)
- fix(openbao): declare file audit device in server.hcl (1098b033)
- fix(openbao): chown data/audit volumes from openbao-init (a869bad5)
- fix(openbao-init): probe seal-status via HTTP, not bao CLI (4ebfa6c2)
- fix(openbao-init): capture real bao exit code in wait_for_api (0dc99573)
- fix(openbao): allow setuid/setgid caps so su-exec entrypoint works (f9e9eda2)

### 🔧 Other changes
- Set version to v2.5.11 [skip ci] (04af90e3)

### 🏗️ Chores & maintenance
- chore(openbao-init): surface real bao error when audit enable fails (81591dc0)
- docs(changelog): v2.5.11 [skip ci] (17395a93)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.5.11...v2.5.12)

---


## v2.5.11 — 2026-05-03

### ✨ Features
- feat(openbao)!: switch from dev-mode to file-storage with persistent unseal (7a5bee6a)

### 🔧 Other changes
- bootstrap: ask if stream proxy is on a separate host; set STREAM_PROXY_BIND (3c41f3b3)
- Set version to v2.5.10 [skip ci] (dcaf37a5)

### 🏗️ Chores & maintenance
- docs(changelog): v2.5.10 [skip ci] (a2c66503)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.5.10...v2.5.11)

---


## v2.5.10 — 2026-05-03

### 🏗️ Chores & maintenance
- ci: rebase-and-retry on push rejection in tag pipeline (057fba80)
- ci: use --password-stdin for docker login (silence warning) (0e71a3cd)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.5.9...v2.5.10)

---


## v2.5.8 — 2026-05-03

### 🐛 Fixes
- fix(agent): trust system CAs for Vault HTTPS so bootstrap unwrap via public frontend works (b1671ceb)

### 🔧 Other changes
- Set version to v2.5.7 [skip ci] (15f54431)

### 🏗️ Chores & maintenance
- docs(changelog): v2.5.7 [skip ci] (b4248381)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.5.7...v2.5.8)

---


## v2.5.7 — 2026-05-03

### 🐛 Fixes
- fix(agent): route binary download + vault_addr via bootstrap URL, not mTLS port (cbfd3852)

### 🔧 Other changes
- Set version to v2.5.7 [skip ci] (3623b44c)

### 🏗️ Chores & maintenance
- ci: drop alpine/helm image, install helm on demand for shell executor (a18c755f)
- docs(changelog): v2.5.7 [skip ci] (5372edf3)
- ci: hard-reset local default branch to origin in all jobs (e65bc5e0)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.5.6...v2.5.7)

---


## v2.5.7 — 2026-05-03

### 🐛 Fixes
- fix(agent): route binary download + vault_addr via bootstrap URL, not mTLS port (cbfd3852)

### 🏗️ Chores & maintenance
- ci: hard-reset local default branch to origin in all jobs (e65bc5e0)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.5.6...v2.5.7)

---


## v2.5.5 — 2026-05-02

### 🐛 Fixes
- fix(ci): pull base images directly from docker.io with auth (973dda1e)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.5.4...v2.5.5)

---


## v2.5.1 — 2026-05-02

### ✨ Features
- feat(ansible): CERTDAX_GROUPS for inventory-driven group membership (48637667)
- feat(ansible): uninstaller scripts + auth-gate bootstrap endpoints (ca1fafd4)
- feat: reverse-proxy mode with ACME-friendly TLS termination (9a279a9b)

### 🐛 Fixes
- fix(nginx): use http2 on directive (deprecation warning) (b033d902)
- fix(nginx): repeat security headers in location / and /assets/ (d1f065bc)
- fix: AGENT_BACKEND_URL takes priority over DB api_base_url in install scripts (feaa2f93)

### 🔧 Other changes
- security: lock down port 10443 surface (v2.5.1) (3adee2ba)
- Release v2.4.0 — Windows OS version detection + Ansible bootstrap installers (4484fb82)
- Release v2.3.0 — k8s operator CA trust-anchor distribution (3da82543)
- Release v2.2.0 — ca-cert deploy format (fd60a1cd)
- Release v2.1.9 — refuse to deploy CA certs to agents (3d8ace71)
- Release v2.1.8 — Windows installer uses certutil for CA install (24826c18)
- release: v2.1.7 - uninstaller wipes state dir + windows admin check (205747d1)
- release: v2.1.6 (79ede596)
- release: v2.1.5 (f48b452a)
- release: v2.1.4 (ca26c504)
- Bootstrap: chmod AppRole credential files 0o444 (was 0o400) (9ad4280f)
- Include FRONTEND_HOSTNAME/ALT_NAMES in PKI frontend role allowed_domains (8c5c5315)
- Default mTLS host port to 10443 (was 8443) (c087a5eb)

### 🏗️ Chores & maintenance
- docs: explain why exposing port 10443 is safe (c27f21f4)
- docs: document Ansible bootstrap installers in README + docs.html (2362f445)
- docs: clarify agent cert rotation + Tamper Protection compatibility (8a8c3577)
- ci: bump Go image to 1.26 for dependency update job (76fbf19a)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.1.3...v2.5.1)

---


## v2.5.1 — 2026-05-02

### ✨ Features
- feat(ansible): CERTDAX_GROUPS for inventory-driven group membership (48637667)
- feat(ansible): uninstaller scripts + auth-gate bootstrap endpoints (ca1fafd4)
- feat: reverse-proxy mode with ACME-friendly TLS termination (9a279a9b)

### 🐛 Fixes
- fix: AGENT_BACKEND_URL takes priority over DB api_base_url in install scripts (feaa2f93)

### 🔧 Other changes
- security: lock down port 10443 surface (v2.5.1) (3adee2ba)
- Release v2.4.0 — Windows OS version detection + Ansible bootstrap installers (4484fb82)
- Release v2.3.0 — k8s operator CA trust-anchor distribution (3da82543)
- Release v2.2.0 — ca-cert deploy format (fd60a1cd)
- Release v2.1.9 — refuse to deploy CA certs to agents (3d8ace71)
- Release v2.1.8 — Windows installer uses certutil for CA install (24826c18)
- release: v2.1.7 - uninstaller wipes state dir + windows admin check (205747d1)
- release: v2.1.6 (79ede596)
- release: v2.1.5 (f48b452a)
- release: v2.1.4 (ca26c504)
- Bootstrap: chmod AppRole credential files 0o444 (was 0o400) (9ad4280f)
- Include FRONTEND_HOSTNAME/ALT_NAMES in PKI frontend role allowed_domains (8c5c5315)
- Default mTLS host port to 10443 (was 8443) (c087a5eb)

### 🏗️ Chores & maintenance
- docs: explain why exposing port 10443 is safe (c27f21f4)
- docs: document Ansible bootstrap installers in README + docs.html (2362f445)
- docs: clarify agent cert rotation + Tamper Protection compatibility (8a8c3577)
- ci: bump Go image to 1.26 for dependency update job (76fbf19a)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.1.3...v2.5.1)

---


## v2.5.0 — 2026-05-02

### ✨ Features
- feat(ansible): CERTDAX_GROUPS for inventory-driven group membership (48637667)
- feat(ansible): uninstaller scripts + auth-gate bootstrap endpoints (100eec97)

### 🔧 Other changes
- Set version to v2.4.1 [skip ci] (eb603877)
- Set version to v2.4.0 [skip ci] (e5bd697b)

### 🏗️ Chores & maintenance
- docs(changelog): v2.4.1 [skip ci] (74e7a230)
- docs: document Ansible bootstrap installers in README + docs.html (1860ea33)
- docs(changelog): v2.4.0 [skip ci] (6f484c50)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.4.1...v2.5.0)

---


## v2.4.1 — 2026-05-02

### ✨ Features
- feat(ansible): uninstaller scripts + auth-gate bootstrap endpoints (ca1fafd4)

### 🏗️ Chores & maintenance
- docs: document Ansible bootstrap installers in README + docs.html (2362f445)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.4.0...v2.4.1)

---


## v2.4.0 — 2026-05-02

### 🔧 Other changes
- Release v2.4.0 — Windows OS version detection + Ansible bootstrap installers (4484fb82)
- Set version to v2.3.0 [skip ci] (17ced096)

### 🏗️ Chores & maintenance
- docs(changelog): v2.3.0 [skip ci] (e638e492)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.3.0...v2.4.0)

---


## v2.3.0 — 2026-05-02

### 🔧 Other changes
- Release v2.3.0 — k8s operator CA trust-anchor distribution (3da82543)
- Set version to v2.2.0 [skip ci] (ec3db502)

### 🏗️ Chores & maintenance
- docs(changelog): v2.2.0 [skip ci] (a0729b7b)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.2.0...v2.3.0)

---


## v2.2.0 — 2026-05-02

### 🔧 Other changes
- Release v2.2.0 — ca-cert deploy format (fd60a1cd)
- Set version to v2.1.9 [skip ci] (9f74c31b)

### 🏗️ Chores & maintenance
- docs(changelog): v2.1.9 [skip ci] (13dbfef7)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.1.9...v2.2.0)

---


## v2.1.9 — 2026-05-02

### 🔧 Other changes
- Release v2.1.9 — refuse to deploy CA certs to agents (3d8ace71)
- Set version to v2.1.8 [skip ci] (de2558e1)

### 🏗️ Chores & maintenance
- docs: clarify agent cert rotation + Tamper Protection compatibility (8a8c3577)
- docs(changelog): v2.1.8 [skip ci] (e4aa99c4)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.1.8...v2.1.9)

---


## v2.1.8 — 2026-05-02

### 🔧 Other changes
- Release v2.1.8 — Windows installer uses certutil for CA install (24826c18)
- Set version to v2.1.7 [skip ci] (180c7967)

### 🏗️ Chores & maintenance
- docs(changelog): v2.1.7 [skip ci] (bf9944a5)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.1.7...v2.1.8)

---


## v2.1.7 — 2026-05-02

### 🔧 Other changes
- release: v2.1.7 - uninstaller wipes state dir + windows admin check (205747d1)
- Set version to v2.1.6 [skip ci] (83916645)

### 🏗️ Chores & maintenance
- ci: bump Go image to 1.26 for dependency update job (76fbf19a)
- docs(changelog): v2.1.6 [skip ci] (2e6c4ad9)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.1.6...v2.1.7)

---


## v2.1.6 — 2026-05-02

### 🔧 Other changes
- release: v2.1.6 (79ede596)
- Set version to v2.1.5 [skip ci] (1ba63c5e)

### 🏗️ Chores & maintenance
- docs(changelog): v2.1.5 [skip ci] (2de673f8)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.1.5...v2.1.6)

---


## v2.1.5 — 2026-05-02

### 🐛 Fixes
- fix: AGENT_BACKEND_URL takes priority over DB api_base_url in install scripts (feaa2f9)
- fix: AGENT_BACKEND_URL takes priority over DB api_base_url in install scripts (136d2d5)

### 🔧 Other changes
- release: v2.1.5 (f48b452)
- Set version to v2.1.4 [skip ci] (4a33159)

### 🏗️ Chores & maintenance
- docs(changelog): v2.1.4 [skip ci] (099e7a1)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.1.4...v2.1.5)

---


## v2.1.4 — 2026-05-01

### ✨ Features
- feat: reverse-proxy mode with ACME-friendly TLS termination (9a279a9)

### 🔧 Other changes
- release: v2.1.4 (ca26c50)
- Bootstrap: chmod AppRole credential files 0o444 (was 0o400) (9ad4280)
- Include FRONTEND_HOSTNAME/ALT_NAMES in PKI frontend role allowed_domains (8c5c531)
- Default mTLS host port to 10443 (was 8443) (c087a5e)
- Set version to v2.1.3 [skip ci] (a5bc970)

### 🏗️ Chores & maintenance
- docs(changelog): v2.1.3 [skip ci] (49b7986)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v2.1.3...v2.1.4)

---


## v2.1.3 — 2026-05-01

### ✨ Features
- feat(operator+ui): Phase 6 - Vault-enrolled K8s operator + /openbao reverse-proxy (44eedf3)
- feat(setup): add 'Public URL' as wizard Step 2 (16936ec)
- feat(setup): drop ACME/CORS/URL fields from .env in favour of Setup Wizard (bc719dd)
- feat(setup): zero-config helm install + make/setup.cmd wrappers (5d2006c)
- feat(setup): bootstrap.sh + bootstrap.ps1 to auto-generate .env (6c78921)

### 🐛 Fixes
- fix(bootstrap): probe PKI issuer via list_issuers, not read_ca_certificate (0bac182)
- fix(backend): drop stale crypto imports + serialize init_db across workers (d132c22)

### 🔧 Other changes
- release: v2.1.3 (7d6df28)
- OpenBao Phase 5c + finalisation: raft HA, schema migration, changelog (84bba50)
- OpenBao Phase 5: in-cluster OpenBao + auto-init + Vault K8s auth (a5f02cf)
- OpenBao Phase 4e: Vault-backed install-token signing (Ed25519 Transit) (468720f)
- OpenBao Phase 4d: drop legacy bearer auth, mTLS-only agent identity (ff71837)
- agent: ignore built binaries (agent.exe was accidentally committed) (c4ecfb4)
- agent: gofmt + comment cleanup (formatter) (3d9d11e)
- OpenBao Phase 4c: Go agent rewrite for mTLS via Vault PKI (44becfc)
- OpenBao Phase 4b: agent enrolment via Vault AppRole + wrapped secret_id (a4afa61)
- OpenBao Phase 4a: Vault helpers for agent enrolment (4eb1b54)
- OpenBao Phase 3: customer cert keys + EAB via Transit (ea8d14e)
- Set version to v1.3.2 [skip ci] (fe8940d)
- OpenBao Phase 2: app secrets to KV (OIDC, SMTP, providers, ACME, TOTP) (a07ea9e)
- OpenBao Phase 1: Vault client, bootstrap CLI, compose integration (1c05f4b)
- RFC 0001: OpenBao integration design (294d362)
- Set version to v1.3.1 [skip ci] (402adb5)
- Set version to v1.3.0 [skip ci] (ecad9cf)
- Set version to v1.2.2 [skip ci] (e5199bf)
- Set version to v1.2.1 [skip ci] (96fe5f6)
- Set version to v1.2.0 [skip ci] (5d6c199)
- Set version to v1.1.5 [skip ci] (7660554)
- Set version to v1.1.4 [skip ci] (a5888d2)
- Set version to v1.1.3 [skip ci] (007508e)
- Set version to v1.1.2 [skip ci] (dc00eef)
- Set version to v1.1.1 [skip ci] (7ff9c26)
- Set version to v1.1.0 [skip ci] (2d2a009)
- Set version to v1.0.7 [skip ci] (5829fe6)
- Set version to v1.0.6 [skip ci] (98d28ee)
- Set version to v1.0.5 [skip ci] (ebe529c)
- Set version to v1.0.4 [skip ci] (ce9e580)
- Set version to v1.0.3 [skip ci] (47ba003)
- Set version to v1.0.2 [skip ci] (f023fa9)
- Set version to v5.2.5 [skip ci] (ba8a256)
- Set version to v5.2.4 [skip ci] (1ff514f)
- Set version to v5.2.3 [skip ci] (58af978)
- Set version to v5.2.1 [skip ci] (ca4bf12)
- Set version to v5.2.0 [skip ci] (f7a325f)
- Set version to v5.1.30 [skip ci] (c79abab)
- Set version to v5.1.29 [skip ci] (934087b)
- Set version to v5.1.28 [skip ci] (cf86d84)
- Set version to v5.1.27 [skip ci] (d2aa042)
- Set version to v5.1.26 [skip ci] (94f0c3c)
- Set version to v5.1.25 [skip ci] (876a594)
- Set version to v5.1.24 [skip ci] (286458f)
- Set version to v5.1.23 [skip ci] (e0c08c5)
- Set version to v5.1.22 [skip ci] (1e8afe2)
- Set version to v5.1.21 [skip ci] (bc3f0ac)
- Set version to v5.1.20 [skip ci] (36c92ed)
- Set version to v5.1.19 [skip ci] (bb7e168)
- Set version to v5.1.18 [skip ci] (48e9967)
- Set version to v5.1.17 [skip ci] (2c230d4)
- Set version to v5.1.16 [skip ci] (d3c70b6)

### 🏗️ Chores & maintenance
- chore(release): pin compose images to :latest, document v6.0.0 (972d935)
- ci: build :openbao-beta images on every push to feature/openbao (c52f881)
- docs(changelog): add 'Action Required' upgrade notes for v6.0.0 (e4adc7c)
- docs(changelog): v1.3.2 [skip ci] (ae99cd8)
- docs(changelog): v1.3.1 [skip ci] (3bb7f40)
- docs(changelog): v1.3.0 [skip ci] (075b857)
- docs(changelog): v1.2.2 [skip ci] (07d3d66)
- docs(changelog): v1.2.1 [skip ci] (ab3f88d)
- docs(changelog): v1.2.0 [skip ci] (ce46082)
- docs(changelog): v1.1.5 [skip ci] (c1d6c68)
- docs(changelog): v1.1.4 [skip ci] (7c353f1)
- docs(changelog): v1.1.3 [skip ci] (0a1e819)
- docs(changelog): v1.1.2 [skip ci] (0034d21)
- docs(changelog): v1.1.1 [skip ci] (e92dd68)
- docs(changelog): v1.1.0 [skip ci] (05b9576)
- docs(changelog): v1.0.7 [skip ci] (39d7abe)
- docs(changelog): v1.0.6 [skip ci] (7641886)
- docs(changelog): v1.0.5 [skip ci] (8ee1e5a)
- docs(changelog): v1.0.4 [skip ci] (afb5e32)
- docs(changelog): v1.0.3 [skip ci] (5580d10)
- docs(changelog): v1.0.2 [skip ci] (f9cdf12)
- docs(changelog): v5.2.5 [skip ci] (44e0eb9)
- docs(changelog): v5.2.4 [skip ci] (1108a90)
- docs(changelog): v5.2.3 [skip ci] (6248692)
- docs(changelog): v5.2.1 [skip ci] (b2f735a)
- docs(changelog): v5.2.0 [skip ci] (2754b58)
- docs(changelog): v5.1.30 [skip ci] (5c9d9b1)
- docs(changelog): v5.1.29 [skip ci] (cfeeb4f)
- docs(changelog): v5.1.28 [skip ci] (15fca97)
- docs(changelog): v5.1.27 [skip ci] (2cc03c4)
- docs(changelog): v5.1.26 [skip ci] (ec788b1)
- docs(changelog): v5.1.25 [skip ci] (c1d73ac)
- docs(changelog): v5.1.24 [skip ci] (2e7dcb6)
- docs(changelog): v5.1.23 [skip ci] (1bd797d)
- docs(changelog): v5.1.22 [skip ci] (f158302)
- docs(changelog): v5.1.21 [skip ci] (686e3d2)
- docs(changelog): v5.1.20 [skip ci] (cf344d7)
- docs(changelog): v5.1.19 [skip ci] (92c5655)
- docs(changelog): v5.1.18 [skip ci] (d8bd3fa)
- docs(changelog): v5.1.17 [skip ci] (cf5edfe)
- docs(changelog): v5.1.16 [skip ci] (2683282)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v1.3.2...v2.1.3)

---



## v2.5.5 — 2026-05-03

### 🛠️ CI fix — drop GitLab CR base image mirror
- The mirror approach (copying upstream base images into
  `ghcr.certdax.com/certdax/certdax/{library,distroless}/*`)
  produced "Invalid tag: missing manifest digest" errors during
  release builds because GitLab Container Registry returned manifest
  responses without the expected digest field for OCI manifest
  lists copied via `docker buildx imagetools create`.
- Dockerfiles now pull directly from `docker.io/library` and
  `gcr.io/distroless` again. The release build job logs in to
  Docker Hub up-front using the existing `DOCKERHUB_USER` /
  `DOCKERHUB_TOKEN` CI variables so anonymous rate limits no longer
  apply. The weekly mirror schedule still exists but is now a
  belt-and-braces measure rather than a hard dependency.


## v2.5.4 — 2026-05-03

### 🛠️ CI fix — base image mirror path
- Mirrored base images are now pushed under
  `ghcr.certdax.com/certdax/certdax/library/*` and
  `ghcr.certdax.com/certdax/certdax/distroless/*`. The GitLab
  Container Registry only accepts pushes to paths that resolve to a
  real GitLab project, so the previous top-level `library/` and
  `distroless/` paths returned `insufficient_scope`. `BASE_REGISTRY`
  / `DISTROLESS_REGISTRY` defaults in all four Dockerfiles
  (backend, frontend, agent, kubernetes-operator) updated to match.


## v2.5.3 — 2026-05-02

### 🚀 High-availability hardening (Helm chart)
- **Backend PodDisruptionBudget.** `pdb-backend.yaml` keeps voluntary
  disruptions (node drains, autoscaler evictions) from taking down
  more than one backend replica at a time.
- **OpenBao auto-unseal sidecar.** New busybox sidecar in the
  `certdax-openbao` StatefulSet replays the unseal key from the
  `certdax-openbao-keys` Secret every 10s, so the pod recovers on
  its own from any restart without manual `bao operator unseal`.
- **`wait-for-vault` init container hardened.** Now polls
  `/v1/sys/seal-status` for `initialized=true && sealed=false`
  instead of just probing the TCP port, so backend pods no longer
  crash-loop when Vault is reachable-but-sealed (e.g. just after a
  restore or reconcile).
- **OpenBao PDB** added so single-replica file-storage deployments
  can never be evicted out from under the auto-unseal sidecar.

### 🐛 Fixes
- **Audit-log preview / export no longer 502s on large logs.** Three
  independent issues compounded into a generic
  `Could not generate audit log preview` in the UI:
  1. Frontend axios had a 10s global timeout — PDF generation for
     a few thousand rows easily exceeds that, so the browser aborted
     with `NS_BINDING_ABORTED` before any backend response. The
     audit-log export, monthly-report download and report preview
     now use a 300s per-call timeout.
  2. Backend memory limit (`512Mi`) was too tight for reportlab to
     render larger PDFs, so the worker was OOM-killed (exit 137)
     mid-stream and nginx returned 502
     (`upstream prematurely closed connection`). Default backend
     limits raised to `1Gi` memory / `1000m` CPU (request: `256Mi`).
  3. The `kubernetes` auth method in OpenBao was configured with
     the bootstrap Job's own short-lived projected ServiceAccount
     token as `token_reviewer_jwt`. After ~1h that token expired,
     OpenBao could no longer call TokenReview, every backend login
     started returning `403 permission denied`, and pods crashed at
     startup. The bootstrap now configures kubernetes auth without
     a `token_reviewer_jwt`, letting OpenBao use its own continuously
     rotated pod ServiceAccount token via `disable_local_ca_jwt=false`.


## v2.5.2 — 2026-05-02

### ✨ Features
- **Optional PROXY-protocol listener on port 8444 (off by default).**
  Frontend nginx can now expose a second HTTPS listener that speaks
  the HAProxy PROXY protocol (v1/v2) so the real client IP survives
  an upstream stream proxy doing TLS pass-through. Without it, hosts
  reaching CertDax via an upstream nginx (or via WireGuard / VPN /
  NAT) all show up with the upstream's IP. Direct TLS clients keep
  using `8443` unchanged. Wire your upstream as:
  `stream { server { listen 443; proxy_pass certdax:8444; proxy_protocol on; } }`.
  Configurable via two new env vars rendered into a snippet by
  `frontend/entrypoint.sh`:
  - `STREAM_PROXY_ENABLED` — opens the 8444 listener when `true`.
  - `STREAM_PROXY_TRUSTED_IPS` — comma- / whitespace-separated list of
    IPs / CIDRs allowed to send PROXY headers (one
    `set_real_ip_from` line per entry; without entries the rewrite is
    silently ignored).
- **`bootstrap.sh` / `bootstrap.ps1` interview extended** to ask
  about the upstream stream proxy and prompt for the trusted source
  IP(s) so neither needs to be hand-edited in `.env` afterwards.

### 🏗️ Build / CI
- **Mirror upstream base images.** All Dockerfiles now pull base images
  from `ghcr.certdax.com/library` (and `ghcr.certdax.com/distroless`
  for the operator) by default, decoupling the release pipeline from
  Docker Hub's anonymous pull rate limit which broke the v2.5.1
  release build. Override at build time with
  `--build-arg BASE_REGISTRY=docker.io/library`.
- **`mirror-base-images` CI job.** New scheduled job
  (`MIRROR_BASE_IMAGES=true`, runs in the existing `update-deps`
  stage alongside `update-go-dependencies`) that copies the upstream
  multi-arch manifest lists into ghcr.certdax.com using
  `docker buildx imagetools create`. Schedule it weekly together
  with the Go-deps refresh.


## v2.5.1 — 2026-05-02

### � Fixes
- **Linux agent: cleaner logs during transient backend blips.** When
  the backend is briefly unreachable (502/503/504 from the nginx
  edge), the Linux agent now treats the failure the same as a
  transport-layer error: a single `Network connectivity lost`
  warning, then silence until recovery, ending with
  `Network connectivity restored (was offline for ...)`. Previously
  every poll/heartbeat would log a separate `[WARN] ... returned
  status 502` line, matching the noisier pre-Windows behaviour.

### �🔒 Security hardening
- **nginx server tokens off.** The HTTP `Server` header no longer leaks
  the nginx version (`nginx/1.29.x` &rarr; `nginx`).
- **Stronger response headers.** Added `Content-Security-Policy`,
  `Cross-Origin-Opener-Policy`, `Cross-Origin-Resource-Policy`, and
  tightened `Strict-Transport-Security` (now 2 years + `preload`),
  `X-Frame-Options: DENY` and `Referrer-Policy: no-referrer`.
- **OpenBao introspection paths blocked at the edge.** Requests to
  `/openbao/v1/sys/*` (except `sys/wrapping/unwrap`),
  `/openbao/v1/identity/*`, and unscoped `/openbao/v1/auth/token/*`
  now return 404 from nginx so external callers can no longer learn
  OpenBao's version, cluster ID, seal status, mount layout or
  policies. Agents and operators continue to use AppRole login,
  wrap-token unwrap, transit and pki_internal as before.
- **`/health` slimmed down.** The public liveness endpoint now returns
  only `{"status":"ok"}`; vault address, auth method and token TTL are
  no longer leaked to unauthenticated callers.


## v2.5.0 — 2026-05-02

### ✨ Features
- **Group assignment in Ansible bootstrap.** The Linux + Windows
  bootstrap installers now accept `CERTDAX_GROUPS` (or `--groups` /
  `-Groups`) &mdash; a comma-separated list of agent-group names to
  attach the new agent to. Missing groups are auto-created. Pairs
  naturally with Ansible's `group_names` magic variable so your
  inventory layout (`webservers`, `haproxy`, `prod`, &hellip;)
  propagates straight into CertDax without any UI clicks.


## v2.4.1 — 2026-05-02

### ✨ Features
- **Ansible uninstaller scripts.** Companion scripts to the v2.4.0
  bootstrap installers: `agent/ansible/uninstall.sh` and
  `agent/ansible/uninstall.ps1` stop and remove the service, delete
  the binary, config and state directories, and &mdash; if
  `CERTDAX_URL` + `CERTDAX_API_KEY` are provided &mdash; also delete
  the matching agent record from the CertDax dashboard so the host
  is fully cleaned up server-side as well as locally. Served publicly
  at `GET /api/agents/install/ansible-uninstall.{sh,ps1}`. Supports
  `--keep-remote` (local cleanup only) and `--keep-local` (only
  delete the dashboard record).


## v2.4.0 — 2026-05-02

### ✨ Features
- **Detailed Windows OS detection.** The agent now reports the full
  Windows release in its heartbeat, e.g. `Windows 11 Pro 24H2 (Build
  26100)` or `Windows Server 2022 Datacenter (Build 20348)`, instead
  of the bare string `Windows`. Linux already reported the
  `PRETTY_NAME` from `/etc/os-release` (e.g. `Ubuntu 24.04.1 LTS`).
  The Windows variant is implemented in `agent/osinfo_windows.go` via
  `HKLM\\SOFTWARE\\Microsoft\\Windows NT\\CurrentVersion` and corrects
  the `Windows 10`-vs-`Windows 11` ProductName quirk using the build
  number.
- **Ansible / unattended bootstrap installers.** Two scripts under
  `agent/ansible/` (`install.sh` and `install.ps1`) wrap the existing
  install flow with API-key authentication. They auto-detect the
  hostname (e.g. `dietpi.local` -> agent name `dietpi`,
  `WIN-FOO.corp.local` -> `WIN-FOO`), call `POST /api/agents` to
  create the agent record, then download and execute the per-agent
  install script. The backend now serves them publicly at
  `GET /api/agents/install/ansible.sh` and
  `GET /api/agents/install/ansible.ps1` so Ansible playbooks can
  `curl | sh` / `iwr | iex` without vendoring. See
  [`agent/ansible/README.md`](agent/ansible/README.md) for ready-to-use
  Ansible playbook snippets.


## v2.3.0 — 2026-05-02

### ✨ Features
- **K8s operator: CA trust-anchor distribution.** The Kubernetes
  operator now mirrors the agent `ca-cert` behaviour from v2.2.0. When
  a CertDaxCertificate references a self-signed CA, the operator
  materialises an `Opaque` secret with a single `ca.crt` entry instead
  of a `kubernetes.io/tls` secret. This lets you mount your internal
  CA into pods (e.g. via `volumeMounts` -> `/etc/ssl/certs/`) without
  ever exposing the CA private key to the cluster.

### 🔒 Security
- Backend `GET /k8s/certificate/selfsigned/{id}` now strips
  `private_key_pem` from the response when the certificate is a CA
  (defense in depth, regardless of how the operator was configured).
- The operator transparently handles a Secret type switch (TLS ↔
  Opaque) by deleting and recreating the secret, since Kubernetes
  forbids changing a Secret's type in place.


## v2.2.0 — 2026-05-02

### ✨ Features
- **`ca-cert` deploy format — distribute trust anchors safely.** A new
  deploy format writes only the public CA certificate (`<name>-ca.crt`)
  to the agent host, never the private key. Use it to push your
  internal Root CA / intermediate CA to agent hosts so OS / browsers /
  services trust it. CAs may now be assigned to agents and agent
  groups again, but only with this format — the backend rejects any
  other format for `is_ca=true` certificates and the UI auto-locks the
  format dropdown when a CA is selected. (Defense in depth: the
  `agent/cert/{deployment_id}` endpoint also strips the private key
  whenever the cert is a CA, regardless of format.)

### 🔄 Reverted
- The blanket CA-assignment block from v2.1.9 has been replaced by the
  format guard above. The original goal — never write a CA private key
  to a host — is now enforced at three layers (request validation,
  response payload, and on-disk file set) instead of by refusing the
  whole assignment.


## v2.1.9 — 2026-05-02

### 🔒 Security
- **Refuse to deploy CA certificates to agents.** Both the agent and
  agent-group assignment endpoints now reject self-signed certificates
  with `is_ca=true`. Previously the UI listed CAs as selectable deploy
  targets, which would have written the CA private key (the trust
  anchor for code-signing the Windows agent binary and — when used as
  the internal CA — the mTLS chain) to the agent host filesystem. The
  frontend assignment dropdown now also filters out CAs.


## v2.1.8 — 2026-05-02

### 🐛 Fixes
- **Windows installer: use `certutil` for CA cert install.** On hosts
  with Microsoft Defender Tamper Protection enabled, the
  `Import-Certificate` PowerShell cmdlet fails with `Access is denied`
  even from an elevated session, because the PKI module's writes into
  `Cert:\LocalMachine\Root` are blocked. `certutil.exe -addstore -f Root`
  uses a different CryptoAPI code path that Tamper Protection allows,
  and is what the NSIS installer already uses. The PowerShell installer
  now tries `certutil` first and falls back to `Import-Certificate`,
  with a clear error message pointing at Tamper Protection / ASR / GPO
  if both fail.


## v2.1.7 — 2026-05-02

### 🐛 Fixes
- **Linux uninstaller now removes agent state directory.** The
  uninstaller previously left `/var/lib/certdax/` in place, which
  contains the cached mTLS client cert, key and Vault token. After a
  reinstall the agent would reuse the old cert (with the previous
  agent's CN), causing every request to be rejected with HTTP 401.
  `rm -rf /var/lib/certdax` is now part of the self-uninstall script.
- **Windows installer: runtime Administrator check.** The
  `#Requires -RunAsAdministrator` directive is silently ignored when the
  script is piped through `iwr | iex`, so users running a non-elevated
  PowerShell session got an opaque `Access is denied` error from
  `Import-Certificate`. The installer now performs an explicit
  `WindowsPrincipal` check at startup and aborts with a clear message
  asking the user to re-run from an elevated PowerShell.


## v2.1.6 — 2026-05-02

### 🐛 Fixes
- **Install script: CA cert used for binary download.** The agent binary
  is served over the mTLS endpoint which uses the internal CertDax CA.
  `curl` failed to verify the certificate, causing the binary download to
  fail silently and the service to crash with `status=203/EXEC`. The
  install script now writes the CA chain to a temp file and passes it to
  `curl --cacert` for the binary download.
- **Install script: exit on failed binary download.** Previously the
  script continued (writing config + systemd unit) even if no binary
  was downloaded. Now it exits with an error unless an existing binary
  is already present at the install path.


## v2.1.5 — 2026-05-02

### 🐛 Fixes
- **Install script uses correct mTLS port.** `AGENT_BACKEND_URL` (which
  includes the mTLS port, e.g. `:10443`) now takes priority over the
  dashboard's API Base URL (which is the frontend URL without port).
  Previously the DB value won, causing install scripts to generate an
  agent config pointing at port 443 instead of 10443.
- **Makefile `clean` target** added: `make clean` runs
  `docker compose down -v` to wipe volumes for a truly clean reinstall.


## v2.1.4 — 2026-05-02

### 🐛 Fixes
- **Bootstrap credential permissions.** The OpenBao bootstrap container
  wrote `role_id` / `secret_id` files as `0o400 root:root`, which the
  non-root backend then could not read — startup failed with
  `"VAULT_ROLE_ID is empty and no role_id file found"`. Files are now
  written `0o444` so the backend can read them via its read-only mount.
- **PKI "frontend" role allowed_domains.** Setting `FRONTEND_HOSTNAME`
  to a custom value (e.g. a public FQDN) caused the frontend container's
  cert-issue request to fail with HTTP 400 ("common name not allowed by
  this role"). The bootstrap now reads `FRONTEND_HOSTNAME` and
  `FRONTEND_ALT_NAMES` and merges them into the role's allowed_domains.

### ✨ Improvements
- **Default external mTLS port is now 10443** (was 8443). Port 8443 is
  commonly used by other Docker stacks (mailcow's nginx-mailcow binds
  `127.0.0.1:8443` for SOGo / SnappyMail). The container internal
  listener stays on 8443; only the host-side port mapping and external
  URLs change. Override with `FRONTEND_HTTPS_PORT` in `.env`.
- **Reverse-proxy mode (`BEHIND_REVERSE_PROXY=true`)** for ACME-friendly
  TLS termination. The frontend container serves the dashboard over
  plain HTTP on `:8081` so a public-CA reverse proxy (nginx, Apache,
  HAProxy, Traefik) can terminate TLS with Let's Encrypt. Agent /
  Kubernetes-operator mTLS endpoints stay on the mTLS listener with the
  internal CertDax CA — they cannot be terminated by a public-CA proxy.
- **Interactive bootstrap.sh / bootstrap.ps1** asks once whether the
  install will sit behind a reverse proxy and pre-fills `.env`
  accordingly (`FRONTEND_HOSTNAME`, `BEHIND_REVERSE_PROXY`,
  `AGENT_BACKEND_URL`, `INSTALL_BOOTSTRAP_URL`).
- **`PUBLIC_HTTPS_PORT` env var** parametrises the HTTP→HTTPS redirect
  target so reverse-proxy users land on the correct external port.
- Documentation: new "Remote reverse proxy (WireGuard / VPN)" and
  "Recipe: stream a TCP port through nginx" sections covering the
  `stream {}` module, dual-stack IPv4/IPv6 listening, SNI routing, and
  PROXY protocol.


## v2.1.3 — 2026-05-01

### ⚠️ Action Required (upgrade from 5.x)

1. **Provision OpenBao before backend rollout.** With `openbao.enabled=true`
   (default) the chart bootstraps a single-node OpenBao + post-install Jobs
   automatically. With an external Vault, set `openbao.enabled=false`,
   `openbao.externalAddr`, and run `python -m app.bootstrap.vault` once
   against your cluster.
2. **Re-enrol every existing agent.** Bearer-token auth is gone — on
   first contact after upgrade, agents will be rejected by nginx (no
   client cert) and disappear from the dashboard until re-enrolled. Open
   each agent in the UI → *Re-enrol* → run the new install bundle on the
   host. The old `/agents/{id}/regenerate-token` endpoint has been
   removed; use `/agents/{id}/re-enroll` + `/agents/{id}/install-token`.
3. **Front the agent ingress with mTLS-terminating nginx.** See
   `docs/nginx-agent-mtls.example.conf` — public 443 (UI/API) stays as-is,
   a separate 8443 listener terminates mTLS and forwards
   `X-SSL-Client-Verify` + `X-SSL-Client-S-DN`. The frontend nginx
   stanza now strips those headers from the public path.
4. **Database migration runs automatically** on first backend start:
   adds `vault_role_name` + `cert_serial` to `deployment_targets`, drops
   `agent_token_hash`. Take a DB backup first if you're paranoid.
5. **Old encryption keys (Fernet) are no longer used.** You can remove
   `CERTDAX_ENCRYPTION_KEY` from your env after the migration succeeds —
   all secret material is now in Vault.

### 💥 Breaking
- **OpenBao integration**: every long-lived secret (customer cert keys, app
  secrets, agent enrolment, mTLS PKI, install-token signing) now lives in
  OpenBao/Vault. Single-binary CertDax with Fernet-encrypted DB columns is
  gone. New deployments require Vault to be reachable; the bundled Helm chart
  ships an in-cluster OpenBao by default.
- Agent identity is now mTLS only — the legacy `Authorization: Bearer …`
  agent-token path has been removed. Old agents must be re-enrolled.
- `deployment_targets.agent_token_hash` column dropped (auto-migrated).

### ✨ Features
- Phase 2: app secrets (OIDC, SMTP, providers, ACME, TOTP) moved to KV v2
- Phase 3: customer cert private keys + EAB credentials wrapped via Transit
- Phase 4a/4b: per-agent AppRole + wrapped secret_id enrolment
- Phase 4c: Go agent rewrite — unwraps secret_id, AppRole login,
  PKI-issued mTLS cert with 50%-lifetime renewLoop, hot-reloading TLS client
- Phase 4d: nginx mTLS proxy contract (`X-SSL-Client-*`), header stripping
- Phase 4e: install tokens are now Ed25519 JWTs signed by Vault Transit
- Phase 5: Helm chart with bundled OpenBao StatefulSet, post-install init Job
  (operator init + unseal loop, persists keys to a K8s Secret), Kubernetes
  auth method, bootstrap Job runs `app.bootstrap.vault`
- Phase 5c: Helm chart now supports `storage.type=raft` with multi-replica
  HA — init Job bootstraps pod-0 as raft leader and joins followers
  automatically
- Phase 6: K8s operator now enrols against OpenBao at startup (AppRole +
  wrap_token), receives an mTLS client cert from `pki_internal/issue/operator`,
  and posts heartbeats over mTLS. The dashboard emits a Vault-aware Helm
  install snippet; bundle is one-shot.
- OpenBao reverse-proxy at `/openbao/` on the public TLS port — single
  inbound endpoint for remote agents and operators in disconnected clusters.
  Backend derives `vault_addr` from the dashboard's URL, so no hardcoded
  hostnames in the install bundle.
- Schema: added `vault_role_name` + `cert_serial` to `deployment_targets`
  and `k8s_operators`

---


## v1.3.2 — 2026-05-01

### 🔧 Other changes
- Audit OIDC logins and fix Clear Filters stale state on Audit log page (0250232)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v1.3.1...v1.3.2)

---


## v1.3.1 — 2026-04-30

### 🔧 Other changes
- Data-driven Month/Year dropdowns on Audit log and Reports pages (13d53ee)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v1.3.0...v1.3.1)

---


## v1.3.0 — 2026-04-30

### ✨ Features
- feat(reports): split audit log into its own PDF export and embed previews (e017a60)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v1.2.2...v1.3.0)

---


## v1.2.2 — 2026-04-30

### 🐛 Fixes
- fix(ui): colorize audit log filter buttons (b403352)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v1.2.1...v1.2.2)

---


## v1.2.1 — 2026-04-28

### 🐛 Fixes
- fix(ui): polish audit log filters with monthly range and styled clear (38ef27f)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v1.2.0...v1.2.1)

---


## v1.2.0 — 2026-04-28

### ✨ Features
- feat(ui): add date and user filters to audit log (d961c09)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v1.1.5...v1.2.0)

---


## v1.1.5 — 2026-04-28

### 🐛 Fixes
- fix(ui): humanize and timezone-correct audit log table (4473f27)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v1.1.4...v1.1.5)

---


## v1.1.4 — 2026-04-28

### 🐛 Fixes
- fix(reports): include failed deployments without deployed_at (a72a3c8)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v1.1.3...v1.1.4)

---


## v1.1.3 — 2026-04-28

### 🐛 Fixes
- fix(reports): humanize resource column in PDF audit log (323ebc3)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v1.1.2...v1.1.3)

---


## v1.1.2 — 2026-04-28

### 🐛 Fixes
- fix(reports): use 12h clock in PDF for zones that conventionally use it (e4c36bd)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v1.1.1...v1.1.2)

---


## v1.1.1 — 2026-04-28

### 🐛 Fixes
- fix: PDF page-flow + timezone picker single-result selection (6fb5ff0)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v1.1.0...v1.1.1)

---


## v1.1.0 — 2026-04-28

### ✨ Features
- feat(reports): include self-signed certs and redesign monthly PDF (538f8f7)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v1.0.7...v1.1.0)

---


## v1.0.7 — 2026-04-28

### 🐛 Fixes
- fix(reports): drop redundant per-row timezone label (23bd3d5)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v1.0.6...v1.0.7)

---


## v1.0.6 — 2026-04-28

### 🐛 Fixes
- fix(reports): show deployment common name and use admin timezone (4a37963)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v1.0.5...v1.0.6)

---


## v1.0.5 — 2026-04-28

### ✨ Features
- feat: monthly PDF reports and audit log (a7c1902)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v1.0.4...v1.0.5)

---


## v1.0.4 — 2026-04-28

### 🐛 Fixes
- fix(profile): sync in-app notifications toggle with browser permission and certdax-notif-prompt-choice (4c66591)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v1.0.3...v1.0.4)

---


## v1.0.3 — 2026-04-28

### ✨ Features
- feat(profile): collapsible notification preferences and proper grid alignment (8bf9e1f)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v1.0.2...v1.0.3)

---


## v1.0.2 — 2026-04-28

### ✨ Features
- feat(profile): per-user notification preferences and equal-height columns (80b77b7)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v5.2.5...v1.0.2)

---


## v5.2.5 — 2026-04-28

### ✨ Features
- feat(profile): place password change card in right column next to TOTP (3a21f51)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v5.2.4...v5.2.5)

---


## v5.2.4 — 2026-04-28

### ✨ Features
- feat(profile): two-column layout on wide screens, single column on mobile (53f1a1a)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v5.2.3...v5.2.4)

---


## v5.2.3 — 2026-04-28

### 🐛 Fixes
- fix(profile): remove duplicate orphaned JSX block causing TS1381 build failure (388c74d)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v5.2.2...v5.2.3)

---


## v5.2.1 — 2026-04-28

### ✨ Features
- feat(auth): self-service TOTP enrolment from user profile (91e41a2)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v5.2.0...v5.2.1)

---


## v5.2.0 — 2026-04-28

### ✨ Features
- feat(auth): require TOTP/2FA enrolment with admin policy and reset (b639d30)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v5.1.30...v5.2.0)

---


## v5.1.30 — 2026-04-27

### 🐛 Fixes
- fix(agent): also remove certificates from Windows certificate store on uninstall (5798804)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v5.1.29...v5.1.30)

---


## v5.1.29 — 2026-04-27

### ✨ Features
- feat(agent,backend,frontend): opt-in deletion of deployed certificate files on uninstall (8915679)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v5.1.28...v5.1.29)

---


## v5.1.28 — 2026-04-27

### ✨ Features
- feat(agent): clean up deployed certificate files on self-uninstall (0934bb5)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v5.1.27...v5.1.28)

---


## v5.1.27 — 2026-04-27

### 🐛 Fixes
- fix(agent/linux): delay self-uninstaller and capture systemd-run errors (28f462f)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v5.1.26...v5.1.27)

---


## v5.1.26 — 2026-04-27

### 🐛 Fixes
- fix(agent/linux): write uninstall script outside PrivateTmp namespace (c7a86eb)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v5.1.25...v5.1.26)

---


## v5.1.25 — 2026-04-27

### 🐛 Fixes
- fix(backend): explicitly purge agent child rows on delete/uninstall ack (6fce4ee)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v5.1.24...v5.1.25)

---


## v5.1.24 — 2026-04-27

### 🐛 Fixes
- fix(backend): cascade delete certificate deployments when agent removed (1f588cf)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v5.1.23...v5.1.24)

---


## v5.1.23 — 2026-04-27

### 🐛 Fixes
- fix(agent,backend): make graceful uninstall robust against transient failures (7cc8518)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v5.1.22...v5.1.23)

---


## v5.1.22 — 2026-04-27

### 🐛 Fixes
- fix(frontend/agents): surface pending uninstall state and stay on detail page after graceful delete (b989764)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v5.1.21...v5.1.22)

---


## v5.1.21 — 2026-04-27

### 🐛 Fixes
- fix(frontend): K8s operator detail mobile portrait layout (b2f4233)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v5.1.20...v5.1.21)

---


## v5.1.20 — 2026-04-27

### ✨ Features
- feat(frontend): replace agent delete confirms with proper modal (53623d9)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v5.1.19...v5.1.20)

---


## v5.1.19 — 2026-04-27

### ✨ Features
- feat(frontend): safer agent/operator delete flow (cafa59e)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v5.1.18...v5.1.19)

---


## v5.1.18 — 2026-04-27

### 🐛 Fixes
- fix(agent/windows): use locale-independent XML for uninstall scheduled task (d42f589)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v5.1.17...v5.1.18)

---


## v5.1.17 — 2026-04-25

### 🐛 Fixes
- fix(notifications): apply admin timezone to deployment email timestamps (01ad752)

### 🔧 Other changes
- Set version to v5.1.15 [skip ci] (201664c)
- Set version to v5.1.14 [skip ci] (0f50f9b)
- Set version to v5.1.13 [skip ci] (80c3da0)
- Set version to v5.1.12 [skip ci] (47e5f55)

### 🏗️ Chores & maintenance
- docs(changelog): v5.1.15 [skip ci] (cf3dc29)
- docs(changelog): v5.1.14 [skip ci] (a11e8a2)
- docs(changelog): v5.1.13 [skip ci] (d8ab128)
- docs(changelog): v5.1.12 [skip ci] (f5b0414)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v5.1.16...v5.1.17)

---


## v5.1.16 — 2026-04-25

### 🐛 Fixes
- fix(notifications): emit k8s deployment success on first ready observation (1909b63)

### 🏗️ Chores & maintenance
- chore(helm): bump certdax-operator to 0.4.0 and certdax to 0.2.8 (e63bb6a)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v5.1.15...v5.1.16)


---


## v5.1.15 — 2026-04-25

### ✨ Features
- feat(notifications): per-template recipient routing & deployment emails (d9b67bc)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v5.1.14...v5.1.15)

---


## v5.1.14 — 2026-04-25

### 🐛 Fixes
- fix(frontend): auto-refresh app version after backend upgrade (7f20cae)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v5.1.12...v5.1.14)

---


## v5.1.13 — 2026-04-25

### 🐛 Fixes
- fix(frontend): auto-refresh app version after backend upgrade (7f20cae)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v5.1.12...v5.1.13)

---


## v5.1.12 — 2026-04-25

### 🐛 Fixes
- fix(agent/windows): run uninstaller via Scheduled Task to escape service Job (000277f)

### 🔧 Other changes
- chart version bump kubernetes operator (9393848)
- Set version to v5.1.11 [skip ci] (1180dd1)
- Set version to v5.1.10 [skip ci] (5759249)
- Set version to v5.1.9 [skip ci] (b0c4c4d)
- Set version to v5.1.8 [skip ci] (8fbcbf9)
- Set version to v5.1.6 [skip ci] (7ab472c)
- Set version to v5.1.5 [skip ci] (8aed52c)
- Set version to v5.1.4 [skip ci] (7b7f3d7)
- Set version to v5.1.3 [skip ci] (779cd51)
- Set version to v4.1.3 [skip ci] (0ec34b6)
- Set version to v3.1.3 [skip ci] (39c91ed)
- Set version to v2.0.1 [skip ci] (088d5e3)
- Set version to v1.1.12 [skip ci] (66c4877)
- Set version to v1.1.11 [skip ci] (11cbac9)

### 🏗️ Chores & maintenance
- docs(changelog): v5.1.11 [skip ci] (06a172a)
- docs(changelog): v5.1.10 [skip ci] (4926572)
- docs(changelog): v5.1.9 [skip ci] (85d24b8)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v5.1.11...v5.1.12)

---


## v5.1.11 — 2026-04-24

### ✨ Features
- feat(ci): sync tagged commit into default branch before build (6638354)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v5.1.10...v5.1.11)

---


## v5.1.10 — 2026-04-24

### 🐛 Fixes
- fix(agent/windows): detach uninstaller from service job object (b8f91f2)

### 🔧 Other changes
- update (c65794c)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v5.1.9...v5.1.10)

---


## v5.1.9 — 2026-04-24

### 🐛 Fixes
- fix(ci): support shell executor in create-release (apk/apt/yum fallback) (5dc2568)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v5.1.8...v5.1.9)

---


All notable changes to CertDax are documented here.

---

## 2026-04-21

### Agent — Self-Update improvements
- **Fixed infinite update loop** — the agent now passes its running version in the update check request instead of relying on the potentially stale value stored in the database. This prevents a restart cycle where the agent would see itself as outdated immediately after updating.
- **Fixed Windows file lock error** — the new binary is now downloaded to the system temp directory before the service is stopped. A detached PowerShell script stops the service, replaces the binary, and restarts the service, avoiding the file lock held by the running process.

### Backend — Version & Operator notifications
- **New CertDax version email** — the scheduler checks for a new release once every 24 hours. When a newer version is found, all admin users receive a one-time email notification. Uses the distributed lock so only one backend instance sends the email in a scaled deployment.
- **Kubernetes Operator outdated email** — the scheduler now checks all registered operators daily. If an operator is running a major version behind the current CertDax release, the group members receive a reminder email. The reminder is sent once per outdated major version and clears automatically when the operator is updated.

### Email template editor
- **New templates** — `operator_outdated` and `new_version_available` are now available in the template editor and can be fully customized.
- **Fixed preview rendering** — variables used inside HTML attributes (e.g. `href="{{reset_url}}"`) were incorrectly wrapped in a `<span>` element, causing the button style to leak as visible text. The preview renderer now substitutes attribute-context variables with plain text first.
- **Variable tooltips** — hovering over an available variable chip in the editor now shows a tooltip describing what the variable contains and when it is populated.
