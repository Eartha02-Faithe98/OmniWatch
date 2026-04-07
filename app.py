import streamlit as st
import pandas as pd
import psutil
import time
from datetime import datetime, timedelta, timezone

from database import init_db, get_db_session, ResourceLog, ProcessInfo
from collector import MonitorCollector
from analyzer import detect_memory_leak, calculate_load_score

# 初始化資料庫
init_db()

# -----------------------------------------------------------------------------
# Streamlit 頁面設定
# -----------------------------------------------------------------------------
st.set_page_config(
    page_title="智慧效能診斷導航員",
    page_icon="📈",
    layout="wide",
    initial_sidebar_state="expanded",
)

# -----------------------------------------------------------------------------
# 輔助函數
# -----------------------------------------------------------------------------
@st.cache_data(ttl=5)
def get_all_pids():
    """獲取系統當前所有運行的進程，供使用者選擇"""
    process_list = []
    for proc in psutil.process_iter(['pid', 'name', 'username']):
        try:
            info = proc.info
            # 過濾掉沒有名字或權限不足的進程
            if info['name'] and info['pid'] > 0:
                 process_list.append(f"{info['name']} (PID: {info['pid']})")
        except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
            pass
    # 根據名稱排序
    return sorted(process_list, key=lambda x: x.lower())

def extract_pid_from_string(s):
    """從選單字串 'Chrome.exe (PID: 1234)' 中提取出整數 PID"""
    if not s: return None
    try:
        # 尋找 'PID: ' 後面的數字，並移除最後的 ')'
        return int(s.split('PID: ')[1].replace(')', ''))
    except Exception:
        return None

def load_data_from_db(pid, minutes=5):
    """從資料庫讀取指定 PID 過去 N 分鐘的數據"""
    session = get_db_session()
    try:
        time_threshold = datetime.now(timezone.utc) - timedelta(minutes=minutes)
        # 移除 timezone info 轉為 naive 以適應 sqlite
        time_threshold_naive = time_threshold.replace(tzinfo=None)
        
        logs = session.query(ResourceLog).filter(
            ResourceLog.pid == pid,
            ResourceLog.timestamp >= time_threshold_naive
        ).order_by(ResourceLog.timestamp.asc()).all()
        
        if not logs:
            return pd.DataFrame()
            
        data = [{
            "timestamp": log.timestamp,
            "CPU 使用率 (%)": log.cpu_usage,
            "Private Bytes (MB)": log.ram_private,
            "Working Set (MB)": log.ram_working_set,
            "GPU 使用率 (%)": log.gpu_usage if log.gpu_usage is not None else 0.0
        } for log in logs]
        
        df = pd.DataFrame(data)
        # 將 timestamp 設為 index 方便 Streamlit 繪圖
        df.set_index("timestamp", inplace=True)
        return df
    finally:
        session.close()

# -----------------------------------------------------------------------------
# Session State 初始化
# -----------------------------------------------------------------------------
if 'collector' not in st.session_state:
    st.session_state.collector = None
if 'is_monitoring' not in st.session_state:
    st.session_state.is_monitoring = False
if 'current_pid' not in st.session_state:
    st.session_state.current_pid = None
if 'refresh_count' not in st.session_state:
    st.session_state.refresh_count = 0

# -----------------------------------------------------------------------------
# 側邊欄 (Sidebar)
# -----------------------------------------------------------------------------
with st.sidebar:
    st.header("⚙️ 監控設定")
    
    # 1. 選擇進程
    all_processes = get_all_pids()
    selected_process_str = st.selectbox(
        "選擇目標進程 (支援搜尋)",
        options=[""] + all_processes,
        index=0,
        help="輸入程式名稱來過濾，例如: chrome, code, python"
    )
    selected_pid = extract_pid_from_string(selected_process_str)
    
    # 2. 選擇採樣頻率
    interval_options = {"1 秒": 1.0, "5 秒": 5.0, "10 秒": 10.0}
    selected_interval_str = st.selectbox("採樣頻率", options=list(interval_options.keys()))
    selected_interval = interval_options[selected_interval_str]
    
    # 3. 歷史數據回溯時間
    history_options = {"最近 5 分鐘": 5, "最近 30 分鐘": 30, "最近 1 小時": 60, "最近 24 小時": 24*60}
    selected_history_str = st.selectbox("圖表顯示區間 (歷史回溯)", options=list(history_options.keys()))
    selected_history_minutes = history_options[selected_history_str]

    st.markdown("---")
    
    # 4. 控制按鈕
    col1, col2 = st.columns(2)
    
    start_btn = col1.button("▶️ 開始", type="primary", use_container_width=True, disabled=st.session_state.is_monitoring)
    stop_btn = col2.button("⏹️ 停止", use_container_width=True, disabled=not st.session_state.is_monitoring)

    # 處理按鈕邏輯
    if start_btn and selected_pid:
        if st.session_state.collector:
            st.session_state.collector.stop()
            
        st.session_state.current_pid = selected_pid
        st.session_state.collector = MonitorCollector(pid=selected_pid, interval=selected_interval)
        st.session_state.collector.start()
        st.session_state.is_monitoring = True
        st.rerun()
        
    elif start_btn and not selected_pid:
        st.warning("請先選擇一個進程！")

    if stop_btn:
        if st.session_state.collector:
            st.session_state.collector.stop()
        st.session_state.is_monitoring = False
        st.rerun()

    if st.session_state.is_monitoring:
        st.success(f"正在監控 PID: {st.session_state.current_pid}")
        
    st.markdown("---")
    if st.button("🔄 刷新全域狀態", use_container_width=True):
        st.session_state.refresh_count += 1 # 強制更新 cache

# -----------------------------------------------------------------------------
# 主畫面 (Main Content)
# -----------------------------------------------------------------------------
st.title("📈 智慧效能診斷導航員")
st.markdown("針對 Windows 開發者的非侵入式資源監控與記憶體洩漏分析工具 (MVP)")

# --- 頂部概覽卡片 ---
# 獲取一次系統狀態 (可以透過一個臨時的 Collector 取得)
temp_collector = MonitorCollector(pid=0) # PID 0 is pseudo
system_stats = temp_collector.get_system_stats()
sys_score, sys_level = calculate_load_score(system_stats['cpu_usage'], system_stats['ram_usage_percent'])

col_sys1, col_sys2, col_sys3 = st.columns(3)
with col_sys1:
    st.metric("系統 CPU 使用率", f"{system_stats['cpu_usage']:.1f}%")
with col_sys2:
    st.metric("系統 RAM 使用率", f"{system_stats['ram_usage_percent']:.1f}%")
with col_sys3:
    color = "normal"
    if sys_score >= 75: color = "inverse"
    st.metric("系統壓力評分", f"{sys_score:.1f}", delta=sys_level, delta_color=color)

st.markdown("---")

# --- 圖表與分析區塊 ---
if st.session_state.current_pid:
    st.subheader(f"進程監控: {selected_process_str if selected_process_str else st.session_state.current_pid}")
    
    # 建立一個佔位符來實現動態刷新圖表
    chart_placeholder = st.empty()
    warning_placeholder = st.empty()
    
    # 讀取資料
    df = load_data_from_db(st.session_state.current_pid, minutes=selected_history_minutes)
    
    if not df.empty:
        with chart_placeholder.container():
            # CPU 圖表
            st.markdown("**CPU 與 GPU 使用率 (%)**")
            st.line_chart(df[["CPU 使用率 (%)", "GPU 使用率 (%)"]], height=250)
            
            # 記憶體圖表
            st.markdown("**記憶體使用量 (MB)**")
            st.line_chart(df[["Private Bytes (MB)", "Working Set (MB)"]], height=250)
            
        with warning_placeholder.container():
            # 進行記憶體洩漏分析
            # 取最近的 N 筆數據進行趨勢分析 (例如近 300 筆)
            recent_private_bytes = df["Private Bytes (MB)"].tail(300).tolist()
            analysis_result = detect_memory_leak(recent_private_bytes)
            
            if analysis_result["has_leak"]:
                if analysis_result["warning_level"] == "High":
                    st.error(f"🚨 {analysis_result['message']}")
                else:
                    st.warning(f"⚠️ {analysis_result['message']}")
            else:
                st.info(f"✅ {analysis_result['message']}")
                
        # 匯出按鈕
        st.download_button(
            label="📥 匯出當前視圖數據 (CSV)",
            data=df.to_csv().encode('utf-8-sig'),
            file_name=f"monitor_export_pid_{st.session_state.current_pid}.csv",
            mime='text/csv',
        )
    else:
        st.info("尚無數據。請點擊左側「開始」按鈕，或選擇更長的時間區間。")

    # 如果正在監控，設定自動重新執行腳本 (模擬即時刷新)
    if st.session_state.is_monitoring:
        # 使用 time.sleep 控制 Streamlit 更新頻率
        time.sleep(selected_interval)
        st.rerun()

else:
    st.info("👈 請從左側面板選擇一個進程開始監控。")
