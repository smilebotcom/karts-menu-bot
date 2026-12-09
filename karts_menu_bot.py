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

# 한예종 누리포털 식단 페이지 URL (실제 식단 게시판/팝업 URL로 변경 필요할 수 있음)
# 참고: login.do 내의 '학교식단' 버튼이 호출하는 실제 API나 iframe 주소를 개발자 도구(F12)로 확인하여 넣어야 합니다.
MENU_URL = "https://nuri.karts.ac.kr/nuri/login.do"


def get_today_menu():
    """
    한예종 누리포털에서 오늘 날짜의 점심, 저녁 식단을 크롤링하는 함수입니다.
    주의: 누리포털의 실제 HTML 구조(클래스명, 태그 등)에 맞춰 수정이 필요합니다.
    """
    # 한국 시간(KST) 기준 오늘 날짜 구하기
    kst = datetime.timezone(datetime.timedelta(hours=9))
    today = datetime.datetime.now(kst)
    today_str = today.strftime("%Y-%m-%d")  # 예: 2026-12-10
    date_display = today.strftime("%m월 %d일 (%a)")

    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    }

    try:
        response = requests.get(MENU_URL, headers=headers, timeout=10)
        response.raise_for_status()
        soup = BeautifulSoup(response.text, "html.parser")

        # -----------------------------------------------------------------
        # [중요] 실제 사이트의 HTML 태그 구조에 맞게 아래 파싱 로직을 수정하세요.
        # 브라우저에서 F12(개발자 도구)를 눌러 식단표의 테이블 ID나 클래스명을 확인합니다.
        # -----------------------------------------------------------------
        
        # 예시: 식단 데이터가 들어있는 영역 탐색 (실제 구조에 맞게 변경 필요)
        lunch_menu = "등록된 중식 메뉴가 없습니다."
        dinner_menu = "등록된 석식 메뉴가 없습니다."

        # 가상의 파싱 예시 (테이블 행에서 오늘 날짜를 찾는 방식)
        rows = soup.select("table tr")
        for row in rows:
            text = row.get_text(strip=True)
            if today_str in text or today.strftime("%m.%d") in text:
                cols = row.find_all(["td", "th"])
                # 컬럼 순서에 따라 중식/석식 추출 (예: 1번 인덱스=중식, 2번 인덱스=석식)
                if len(cols) >= 3:
                    lunch_menu = cols[1].get_text(separator="\n", strip=True)
                    dinner_menu = cols[2].get_text(separator="\n", strip=True)
                break

        # 만약 크롤링에 실패했거나 테스트용 더미 데이터가 필요한 경우를 위한 안내
        if lunch_menu == "등록된 중식 메뉴가 없습니다." and dinner_menu == "등록된 석식 메뉴가 없습니다.":
            # 실제 URL이 AJAX(JSON) 방식일 경우를 대비한 안내 메시지 포함
            pass

        message_text = (
            f"🍽️ [한예종 오늘의 식단]\n"
            f"📅 날짜: {date_display}\n\n"
            f"☀️ [점심 메뉴]\n{lunch_menu}\n\n"
            f"🌙 [저녁 메뉴]\n{dinner_menu}"
        )
        return message_text

    except Exception as e:
        print(f"식단 정보를 가져오는 중 오류 발생: {e}")
        return f"🍽️ [한예종 식단 알림]\n오늘({date_display}) 식단 정보를 불러오지 못했습니다.\n사이트 구조를 확인해주세요."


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
            "web_url": MENU_URL,
            "mobile_web_url": MENU_URL
        },
        "button_title": "식단표 자세히 보기"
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
