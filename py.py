import streamlit as st
import requests
import xml.etree.ElementTree as ET
import pandas as pd
from datetime import datetime

# --- 페이지 기본 설정 ---
st.set_page_config(page_title="UNIPASS 통관 대시보드", page_icon="🚢", layout="wide")

# --- 상태 관리 (초기화) ---
if "bl_list" not in st.session_state:
    st.session_state.bl_list = []
if "tracking_data" not in st.session_state:
    st.session_state.tracking_data = {}

FIXED_API_KEY = "c290a246c084t299y010i030u1"

# --- 헬퍼 함수 ---
def format_date(date_str):
    """YYYYMMDDHHMMSS 형식을 보기 좋게 변환"""
    if not date_str or len(date_str) < 12:
        return date_str
    return f"{date_str[0:4]}-{date_str[4:6]}-{date_str[6:8]} {date_str[8:10]}:{date_str[10:12]}"

def get_xml_text(element, tag):
    """XML 엘리먼트에서 텍스트 추출"""
    found = element.find(tag)
    return found.text if found is not None else "-"

def fetch_unipass_data(item_id, search_type, mbl, hbl, year, carg_no):
    """유니패스 API 직접 호출 및 파싱 (CORS 제약 없음)"""
    url = "https://unipass.customs.go.kr:38010/ext/rest/cargCsclPrgsInfoQry/retrieveCargCsclPrgsInfo"
    params = {"crkyCn": FIXED_API_KEY}
    
    if search_type == "BL":
        if mbl: params["mblNo"] = mbl
        if hbl: params["hblNo"] = hbl
        params["blYy"] = year
    else:
        params["cargMtNo"] = carg_no

    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/120.0.0.0 Safari/537.36"
    }

    try:
        # Python requests는 브라우저가 아니므로 CORS 에러가 발생하지 않음
        response = requests.get(url, params=params, headers=headers, timeout=15)
        response.raise_for_status()
        
        root = ET.fromstring(response.content)
        
        # 에러 메시지 체크
        ntce_info = get_xml_text(root, "ntceInfo")
        if ntce_info and ntce_info != "-":
            if "[N00]" in ntce_info:
                return False, "다건 조회되었습니다. 화물관리번호로 다시 조회해주세요."
            return False, f"API 응답 메시지: {ntce_info}"

        info_vo = root.find("cargCsclPrgsInfoQryVo")
        if info_vo is None:
            return False, "조회된 화물 정보가 없습니다."

        # 기본 정보 추출
        basic_info = {
            "csclPrgsStts": get_xml_text(info_vo, "csclPrgsStts"),
            "prgsStts": get_xml_text(info_vo, "prgsStts"),
            "cargMtNo": get_xml_text(info_vo, "cargMtNo"),
            "shipNm": get_xml_text(info_vo, "shipNm"),
            "etprDt": get_xml_text(info_vo, "etprDt"),
            "prnm": get_xml_text(info_vo, "prnm"),
            "weight": f"{get_xml_text(info_vo, 'ttwg')} {get_xml_text(info_vo, 'wghtUt')}",
            "pack": f"{get_xml_text(info_vo, 'pckGcnt')} {get_xml_text(info_vo, 'pckUt')}",
            "dsprNm": get_xml_text(info_vo, "dsprNm"),
            "hblNo": get_xml_text(info_vo, "hblNo"),
            "mblNo": get_xml_text(info_vo, "mblNo")
        }

        # 진행 이력 (히스토리) 추출
        history_list = []
        for dtl in root.findall("cargCsclPrgsInfoDtlQryVo"):
            history_list.append({
                "처리일시": format_date(get_xml_text(dtl, "prcsDttm")),
                "진행단계": get_xml_text(dtl, "cargTrcnRelaBsopTpcd"),
                "처리내용": get_xml_text(dtl, "rlbrCn"),
                "장소": get_xml_text(dtl, "shedNm")
            })
            
        # 최신순 정렬
        history_list.sort(key=lambda x: x["처리일시"], reverse=True)
        basic_info["history"] = history_list

        st.session_state.tracking_data[item_id] = basic_info
        return True, "조회 성공"

    except Exception as e:
        return False, f"네트워크 또는 파싱 오류: {str(e)}"

# --- 메인 화면 UI ---
st.title("🚢 UNIPASS 수입통관 실시간 대시보드")
st.markdown("파이썬 백엔드 직접 통신 방식으로 **CORS 차단 없이** 100% 안정적으로 조회합니다.")

# --- 사이드바 (화물 등록) ---
with st.sidebar:
    st.header("📦 신규 화물 등록")
    search_type = st.radio("조회 방식 선택", ["B/L 번호", "화물관리번호"])
    
    mbl_val, hbl_val, year_val, carg_no_val = "", "", "", ""
    
    if search_type == "B/L 번호":
        mbl_val = st.text_input("Master B/L (MBL)", placeholder="예: MAEU1234567")
        hbl_val = st.text_input("House B/L (HBL)", placeholder="예: CWLUYKPS260401")
        year_val = st.selectbox("입항년도", ["2026", "2025", "2024", "2023"])
    else:
        carg_no_val = st.text_input("화물관리번호", placeholder="15~19자리 번호 입력")

    if st.button("목록에 추가 및 조회", use_container_width=True, type="primary"):
        if search_type == "B/L 번호" and not mbl_val and not hbl_val:
            st.error("MBL 또는 HBL 중 하나는 입력해야 합니다.")
        elif search_type == "화물관리번호" and not carg_no_val:
            st.error("화물관리번호를 입력해주세요.")
        else:
            item_id = carg_no_val if search_type == "화물관리번호" else (hbl_val if hbl_val else mbl_val)
            s_type = "Cargo" if search_type == "화물관리번호" else "BL"
            
            # 중복 체크
            if not any(item['id'] == item_id for item in st.session_state.bl_list):
                with st.spinner('유니패스 API 직접 호출 중...'):
                    success, msg = fetch_unipass_data(item_id, s_type, mbl_val, hbl_val, year_val, carg_no_val)
                    
                if success:
                    st.session_state.bl_list.insert(0, {
                        "id": item_id, "type": s_type, "year": year_val, 
                        "mbl": mbl_val, "hbl": hbl_val, "carg": carg_no_val
                    })
                    st.success(f"{item_id} 등록 완료!")
                else:
                    st.error(msg)
            else:
                st.warning("이미 목록에 존재하는 번호입니다.")

    st.divider()
    st.caption(f"🔑 API Key: {FIXED_API_KEY[:8]}***")
    if st.button("🔄 전체 새로고침", use_container_width=True):
        for item in st.session_state.bl_list:
            fetch_unipass_data(item["id"], item["type"], item["mbl"], item["hbl"], item["year"], item["carg"])
        st.success("전체 데이터 동기화 완료!")
    if st.button("🗑️ 전체 삭제"):
        st.session_state.bl_list = []
        st.session_state.tracking_data = {}
        st.rerun()

# --- 대시보드 본문 (필터링 및 리스트) ---
def is_completed(item_id):
    data = st.session_state.tracking_data.get(item_id)
    if data and data.get("csclPrgsStts") and "수입신고수리" in data.get("csclPrgsStts"):
        return True
    return False

# 통계 메트릭 표시
col1, col2, col3 = st.columns(3)
total_count = len(st.session_state.bl_list)
completed_count = sum(1 for item in st.session_state.bl_list if is_completed(item["id"]))
pending_count = total_count - completed_count

col1.metric("전체 추적 화물", f"{total_count} 건")
col2.metric("🟢 통관 완료", f"{completed_count} 건")
col3.metric("⏳ 진행 중", f"{pending_count} 건")

st.divider()

# 탭 구성
tab1, tab2, tab3 = st.tabs([f"전체 보기 ({total_count})", f"통관 완료 ({completed_count})", f"진행 중 ({pending_count})"])

def render_cards(tab_filter):
    filtered_list = st.session_state.bl_list
    if tab_filter == "completed":
        filtered_list = [item for item in st.session_state.bl_list if is_completed(item["id"])]
    elif tab_filter == "pending":
        filtered_list = [item for item in st.session_state.bl_list if not is_completed(item["id"])]

    if not filtered_list:
        st.info("해당하는 화물이 없습니다. 좌측 사이드바에서 화물을 등록해주세요.")
        return

    for item in filtered_list:
        item_id = item["id"]
        data = st.session_state.tracking_data.get(item_id)
        done = is_completed(item_id)
        
        # 카드 컨테이너
        with st.container():
            # 상태에 따른 헤더 색상 처리
            header_color = "🟢" if done else "🔵"
            status_text = "통관 완료 (Clearance Done)" if done else "진행 중"
            
            st.subheader(f"{header_color} {item_id}  |  {status_text}")
            
            if data:
                c1, c2, c3, c4 = st.columns(4)
                c1.markdown(f"**현재 상태:**\n\n{data['csclPrgsStts']}")
                c2.markdown(f"**품명:**\n\n{data['prnm']}")
                c3.markdown(f"**입항일자 (세관):**\n\n{data['etprDt']} ({data['dsprNm']})")
                c4.markdown(f"**선명/항공명:**\n\n{data['shipNm']}")
                
                # 상세 정보 및 타임라인 토글
                with st.expander("진행 히스토리 상세 보기"):
                    st.markdown(f"**화물관리번호:** {data['cargMtNo']} | **무게:** {data['weight']} | **포장:** {data['pack']}")
                    
                    if data.get("history"):
                        # pandas dataframe으로 예쁘게 표출
                        df = pd.DataFrame(data["history"])
                        st.dataframe(df, use_container_width=True, hide_index=True)
                    else:
                        st.write("진행 히스토리가 없습니다.")
            else:
                st.error("데이터를 불러오지 못했습니다.")
                
            st.divider()

with tab1:
    render_cards("all")
with tab2:
    render_cards("completed")
with tab3:
    render_cards("pending")
