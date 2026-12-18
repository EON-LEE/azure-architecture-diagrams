# azure-architecture-diagrams

Microsoft 공식 아이콘과 Microsoft Learn의 다이어그램 지침에 따라 Azure 서비스 아키텍처 다이어그램을 그리는 에이전트 스킬입니다. 에이전트가 YAML 사양을 작성하면 렌더러가 draw.io, SVG, PNG 파일을 만들고 레이아웃과 디자인을 검증합니다. `--pptx`를 지정하면 편집 가능한 PowerPoint도 만들고, `--editable-png`를 지정하면 draw.io 원본을 내장한 PNG도 만듭니다.

## 기능

- **공식 아이콘:** Azure, Microsoft Fabric, Microsoft 365, Power Platform, Microsoft Entra, Dynamics 365의 6개 아이콘 팩을 씁니다. 아이콘은 Microsoft 공식 배포처에서 내려받아 사용자 캐시에 저장합니다.
- **참조 아키텍처 스타일:** 기본 스타일 `reference`는 얇은 직각 범위 경계, 64px 공식 아이콘, 직교선, 선 옆의 번호 배지, 오른쪽 단계 패널, 아래쪽 공통 서비스 밴드로 그립니다. `card` 스타일은 노드를 상자형 카드로 그립니다.
- **자동 격자 배치(선택):** `layout: grid`와 노드별 `pos: [열, 행]`을 쓰면 렌더러가 그룹 테두리, 행·열 간격, 캔버스, 패널, 밴드의 크기를 계산합니다. 레이블이 있는 직선 연결과 그룹 제목의 폭만큼 간격을 넓힙니다. 그룹 테두리는 구성원 노드만 감싸며, 구성원이 아닌 노드가 테두리 안에 들어가면 사양 오류를 냅니다. `layout`을 생략하면 기존 수동 좌표 배치를 쓰며 결과가 바뀌지 않습니다.
- **추적 가능한 흐름:** 화살표는 `from`에서 `to`로만 향합니다. 패널 단계에 연결 ID 목록을 지정하면 존재하지 않는 연결, 맞지 않는 배지, 중복 번호를 확인합니다.
- **간결한 기본 경로:** 경로 좌표가 없으면 정렬된 노드는 직선으로 연결하고, 그 외에는 노드·아이콘·기존 글자를 피하는 짧은 직교 경로를 찾습니다. 아이콘 없는 외부 주체는 중립 테두리 상자로 표시합니다.
- **draw.io 편집 원본:** 노드는 아이콘과 레이블을 담은 컨테이너이고 연결선은 노드에 연결됩니다. 연결선 레이블과 선 옆 번호 배지는 연결선의 자식이므로 draw.io에서 노드를 옮겨도 선을 따라 움직입니다. `--editable-png`는 PNG 안에 draw.io 원본 전체(모든 페이지)를 넣습니다.
- **PowerPoint 출력:** `--pptx`로 페이지마다 슬라이드를 만듭니다. 텍스트·범위 경계·번호 배지·경로는 개별 도형으로 편집할 수 있습니다. 공식 아이콘은 원본 SVG와 PNG 대체 이미지를 함께 내장합니다. 경로는 자유형 선이며 노드를 이동해도 자동으로 다시 연결되지 않습니다. 아이콘 내부 SVG 경로를 개별 도형으로 분해하지 않습니다.
- **자동 검증:** 겹침, 캔버스 이탈, 글자 잘림, 엣지 교차, 큰 빈 공간, 정렬 어긋남을 검사합니다. 대비가 WCAG 2.1 기준보다 낮거나 흐름을 색으로만 구분하면 경고합니다.
- **수동 설계 검토:** 검증기는 그림의 구조와 가독성을 검사합니다. Azure 서비스 호환성·네트워크 위치·권한·설계 설명의 의미까지 증명하지 않으며, Learn 근거와 실제 설계에 대한 검토가 필요합니다.
- **출처 기록:** `icon-provenance.json`에 아이콘별 출처 URL, 이용 조건, SHA-256 해시, 사용 위치를 기록합니다.
- **네트워크 없이 쓰기:** `icon_tool.py bundle`로 아이콘과 PyYAML을 넣은 업로드용 스킬 ZIP(오프라인 번들)을 만듭니다. Microsoft 365 Copilot이나 Copilot Studio처럼 스킬 스크립트가 네트워크에 접근하지 못하는 환경에 한 번 업로드하면 실행 중에 아이콘을 내려받을 필요가 없습니다.

## 구성

모든 경로는 `skills/azure-architecture-diagram/` 아래에 있습니다. 스킬 문서는 한국어로 작성했습니다.

| 경로 | 내용 |
| --- | --- |
| [`SKILL.md`](skills/azure-architecture-diagram/SKILL.md) | 작업 절차, 다이어그램 규칙, 디자인 기준, 명령 |
| [`scripts/`](skills/azure-architecture-diagram/scripts) | 렌더러 `render.py`와 아이콘 도구 `icon_tool.py`(내려받기, 검색, 오프라인 번들) |
| [`references/spec-format.md`](skills/azure-architecture-diagram/references/spec-format.md) | YAML 사양의 모든 키, 좌표 표현식, 엣지 경로 지정 방법 |
| [`references/style-guide.md`](skills/azure-architecture-diagram/references/style-guide.md) | 배치 순서, 디자인 기능, 검증 코드별 수정 방법, PNG 점검 목록 |
| [`references/icon-catalog.md`](skills/azure-architecture-diagram/references/icon-catalog.md) | 아이콘 팩, 키 형식, 자주 쓰는 키, 대체 아이콘, 이용 조건, 네트워크 없이 쓰는 오프라인 번들 |
| [`references/learn-sources.md`](skills/azure-architecture-diagram/references/learn-sources.md) | 근거로 쓰는 Microsoft Learn 문서와 각 문서에서 가져온 규칙 |
| [`examples/baseline-web-app.yaml`](skills/azure-architecture-diagram/examples/baseline-web-app.yaml) | 영역 중복 App Service 기준 아키텍처의 예시 사양(수동 배치) |
| [`examples/baseline-web-app-grid.yaml`](skills/azure-architecture-diagram/examples/baseline-web-app-grid.yaml) | 같은 기준 아키텍처를 `layout: grid`로 작성한 예시 사양 |

## 요구 사항

- Python 3. Windows의 Python 3.12에서 확인했습니다.
- Python 패키지 `pyyaml`, `pillow`, `playwright`, `python-pptx`(`--pptx`용). 목록은 스킬 폴더의 `requirements.txt`에 있습니다.
- PNG 출력용 브라우저. 렌더러는 Microsoft Edge, Google Chrome, Playwright Chromium 순서로 찾습니다.
- 한글 글꼴. 렌더러는 Windows의 맑은 고딕, macOS의 Apple SD Gothic Neo, Linux의 Noto Sans CJK KR을 찾습니다.

## 설치

GitHub Copilot은 개인 스킬을 홈 디렉터리의 `~/.copilot/skills`에 저장합니다. 자세한 내용은 [GitHub 문서의 Agent skills](https://docs.github.com/en/copilot/concepts/customizations/agent-skills)에 있습니다. 다음 두 방법 중 하나로 설치합니다.

### GitHub CLI로 설치

GitHub CLI의 `gh skill`은 미리 보기 기능입니다. 명령과 동작은 바뀔 수 있습니다.

```
gh skill install EON-LEE/azure-architecture-diagrams azure-architecture-diagram --agent github-copilot --scope user
```

### 직접 복사

1. 저장소를 복제합니다.

   ```
   git clone https://github.com/EON-LEE/azure-architecture-diagrams.git
   ```

2. 스킬 폴더를 개인 스킬 폴더에 복사합니다.

   Windows PowerShell:

   ```powershell
   New-Item -ItemType Directory -Force "$HOME\.copilot\skills" | Out-Null
   Copy-Item -Recurse azure-architecture-diagrams\skills\azure-architecture-diagram "$HOME\.copilot\skills\"
   ```

   macOS, Linux:

   ```bash
   mkdir -p ~/.copilot/skills
   cp -R azure-architecture-diagrams/skills/azure-architecture-diagram ~/.copilot/skills/
   ```

한 저장소에서만 쓰려면 그 저장소의 `.github/skills` 폴더에 스킬 폴더를 복사합니다.

## 준비

설치한 스킬 폴더에서 다음 명령을 실행합니다.

1. 패키지를 설치합니다.

   ```
   python -m pip install -r requirements.txt
   ```

2. Edge와 Chrome이 모두 없으면 Playwright Chromium을 설치합니다.

   ```
   python -m playwright install chromium
   ```

3. 공식 아이콘을 내려받습니다. 대부분의 다이어그램은 `azure` 팩만 씁니다. 아이콘은 사용자 캐시에 저장됩니다.

   ```
   python scripts/icon_tool.py fetch --packs azure
   ```

   다른 팩은 사양에서 쓸 때만 받습니다. 사양이 쓰는 팩이 없으면 렌더러가 없는 팩을 모두 한 메시지로 알리고, 한 번에 내려받는 명령을 출력합니다.

Windows PowerShell에서 한글 메시지가 깨지면 명령 전에 `$env:PYTHONIOENCODING='utf-8'`을 실행합니다.

## Microsoft 365 Copilot·Copilot Studio에서 쓰기

Microsoft 365 Copilot이나 Copilot Studio에 업로드한 스킬은 스크립트가 네트워크에 접근할 수 없고 패키지를 설치할 수 없습니다. 그래서 스킬이 실행 중에 아이콘을 내려받지 못합니다. 이전 버전은 이때 아이콘 압축 파일을 직접 받아 가져오라고 안내했으므로, 에이전트가 압축 파일 업로드를 요청할 수 있었습니다. 스킬 패키지에는 `.zip`, `.tgz`, `.svg` 파일을 넣을 수 없으므로 아이콘 압축 파일을 스킬에 그대로 넣을 수도 없습니다.

이런 환경에서는 네트워크가 되는 컴퓨터에서 오프라인 번들을 만들어 스킬로 한 번 업로드합니다. 오프라인 번들은 아이콘을 JSON 파일로 바꿔 넣은 스킬 ZIP입니다.

1. 설치한 스킬 폴더에서 쓸 아이콘 팩을 내려받습니다.

   ```
   python scripts/icon_tool.py fetch --packs azure,fabric,m365
   ```

2. 번들 ZIP을 만듭니다. 출력 파일은 스킬 폴더 밖에 둡니다.

   Windows PowerShell:

   ```powershell
   python scripts/icon_tool.py bundle --out "$HOME\Downloads\azure-architecture-diagram-skill.zip"
   ```

   macOS, Linux:

   ```bash
   python scripts/icon_tool.py bundle --out ~/Downloads/azure-architecture-diagram-skill.zip
   ```

3. ZIP을 스킬로 업로드합니다.
   - Microsoft 365 Copilot: **Plugins** > **Add** > **Upload**
   - Copilot Studio: 에이전트의 **Build** 탭 > **Skills** > **Add skill** > **Upload a skill**

- 번들의 최상위에는 `SKILL.md`가 있습니다. 아이콘은 `icons/팩 이름.json`에, PyYAML(MIT 라이선스)은 `scripts/yaml/`에 들어 있습니다.
- `bundle`은 `SKILL.md`의 이름과 설명 형식, 길이, 파일 형식이 업로드 규칙에 맞는지 검사합니다.
- 번들에는 Microsoft 아이콘이 들어 있습니다. 번들을 저장소에 커밋하거나 공개 위치에 올리지 않습니다.
- 실제 Microsoft 365 Copilot과 Copilot Studio에서의 업로드와 실행은 확인하지 않았습니다. 실행 환경에 한글 글꼴이 없으면 렌더링이 실패하고, 브라우저가 없으면 PNG를 만들 수 없습니다.

자세한 절차, 호스트별 업로드 한도, 확인한 범위는 [아이콘 카탈로그의 네트워크 없이 쓰기](skills/azure-architecture-diagram/references/icon-catalog.md#네트워크-없이-쓰기)에 있습니다.

## 사용

스킬을 설치한 뒤 에이전트에게 Azure 아키텍처 다이어그램을 요청합니다. 예를 들면 다음과 같습니다.

- "Azure 아키텍처 그려줘. Front Door, App Service, SQL Database로 구성한 웹 앱이야."
- "Draw a reference architecture for a zone-redundant App Service web app."

스킬이 안내하는 주요 단계는 다음과 같습니다. 전체 절차는 [`SKILL.md`](skills/azure-architecture-diagram/SKILL.md)에 있습니다.

1. Microsoft Learn에서 가장 가까운 참조 아키텍처를 찾아 서비스, 흐름, 범위 경계를 확인합니다.
2. 공식 아이콘 키를 찾아 YAML 사양을 작성합니다.
3. 패널 단계마다 관련 `edges` ID를 기록하고 `--strict` 옵션으로 렌더링합니다.
4. PNG와 `review-scope` 결과를 확인하고 서비스 경계·흐름·네트워크 의미를 Learn 근거에 맞춰 사람이 검토합니다.

### 렌더러 직접 실행

스킬 폴더에서 다음 명령을 실행하면 예시 사양을 렌더링합니다.

```
python scripts/render.py examples/baseline-web-app.yaml --out out/baseline-web-app --strict
```

자동 격자 배치 예시는 다음 명령으로 렌더링합니다.

```
python scripts/render.py examples/baseline-web-app-grid.yaml --out out/baseline-web-app-grid --strict
```

PowerPoint도 함께 만들려면 명령에 `--pptx`를 추가합니다. `--pptx`를 추가해도 다른 결과물은 바뀌지 않습니다. `--no-png --pptx`에서도 아이콘의 PNG 대체 이미지를 만들 브라우저가 필요합니다. 여러 페이지는 하나의 `.pptx`에 들어가며, 슬라이드 크기는 가장 넓은 페이지와 가장 높은 페이지를 기준으로 통일합니다. 작은 페이지는 비율을 유지한 채 가운데 배치합니다.

이미지 한 파일로 편집 원본까지 전달하려면 `--editable-png`를 추가합니다. PNG마다 draw.io 원본 전체(모든 페이지)를 넣은 `.drawio.png`를 만듭니다. `--no-png`와 함께 쓸 수 없습니다.

편집 원본을 전달할 때는 SVG 기반 PNG만 보지 말고 draw.io와 PowerPoint 자체에서 열거나 이미지로 내보내 확인합니다. 구체적인 절차와 제한은 [스타일 가이드](skills/azure-architecture-diagram/references/style-guide.md)의 출력 형식 검토를 따릅니다. draw.io나 PowerPoint에서 고친 내용은 YAML 사양에 반영되지 않습니다.

| 결과물 | 내용 |
| --- | --- |
| `{name}.drawio` | 편집할 수 있는 원본 |
| `{name}.png`, `{name}.svg` | 문서와 발표에 쓰는 이미지 |
| `{name}.pptx` | `--pptx`로 만드는 편집 가능한 PowerPoint |
| `{name}.drawio.png` | `--editable-png`로 만드는, draw.io 원본을 내장한 PNG |
| `{name}-validation.json` | 페이지별 검증 결과 |
| `icon-provenance.json` | 사용한 아이콘의 출처 URL, 이용 조건, SHA-256 해시, 사용 위치 |

`--strict` 성공은 구조·레이아웃 경고가 없다는 뜻이며 아키텍처 정확성이나 배포 준비 완료를 의미하지 않습니다. 검증 보고서는 제한 범위를 `review-scope` 항목으로 항상 기록합니다.

| 종료 코드 | 의미 |
| --- | --- |
| 0 | 오류가 없습니다. `--strict`에서는 경고도 없습니다. |
| 1 | 레이아웃 오류가 있습니다. `--strict`에서는 경고도 포함합니다. |
| 2 | 사양 오류, 아이콘 오류, PNG 또는 PPTX 출력 오류가 있거나 옵션 조합이 잘못되었습니다. PNG 출력 오류가 나도 SVG와 draw.io 파일은 저장됩니다. |

회귀 검사는 저장소 루트에서 `python -m unittest discover -s tests -v`로 실행합니다.

## 라이선스와 아이콘 이용 조건

- 이 저장소의 코드와 문서는 [MIT 라이선스](LICENSE)를 따릅니다.
- 이 저장소에는 아이콘 파일이 없습니다. `icon_tool.py fetch`가 Microsoft 공식 배포처에서 아이콘을 내려받습니다.
- `icon_tool.py bundle`이 만든 ZIP에는 아이콘과 PyYAML(MIT 라이선스)이 들어 있습니다. 이 ZIP은 저장소에 커밋하거나 공개 위치에 올리지 않습니다. 저장소의 `.gitignore`는 `*.zip`을 제외합니다.
- 이 저장소의 MIT 라이선스는 아이콘에 적용되지 않습니다. 아이콘에는 팩마다 정한 이용 조건이 적용됩니다. 예를 들어 Microsoft는 Azure 아이콘을 아키텍처 다이어그램, 교육 자료, 문서에 쓰도록 허용합니다.
- 렌더러가 만든 PNG, SVG, draw.io, PowerPoint 파일에는 아이콘이 들어 있습니다. 결과물을 배포하기 전에 [아이콘 카탈로그의 이용 조건](skills/azure-architecture-diagram/references/icon-catalog.md#이용-조건)을 확인합니다.
