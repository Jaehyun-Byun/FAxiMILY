# (2026-11-29) @Jaehyun-Byun inkback studio의 문입니다. 화면 틀을 잡고 탭(studio_tabs/ 폴더의 파일)을 엽니다. 실행: python -m streamlit run studio_app.py

"""
studio 화면

탭 하나 = 파일 하나 (studio_tabs/ 폴더)
  편지 쓰기   studio_tabs/tab1_write_letter.py   가족을 고르고 편지를 쓰면 답장을 편지 모양과 자동 점검으로 보여 준다
  단계 보기   studio_tabs/tab2_step_by_step.py      실행 하나를 단계마다 돌리고, 결과 파일을 보고 고친다

새 탭(비교, 평가)은 studio_tabs/에 파일을 하나 만들고 아래 목록에 한 줄 넣는다.
화면은 실행 폴더를 만들고 보여 줄 뿐이다. 단계 실행은 run_engine.py와 run_folder.py에 맡긴다.
"""

import streamlit as st

st.set_page_config(page_title="inkback studio", page_icon="✉", layout="wide")

st.navigation(
    [
        st.Page("studio_tabs/tab1_write_letter.py", title="편지 쓰기", default=True),
        st.Page("studio_tabs/tab2_step_by_step.py", title="단계 보기"),
    ],
    position="top",
).run()
