import os
import json
import time
import datetime
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

# =====================================================================
# 1. 환경 변수 및 설정
# =====================================================================
KAKAO_REST_API_KEY = os.environ.get("KAKAO_REST_API_KEY", "YOUR_REST_API_KEY")
KAKAO_REFRESH_TOKEN = os.environ.get("KAKAO_REFRESH_TOKEN", "YOUR_REFRESH_TOKEN")
KAKAO_CLIENT_SECRET = os.environ.get("KAKAO_CLIENT_SECRET", "")

LOGIN_PAGE_URL = "https://nuri.karts.ac.kr/nuri/login.do"
MENU_URL = "https://nuri.karts.ac.kr/nuri/notice2/getWeekMenuView2.do"


def create_retry_session():
    """네트워크 일시 지연(타임아웃) 발생 시 자동으로 3회까지 재시도하는 세션 생성"""
    session = requests.Session()
    retry = Retry(
        total=3,
        backoff_factor=2,
        status_forcelist=[500, 502, 503, 504],
        allowed_methods=["GET", "POST"]
    )
    adapter = HTTPAdapter(max_retries=retry)
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    return session


def get_today_menu():
    """
    한예종 누리포털(getWeekMenuView2.do)에서 이번 주 식단 JSON을 가져와
    오늘 요일에 해당하는 점심/저녁 메뉴를 정확히 추출합니다.
    """
    kst = datetime.timezone(datetime.timedelta(hours=9))
    today = datetime.datetime.now(kst)
    weekday_idx = today.weekday()  # 0:월, 1:화, 2:수, 3:목, 4:금, 5:토, 6:일
    weekdays_kr = ["월", "화", "수", "목", "금", "토", "일"]
    date_display = f"{today.month}월 {today.day}일 ({weekdays_kr[weekday_idx]})"

    if weekday_idx >= 5:
        return f"🍽️ [한예종 오늘의 식단]\n📅 날짜: {date_display}\n\n주말에는 학생식당을 운영하지 않습니다."

    session = create_retry_session()
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Referer": LOGIN_PAGE_URL,
        "Origin": "https://nuri.karts.ac.kr",
        "X-Requested-With": "XMLHttpRequest",
        "Accept": "application/json, text/javascript, */*; q=0.01",
        "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8"
    }

    try:
        # 1단계: 메인 페이지에 먼저 접속하여 JSESSIONID 세션 쿠키 발급받기
        session.get(LOGIN_PAGE_URL, headers={"User-Agent": headers["User-Agent"]}, timeout=15)

        # 2단계: POST 요청으로 주간 식단 JSON 데이터 가져오기 (필수 파라미터 board_div=skmenu 포함)
        payload = {
            "board_div": "skmenu"
        }
        response = session.post(MENU_URL, headers=headers, data=payload, timeout=15)
        response.raise_for_status()

        result_json = response.json()
        data = result_json.get("data", {})
        week_title = data.get("titl", "")  # 예: "2026/12/07 ~ 2026/12/11"
        cont_raw = data.get("cont", "")

        if not cont_raw:
            raise Exception("식단 데이터(cont)가 비어 있습니다.")

        # 한예종 식단 데이터는 \x7f (DEL 문자)로 [월중, 월석, 화중, 화석, 수중, 수석, 목중, 목석, 금중, 금석] 구분됨
        meals = cont_raw.split("\x7f")

        lunch_idx = weekday_idx * 2
        dinner_idx = weekday_idx * 2 + 1

        def clean_menu(raw_str):
            if not raw_str:
                return ""
            cleaned = (
                raw_str.replace("<br/>", "\n")
                .replace("<br />", "\n")
                .replace("<br>", "\n")
                .replace("&nbsp;", "")
                .strip()
            )
            # 빈 줄 정리
            lines = [line.strip() for line in cleaned.split("\n") if line.strip()]
            return "\n".join(lines)

        lunch_menu = clean_menu(meals[lunch_idx]) if len(meals) > lunch_idx else ""
        dinner_menu = clean_menu(meals[dinner_idx]) if len(meals) > dinner_idx else ""

        lunch_menu = lunch_menu if lunch_menu else "등록된 중식 메뉴가 없습니다."
        dinner_menu = dinner_menu if dinner_menu else "등록된 석식 메뉴가 없습니다."

        title_info = f" ({week_title})" if week_title else ""
        message_text = (
            f"🍽️ [한예종 오늘의 식단]\n"
            f"📅 {date_display}{title_info}\n\n"
            f"☀️ [점심 메뉴]\n{lunch_menu}\n\n"
            f"🌙 [저녁 메뉴]\n{dinner_menu}"
        )
        return message_text

    except Exception as e:
        print(f"식단 정보를 가져오는 중 오류 발생: {e}")
        return f"🍽️ [한예종 식단 알림]\n오늘({date_display}) 식단 정보를 불러오지 못했습니다.\n오류: {e}"


def refresh_kakao_access_token():
    """
    카카오톡 Access Token 갱신 (연결 지연 대비 자동 재시도 적용)
    """
    session = create_retry_session()
    url = "https://kauth.kakao.com/oauth/token"
    data = {
        "grant_type": "refresh_token",
        "client_id": KAKAO_REST_API_KEY,
        "refresh_token": KAKAO_REFRESH_TOKEN
    }
    if KAKAO_CLIENT_SECRET:
        data["client_secret"] = KAKAO_CLIENT_SECRET

    response = session.post(url, data=data, timeout=20)
    tokens = response.json()

    if "access_token" in tokens:
        return tokens["access_token"]
    else:
        raise Exception(f"토큰 갱신 실패: {tokens}")


def send_kakao_message(text):
    """
    카카오톡 '나에게 보내기' API 호출
    """
    try:
        access_token = refresh_kakao_access_token()
    except Exception as e:
        print(e)
        return

    session = create_retry_session()
    url = "https://kapi.kakao.com/v2/api/talk/memo/default/send"
    headers = {
        "Authorization": f"Bearer {access_token}",
        "Content-Type": "application/x-www-form-urlencoded"
    }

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

    response = session.post(url, headers=headers, data=data, timeout=20)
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
