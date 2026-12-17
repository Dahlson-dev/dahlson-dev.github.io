# Dahlson 홈페이지 파일 기반 수정 가이드

이 홈페이지는 별도의 관리자(admin) 페이지나 DB/ASP 서버 없이 **`data/` 폴더의 JSON 파일만 수정하면 전체 사이트와 AI 검색용 파일(`llms.txt`, `llms-full.txt`, `sitemap.xml`, JSON-LD)이 자동으로 갱신**되도록 구성되어 있습니다.

---

## 1. 어떤 파일을 수정하면 되나요?

| 수정할 내용 | 파일 경로 |
| --- | --- |
| 회사명, 주소, 전화/팩스/이메일, 도메인(`baseUrl`), 메인 슬라이더, 문의 폼 설정 | `data/site.json` |
| 회사 소개(About), 사업 영역(Business 4개 항목), 홈 FAQ | `data/pages.json` |
| 제품 카테고리, 세부 제품, 설명, 제품 이미지, 스펙 표, 도면/데이터시트 링크 | `data/products.json` |
| 대체 품번표 (Omron / Panasonic / Honeywell ↔ Dahlson Cross-Reference) | `data/cross-reference.json` |
| 제품 사진·도면·PDF 파일 추가 | `upload/` 폴더 내 해당 제품 번호 폴더 |

---

## 2. 수정 방법 (두 가지 중 편한 방법 선택)

### 방법 A: GitHub 웹사이트에서 바로 수정 (설치 불필요, 가장 간편)
1. GitHub 저장소(`https://github.com/Dahlson-dev/dahlson-dev.github.io`)에서 `data/` 폴더 안의 원하는 `.json` 파일을 클릭합니다.
2. 오른쪽 상단의 **연필 아이콘(Edit this file)** 을 눌러 내용을 수정합니다.
3. **Commit changes** 버튼을 눌러 `main` 브랜치에 저장합니다.
4. 약 20~30초 후 GitHub Actions(`Build Static Site & AI Search Files`)가 자동으로 `scripts/build.py`를 실행해 모든 HTML 페이지, `llms.txt`, `llms-full.txt`, `sitemap.xml`을 재생성하고 배포합니다.

### 방법 B: 내 PC(로컬)에서 수정 후 push
1. `data/*.json` 파일을 편집기로 수정합니다.
2. 터미널에서 아래 명령어로 정적 페이지를 재생성합니다:
   ```bash
   python scripts/build.py
   ```
3. 브라우저로 확인한 뒤 Git으로 커밋 및 push합니다:
   ```bash
   git add -A
   git commit -m "Update product catalog"
   git push
   ```

---

## 3. 자주 하는 작업 예시

### (1) 제품 스펙 표에 모델 1개 추가하기 (`data/products.json`)
해당 제품의 `specs.rows` 배열에 한 줄을 추가하면 됩니다.
- 일반 텍스트: `"OMP-A620"`
- 표 안에 제품 사진 넣기: `"img:upload/38/620.jpg"`
- 표 안에 도면/PDF 다운로드 링크 넣기: `"file:upload/56/M1-1487.png"`

### (2) 대체 품번(Cross-Reference) 추가하기 (`data/cross-reference.json`)
`entries` 배열에 아래 형식으로 항목을 추가합니다:
```json
{
  "dahlsonPart": "OMP-A620",
  "category": "Photo Micro Sensor",
  "compatibleBrands": "Omron / Panasonic",
  "replaces": ["EE-SX670", "PM-K44"],
  "productLink": "product.html?pfNo=17&pNo=38"
}
```

### (3) 자체 도메인(`https://www.dahlson.co.kr`) 연결 시
1. GitHub 저장소 **Settings → Pages → Custom domain**에 도메인을 등록합니다.
2. `data/site.json`의 `"baseUrl"` 값을 `"https://www.dahlson.co.kr"`로 변경하고 커밋하면, 모든 페이지의 `canonical`, Open Graph, JSON-LD, `sitemap.xml`, `robots.txt`, `llms.txt` 주소가 자동으로 새 도메인으로 바뀝니다.

### (4) Contact Us 폼에서 바로 메일 수신하기 (선택 사항)
- 기본 설정에서는 `SEND` 클릭 시 방문자의 메일 앱(`mailto:sales@dahlson.co.kr`)이 열립니다.
- 메일 앱 없이 웹에서 바로 전송되게 하려면 [Formspree](https://formspree.io) 무료 폼을 생성한 뒤 발급받은 URL(예: `https://formspree.io/f/xxxxxxxx`)을 `data/site.json`의 `contactForm.formspreeEndpoint`에 입력하면 됩니다.

### (5) Google Analytics 4 (GA4) 및 Search Console 연동
- GA4 측정 ID(`G-XXXXXXXXXX`)가 있다면 `data/site.json`의 `"ga4MeasurementId"`에 입력 후 커밋하면 전 페이지에 자동 삽입됩니다.
- Google Search Console에서 `https://dahlson-dev.github.io/` 속성을 등록하고 `https://dahlson-dev.github.io/sitemap.xml`을 제출하면 구글 색인 반영이 빨라집니다.

---

## 4. 주의 사항
- JSON 파일 수정 시 마지막 항목 뒤에 쉼표(`,`)를 남기지 않도록 주의해 주세요.
- 파일명 대소문자를 정확히 일치시켜 주세요. (GitHub Pages는 Linux 기반이라 `oem_1.JPG`와 `oem_1.jpg`를 다르게 인식합니다.)
- **DB 비밀번호 등 민감한 정보는 절대 이 저장소에 올리지 마세요.**
