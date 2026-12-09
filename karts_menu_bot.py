import os
import json
import datetime
import requests
from bs4 import BeautifulSoup

# =====================================================================
# 1. 환경 변수 및 설정
# =====================================================================
# 카카오톡 API 토큰 (GitHub Secrets 또는 로컬 환경변수에서 불러옴)
KAKAO_REST_API_KEY = os.environ.get("KAKAO_REST_API_KEY", "YOUR_REST_API_KEY")
KAKAO_REFRESH_TOKEN = os.environ.get("KAKAO_REFRESH_TOKEN", "YOUR_REFRESH_TOKEN")
KAKAO_CLIENT_SECRET = os.environ.get("KAKAO_CLIENT_SECRET", "")
# 한예종 누리포털 실제 주간 식단 조회 URL
MENU_URL = "https://nuri.karts.ac.kr/nuri/notice2/getWeekMenuView2.do"
LOGIN_PAGE_URL = "https://nuri.karts.ac.kr/nuri/login.do"


def get_today_menu():
    """
    한예종 누리포털(getWeekMenuView2.do)에서 오늘 날짜의 점심, 저녁 식단을 크롤링하는 함수입니다.
    HTML 테이블 형태와 JSON 응답 형태 모두 대응하도록 작성되었습니다.
    """
    # 한국 시간(KST) 기준 오늘 날짜 구하기
    kst = datetime.timezone(datetime.timedelta(hours=9))
    today = datetime.datetime.now(kst)
    today_ymd = today.strftime("%Y%m%d")       # 예: 20261210
    today_str = today.strftime("%Y-%m-%d")     # 예: 2026-12-10
    today_md = today.strftime("%m.%d")         # 예: 12.10
    today_md_slash = today.strftime("%m/%d")   # 예: 12/10
    today_day_num = f"{today.day}일"           # 예: 10일
    date_display = today.strftime("%m월 %d일 (%a)")

    # 요일 매핑 (0:월 ~ 6:일)
    weekdays_kr = ["월", "화", "수", "목", "금", "토", "일"]
    today_weekday_kr = weekdays_kr[today.weekday()]  # 예: 목

    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Referer": LOGIN_PAGE_URL,
        "X-Requested-With": "XMLHttpRequest"
    }

    lunch_menu = ""
    dinner_menu = ""

    try:
        # GET 또는 POST 요청 시도 (누리포털 표준 게시판/팝업 응답 처리)
        response = requests.get(MENU_URL, headers=headers, timeout=15)
        if response.status_code != 200 or len(response.text.strip()) < 20:
            response = requests.post(MENU_URL, headers=headers, data={"searchDate": today_ymd}, timeout=15)
        response.raise_for_status()

        raw_text = response.text.strip()

        # 1) 응답이 JSON 형태인 경우 처리
        if raw_text.startswith("{") or raw_text.startswith("["):
            data = json.loads(raw_text)
            items = data if isinstance(data, list) else data.get("list", data.get("resultList", data.get("data", [])))
            for item in items:
                item_str = json.dumps(item, ensure_ascii=False)
                if any(d in item_str for d in [today_ymd, today_str, today_md, today_md_slash]):
                    # 중식/석식 필드명 후보 탐색
                    for k, v in item.items():
                        if not v:
                            continue
                        val_clean = str(v).replace("<br>", "\n").replace("<br/>", "\n").replace("<br />", "\n").strip()
                        if any(word in k.lower() for word in ["lunch", "중식", "점심", "menu1", "bap1"]):
                            lunch_menu = val_clean
                        elif any(word in k.lower() for word in ["dinner", "석식", "저녁", "menu2", "bap2"]):
                            dinner_menu = val_clean

        # 2) 응답이 HTML(주간 식단표 테이블) 형태인 경우 처리
        if not lunch_menu and not dinner_menu:
            soup = BeautifulSoup(raw_text, "html.parser")
            # <br> 태그를 줄바꿈 문자로 미리 변환
            for br in soup.find_all("br"):
                br.replace_with("\n")

            tables = soup.find_all("table")
            for table in tables:
                rows = table.find_all("tr")
                if not rows:
                    continue

                # [패턴 A] 가로형 주간 식단표 (열 헤더에 월/화/수/목/금 또는 날짜가 있고, 행에 중식/석식이 있는 경우)
                header_cells = rows[0].find_all(["th", "td"])
                target_col_idx = -1
                for idx, cell in enumerate(header_cells):
                    h_text = cell.get_text(strip=True)
                    if (
                        today_str in h_text
                        or today_md in h_text
                        or today_md_slash in h_text
                        or today_day_num in h_text
                        or f"({today_weekday_kr})" in h_text
                    ):
                        target_col_idx = idx
                        break

                if target_col_idx != -1:
                    for row in rows[1:]:
                        cols = row.find_all(["th", "td"])
                        if len(cols) > target_col_idx:
                            row_label = cols[0].get_text(strip=True)
                            cell_text = cols[target_col_idx].get_text(separator="\n", strip=True)
                            if any(w in row_label for w in ["중식", "점심"]):
                                lunch_menu = cell_text
                            elif any(w in row_label for w in ["석식", "저녁"]):
                                dinner_menu = cell_text
                    if lunch_menu or dinner_menu:
                        break

                # [패턴 B] 세로형 주간 식단표 (각 행이 날짜별이고, 열에 중식/석식이 나뉘어 있는 경우)
                for row in rows:
                    row_text = row.get_text(" ", strip=True)
                    if any(d in row_text for d in [today_str, today_md, today_md_slash, f"({today_weekday_kr})"]):
                        cols = row.find_all(["th", "td"])
                        # 보통 [날짜/요일, 중식, 석식] 또는 [날짜/요일, 조식, 중식, 석식] 순서
                        if len(cols) == 3:
                            lunch_menu = cols[1].get_text(separator="\n", strip=True)
                            dinner_menu = cols[2].get_text(separator="\n", strip=True)
                        elif len(cols) >= 4:
                            lunch_menu = cols[2].get_text(separator="\n", strip=True)
                            dinner_menu = cols[3].get_text(separator="\n", strip=True)
                        if lunch_menu or dinner_menu:
                            break

        # 파싱 결과가 비어있을 경우 디버깅을 위해 원본 텍스트 일부를 로그에 출력
        if not lunch_menu and not dinner_menu:
            print("⚠️ 식단 파싱 결과 없음. 서버 응답 원본 일부(디버깅용):")
            print(raw_text[:800])
            lunch_menu = "등록된 중식 메뉴가 없거나 표 구조를 확인 중입니다."
            dinner_menu = "등록된 석식 메뉴가 없거나 표 구조를 확인 중입니다."

        # 카카오톡 텍스트 메시지 글자수 제한 대비 깔끔하게 정리
        lunch_menu = lunch_menu if lunch_menu else "등록된 중식 메뉴가 없습니다."
        dinner_menu = dinner_menu if dinner_menu else "등록된 석식 메뉴가 없습니다."

        message_text = (
            f"🍽️ [한예종 오늘의 식단]\n"
            f"📅 날짜: {date_display}\n\n"
            f"☀️ [점심 메뉴]\n{lunch_menu}\n\n"
            f"🌙 [저녁 메뉴]\n{dinner_menu}"
        )
        return message_text

    except Exception as e:
        print(f"식단 정보를 가져오는 중 오류 발생: {e}")
        return f"🍽️ [한예종 식단 알림]\n오늘({date_display}) 식단 정보를 불러오지 못했습니다.\n오류: {e}"


def refresh_kakao_access_token():
    """
    카카오톡 Access Token은 6시간마다 만료되므로,
    유효기간이 긴 Refresh Token(2달)을 이용해 새로운 Access Token을 발급받습니다.
    """
    url = "https://kauth.kakao.com/oauth/token"
    data = {
        "grant_type": "refresh_token",
        "client_id": KAKAO_REST_API_KEY,
        "refresh_token": KAKAO_REFRESH_TOKEN
    }
    if KAKAO_CLIENT_SECRET:
        data["client_secret"] = KAKAO_CLIENT_SECRET

    response = requests.post(url, data=data)
    tokens = response.json()

    if "access_token" in tokens:
        return tokens["access_token"]
    else:
        raise Exception(f"토큰 갱신 실패: {tokens}")


def send_kakao_message(text):
    """
    카카오톡 '나에게 보내기' API를 호출하여 메시지를 전송합니다.
    """
    try:
        access_token = refresh_kakao_access_token()
    except Exception as e:
        print(e)
        return

    url = "https://kapi.kakao.com/v2/api/talk/memo/default/send"
    headers = {
        "Authorization": f"Bearer {access_token}",
        "Content-Type": "application/x-www-form-urlencoded"
    }

    # 카카오톡 기본 텍스트 템플릿 구성
    template_object = {
        "object_type": "text",
        "text": text,
        "link": {
            "web_url": LOGIN_PAGE_URL,
            "mobile_web_url": LOGIN_PAGE_URL
        },
        "button_title": "누리포털 바로가기"
    }

    data = {
        "template_object": json.dumps(template_object, ensure_ascii=False)
    }

    response = requests.post(url, headers=headers, data=data)
    result = response.json()

    if result.get("result_code") == 0:
        print("✅ 카카오톡 알림 전송 성공!")
    else:
        print(f"❌ 카카오톡 알림 전송 실패: {result}")


if __name__ == "__main__":
    print("한예종 식단 알림 봇 실행 시작...")
    menu_message = get_today_menu()
    print("\n--- 전송할 메시지 미리보기 ---")
    print(menu_message)
    print("-----------------------------\n")
    send_kakao_message(menu_message)
