# 📦 물류 데일리 브리핑 (Logistics Daily Brief)

매일 아침 물류업계 핵심 이슈와 관심 기업 3곳(**CJ대한통운**, **롯데글로벌로지스**, **BGF로지스**)의 최근 24시간 뉴스를 자동 수집·요약하여 **GitHub Pages 웹 대시보드**로 배포하는 Python 프로젝트입니다.

---

## 주요 기능

- **구글 뉴스 RSS 자동 수집**: 한국어/한국 지역 Google News RSS에서 최근 24시간 이내 기사만 수집하고, 유사 제목 중복 기사를 자동 제거합니다. (특정 키워드 수집 실패 시 로그만 남기고 계속 진행)
- **Gemini 2.5 Flash AI 요약**: 제공된 RSS 제목·요약문만 근거로 사실 기반 핵심 3줄 요약과 원문 링크를 정리합니다.
  1. 오늘의 물류업계 핵심 이슈 (최대 5건)
  2. CJ대한통운 주요 동향 (최대 5건)
  3. 롯데글로벌로지스 주요 동향 (최대 5건)
  4. BGF로지스 주요 동향 (최대 5건)
- **모던 반응형 웹 대시보드**: PC/모바일 지원, 라이트/다크 모드 토글, 최종 업데이트 시각(KST) 표시, 상단 드롭다운(`archive/dates.json`)으로 과거 날짜 브리핑 열람 가능
- **무인 자동화 (GitHub Actions)**: 컴퓨터가 꺼져 있어도 매일 오전 **06:30(KST)** 자동 실행 및 배포 (수동 실행 버튼 지원)

---

## 폴더 구조

```text
logistics-brief/
├── .github/workflows/daily_brief.yml  # 매일 06:30 KST 자동 실행 워크플로우
├── src/
│   ├── config.py                      # config.yaml 로더
│   ├── collector.py                   # Google News RSS 수집 및 중복 제거
│   ├── summarizer.py                  # Gemini 2.5 Flash 요약기
│   └── generator.py                   # HTML 대시보드 및 날짜별 아카이브 생성기
├── templates/dashboard.html           # 반응형 카드 UI 템플릿
├── docs/                              # GitHub Pages 배포 폴더 (자동 생성)
│   ├── index.html                     # 최신 브리핑
│   └── archive/
│       ├── dates.json                 # 아카이브 날짜 목록
│       └── YYYY-MM-DD.html            # 일자별 과거 브리핑
├── main.py                            # 실행 진입점
├── config.yaml                        # 기업·업계 키워드 및 수집 설정
├── requirements.txt                   # Python 패키지 목록
└── .env.example                       # API 키 설정 예시
```

---

## 1. Gemini API 키 발급 방법

1. [Google AI Studio](https://aistudio.google.com/apikey)에 Google 계정으로 로그인합니다.
2. **Create API key** 버튼을 클릭해 새 API 키를 발급받습니다.
3. 발급된 키를 안전한 곳에 복사해 둡니다. (절대 GitHub 공개 저장소에 직접 올리지 마세요!)

---

## 2. 로컬 환경에서 테스트하기

Python 3.10 이상이 설치되어 있어야 합니다.

### Windows (PowerShell)
```powershell
# 1) 가상환경 생성 및 활성화
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 2) 패키지 설치
pip install -r requirements.txt

# 3) .env 파일 생성 후 GEMINI_API_KEY 입력
Copy-Item .env.example .env
# 메모장 등으로 .env 파일을 열어 GEMINI_API_KEY=발급받은키 입력 후 저장

# 4) 실행
python main.py
```

### macOS / Linux
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# .env 파일에 GEMINI_API_KEY 입력 후 저장
python main.py
```

실행이 끝나면 `docs/index.html` 파일을 브라우저로 열어 결과를 확인할 수 있습니다.

---

## 3. GitHub에 올리고 자동 실행 & 웹 대시보드 켜기

### ① GitHub 저장소 생성 및 푸시
1. GitHub에서 새 저장소(예: `logistics-brief`)를 생성합니다.
2. 로컬 폴더에서 Git 초기화 후 푸시합니다. (`.env`는 `.gitignore`에 포함되어 업로드되지 않습니다.)
   ```powershell
   git init
   git add .
   git commit -m "feat: initial logistics daily brief setup"
   git branch -M main
   git remote add origin https://github.com/<내-아이디>/logistics-brief.git
   git push -u origin main
   ```

### ② GitHub Secrets에 `GEMINI_API_KEY` 등록
1. GitHub 저장소 상단 메뉴에서 **Settings** → 왼쪽 메뉴 **Secrets and variables** → **Actions** 클릭
2. **New repository secret** 클릭
3. **Name**: `GEMINI_API_KEY`
4. **Secret**: 발급받은 Gemini API 키 붙여넣기 → **Add secret** 클릭

### ③ GitHub Pages 활성화
1. 저장소 상단 **Settings** → 왼쪽 메뉴 **Pages** 클릭
2. **Build and deployment** → **Source**: `Deploy from a branch` 선택
3. **Branch**: `main`, 폴더: `/docs` 선택 후 **Save** 클릭
4. 잠시 후 상단에 대시보드 주소(`https://<내-아이디>.github.io/logistics-brief/`)가 표시됩니다.

### ④ 첫 실행 테스트 (수동 실행)
1. 저장소 상단 **Actions** 탭 클릭
2. 왼쪽에서 **Daily Logistics Brief** 워크플로우 선택
3. 오른쪽 **Run workflow** 버튼 클릭 → 실행 완료 후 1~2분 뒤 GitHub Pages 주소에 접속해 대시보드를 확인합니다.

이후부터는 **매일 오전 6시 30분(KST)**에 자동으로 실행되어 최신 브리핑이 업데이트됩니다.

---

## 4. 키워드 및 관심 기업 변경

코드를 수정할 필요 없이 `config.yaml` 파일에서 기업명, 검색 키워드, 수집 시간(`hours_limit`), 키워드당 최대 기사 수(`max_articles_per_keyword`)를 자유롭게 수정할 수 있습니다.
